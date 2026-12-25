#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""winbcachefs image corpus: check bcw on the images of bcachefs-test-images (docs/contracts/test-images.md).

The images, their trees and manifests are made by `bti` of the pinned bcachefs-test-images checkout (CORPUS,
scripts/corpus-fetch.sh: $BCW_CORPUS, else ../bcachefs-test-images beside this repository); what is judged here
is bcw: the exit codes, messages and goldens below. `bti` runs as a program; of its library only
manifest.py (schema v1) is imported, to read manifests.

  corpus.py check  [--subset] WORK ORACLE NATIVE EXE RESULTS [WRITER [FIXTURE]]
        `bti build` of profile windi-full (--subset: windi-subset) into WORK, then each image read by EXE
        (bcw.exe, under Wine) and compared with (a) the generator's manifest, (b) NATIVE (bcw on Linux,
        upstream's linux_user port) and ORACLE's show-super; then the refusal rows (future version,
        unknown feature): each must be refused with a clean exit code and a message; with the snapshots
        row, the damaged rows (copies of it broken by FIXTURE --damage), each command with its exit code
        and message; and copies of it with one btree's nodes or root damaged (LOST): a loss that can change an
        answer must not end with exit 0; and copies with damaged files (v1.40-plain too): all but those must
        be given, and those named; with the unclean row, copies that replay several journal entries, one
        of them damaged, and filesystems whose format was killed early, which are not damaged; with FIXTURE,
        a filesystem not shut down after a snapshot, which must read as Linux recovers it. bti's
        self-checks of each image (index.json) count as checks. Every image must be unchanged by the reads.
        Write the counts to RESULTS (TOML). Exit 1 on any difference.
        WRITER (lib.sh build_writer) writes the rows the pure oracle cannot write; without it they are
        BLOCKED, never passes. FIXTURE (bc-fixture, lib.sh build_fixture) adds the subvolumes and
        snapshots of the fixture rows; without it they are BLOCKED. An empty WRITER is none.
  corpus.py bundle WORK ORACLE NATIVE DIR FIXTURE
        `bti build --reuse` of profile windi-bundle into WORK, the checks with NATIVE in EXE's place, then
        `bti pack` into DIR (new) and bundle.json beside it: the image hashes and every answer of ORACLE
        and NATIVE
  corpus.py check-bundle DIR EXE RESULTS
        check on those images, with the recorded answers: EXE is the only program that runs, so this works
        on Windows (bti/ and manifests/ of the pinned checkout, and expect/, copied beside this file).
        Passphrases are not typed at a terminal.
  corpus.py hostile [--subset] WORK EXE RESULTS [STATE] [--rerun ROW]...
        `bti mutate`'s truncated and bit-flipped copies of every image row check built, read by list -R,
        export and subvolumes: each must end in a clean exit code (0 or bcw's error codes), never a
        crash or a hang, and one that ends with exit 0 must have the undamaged image's answer: another
        is a wrong answer. But for the unclean row's, if bcw says that the last changes were incomplete:
        that of the state before its newest journal entry is as good, "clean (torn write)".
        One shard per row (32 seeded variants); finished shards are appended to STATE (default
        WORK/hostile-state.jsonl) and skipped by a rerun, so a stop loses one row; --rerun ROW
        runs that row again. RESULTS merges every shard of the current images and EXE. A hang
        records the last lines bcw wrote. --subset runs only the windi-subset rows (what
        check --subset builds; the nightly canary).

Stdlib only. Images live under WORK (never in a repository); every check rebuilds them from the seed, so
they are reproducible without stored images (the unclean row excepted: where the kill lands varies, so that
row is judged against the Linux build, not the generator).
"""

import dataclasses
import enum
import functools
import gzip
import hashlib
import itertools
import json
import os
import platform
import random
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import typing
import zlib

sys.dont_write_bytecode = True  # nothing written next to the scripts
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
# The pinned bcachefs-test-images checkout, as scripts/corpus-fetch.sh finds it
CHECKOUT = os.environ.get("BCW_CORPUS") or os.path.join(REPO, "..", "bcachefs-test-images")
# A run on Windows has the checkout's lib/bti/ and manifests/ copied beside this file (winvm/corpus.sh)
COPIED = os.path.isdir(os.path.join(HERE, "bti"))
sys.path[:0] = [HERE, HERE if COPIED else os.path.join(CHECKOUT, "lib")]  # python3 -I leaves them out

import damage  # noqa: E402
from bti import superblock  # noqa: E402
from bti.manifest import esc, read_manifest, unesc  # noqa: E402

BTI = [sys.executable, "-I", os.path.join(CHECKOUT, "bti")]
MANIFESTS = os.path.join(HERE if COPIED else CHECKOUT, "manifests")
EXPECT = os.path.join(HERE, "expect")  # bcw's goldens: ROW.subvolumes
INDEX = "index.json"  # what `bti build` made (its docs/format.md)
FULL, SUBSET, BUNDLE = "windi-full", "windi-subset", "windi-bundle"  # bti's profiles of our rows
HOSTILE_SEED = "20261206:%s"  # a row's hostile variants: `bti mutate`'s default seed for ROW.img
DONE = ("built", "reused")
LOST_FOUND = b"lost+found"


class Exit(enum.IntEnum):
    """bcw's exit codes for a clean failure: crates/bcw-core/src/error.rs, enum Class."""
    USAGE = 2
    HOST_IO = 3
    OPEN = 4
    NOT_FOUND = 5
    READ = 6
    NAME = 7
    TOO_BIG = 8


CLEAN_CODES = {0, *Exit}
MIN_SUPER_LINES = 20  # an oracle show-super shorter than this printed an error, not a superblock
# upstream src/bcachefs.rs warns about the host kernel (no CONFIG_RUST), not about the image
ORACLE_HOST_WARNING = ("WARNING:", "         please")
PASSPHRASE = b"test-only passphrase\n"  # bti's, for every locked row; no secret: it protects generated trees


def spec(devices=1, empty=False, unclean=False, locked=False, fixture=None, export=True, aliases=False):
    """What the checks know of a row: its image files (devices), how it was made (empty: no tree; unclean:
    the format killed halfway; locked: a passphrase; fixture: subvolumes and snapshots), and what bcw must
    do with it (export: succeed, else refuse with exit 7; aliases: open each file by other cases of its
    name)."""
    return dict(devices=devices, empty=empty, unclean=unclean, locked=locked, fixture=fixture, export=export,
                aliases=aliases)


# What bcw must make of a row beyond the defaults of spec(): reader expectations, keyed by bti's row name
READER = {
    "names": dict(export=False),  # names Windows cannot hold: export refuses, cat reads each
    "casefold": dict(aliases=True),  # through fs/'s casefolded lookup
}

# row -> spec(), for every row being checked: the image rows of a build (register(), from its index.json),
# or the device rows of scripts/corpus/realdev.py
SPECS = {}


def spec_of(row, entry):
    """spec() of image row @row from its index.json @entry (its flags) and READER."""
    flags = entry["flags"]
    fixture = next((f.split("=", 1)[1] for f in flags if f.startswith("fixture=")), None)
    return spec(devices=entry["devices"], empty="empty" in flags, unclean="unclean" in flags,
                locked="locked" in flags, fixture=fixture, **READER.get(row, {}))


def register(index):
    """SPECS of every image row of the build @index."""
    for row, entry in index["rows"].items():
        if entry["base"] is None:
            SPECS[row] = spec_of(row, entry)


def secret(row):
    return PASSPHRASE if SPECS[row]["locked"] else b""


# Refusal rows (SAFE-5): a copy of an image row with its superblock changed (bti's rows). Every command
# must exit with @code and say @msg, Wine and Linux alike; nothing may hang or crash. A newer minor
# version alone is readable by design (upstream: minor versions are compatible unless the
# filesystem's incompatible version is newer than ours), so that row must open, read-only.
# name -> (code, msg, the count it adds to)
REFUSALS = {
    "future-minor-ok": (0, rb"Version downgrade required", "future_compatible_read"),
    "future-incompat": (Exit.OPEN, rb"incompatible version", "refused_future"),
    "future-major": (Exit.OPEN, rb"Unsupported superblock version", "refused_future"),
    "unknown-incompat": (Exit.OPEN, rb"incompatible feature bit 62", "refused_future"),
    "unknown-incompat-hi": (Exit.OPEN, rb"incompatible feature bit 64", "refused_future"),
    # The clean bit cleared on a cleanly written image: its journal holds nothing, so the btree
    # roots are gone (docs/contracts/test-images.md).
    "clean-bit-cleared": (Exit.READ, rb"inode 1:4096", "refused_damaged"),
    # scrypt's N 2^40: its memory cannot be had, and an allocation that fails aborts
    "scrypt-huge": (Exit.OPEN, rb"scrypt parameters", "refused_damaged"),
}

# Damaged subvolume rows (docs/hardening.md): copies of the snapshots image, broken by `bc-fixture --damage`
# (bti's rows). Each (command, code, want) must hold for bcw.exe under Wine and bcw on Linux alike, with the
# same answer; nothing may hang or crash, and the image must not change.
# @want: a failure's message (a regex on stderr); a list's line (a regex on stdout); for cat, the manifest
# path of the file it must print. A dangling subvolume dirent ends the reading of its directory: the error comes
# from fs/'s readdir (docs/gaps.md G7), and the names before it, in the order of their hashes, are given.
DAMAGED_BASE = "snapshots"
IMGS, OUT = "{imgs}", "{out}"
LIST, EXPORT, SUBVOLUMES = ["list", "-R", IMGS], ["export", IMGS, OUT], ["subvolumes", IMGS]
RESCUE = ["export", "--rescue", "--all", IMGS, OUT]
RESCUE_ONLY = ["export", "--rescue", IMGS, OUT]  # what EXPORT skips
DAMAGED = {
    "dangling-subvol": [
        (["list", IMGS, "/keep"], Exit.READ, rb"(?m)^bcw: (not read: )?/keep: reading a directory: "),
        (LIST, Exit.READ, rb"(?m)^bcw: not read: /keep: reading a directory: "),
        (EXPORT, Exit.READ, rb"(?m)^bcw: not read: /keep: unreadable: reading a directory: "),
        (["cat", IMGS, "/keep/k"], 0, b"keep/k"),
        (["cat", IMGS, "/keep/ghost"], Exit.NOT_FOUND, rb"(?m)^bcw: /keep/ghost: no such file or directory"),
    ],
    "subvol-loop": [
        (LIST, Exit.READ, rb"(?m)^bcw: not read: /vol/x/back: a directory reached twice: the image is damaged"),
        (EXPORT, Exit.READ, rb"(?m)^bcw: not read: /vol/x/back: unreadable: a directory reached twice"),
        (["list", IMGS, "/vol/x"], 0, rb"(?m)^d 0755 \d+ [\d.]+ back$"),
        (["cat", IMGS, "/vol/x/back/keep/k"], 0, b"keep/k"),
    ],
    "drop-subvol": [
        (["list", IMGS, "/snaps"], Exit.READ, rb"(?m)^bcw: (not read: )?/snaps: reading a directory: "),
        (LIST, Exit.READ, rb"(?m)^bcw: not read: /snaps: reading a directory: "),
        (EXPORT, Exit.READ, rb"(?m)^bcw: not read: /snaps: unreadable: reading a directory: "),
        (["cat", IMGS, "/snaps/s1/keep/k"], 0, b"snaps/s1/keep/k"),
        (["cat", IMGS, "/snaps/s2/keep/k"], Exit.NOT_FOUND, rb"(?m)^bcw: /snaps/s2: no such file or directory"),
    ],
}

# The directory of each that cannot be read: `list -R` and `export` must give all of the undamaged image but what
# is below it, and may give that
UNREAD = {"dangling-subvol": b"keep", "subvol-loop": b"vol/x/back", "drop-subvol": b"snaps"}


# Copies of the DAMAGED_BASE image with every node of one btree damaged so that fs/ reads on past it, dropping
# keys or trusting what the checksum does not vouch for, and only notes it: (btree, its number, what of the node
# is changed, command, code). With the CHECKSUM of the node's header wrong nothing is lost: the answer is the
# undamaged image's. With the size of a KEY wrong keys are: less is read; without the ROOT, which the superblock
# of a clean image names, all of them. The MARK is the superblock's, of data lost before: nothing more is lost.
# bcw must fail and say why; but not for a btree that no answer comes from.
CHECKSUM, KEY, ROOT, MARK = "checksum", "key", "root", "mark"
LOST = [
    *(("snapshots", 9, CHECKSUM, args, Exit.READ) for args in (LIST, EXPORT, SUBVOLUMES)),
    *(("dirents", 2, KEY, args, Exit.READ) for args in (LIST, EXPORT)),
    ("subvolumes", 8, KEY, SUBVOLUMES, Exit.READ),
    ("subvolumes", 8, ROOT, SUBVOLUMES, Exit.READ),
    *((btree, number, ROOT, EXPORT, Exit.READ)
      for btree, number in (("extents", 0), ("inodes", 1), ("dirents", 2), ("subvolumes", 8), ("snapshots", 9))),
    *(("extents", 0, KEY, args, Exit.READ) for args in (EXPORT, RESCUE)),
    ("inodes", 1, MARK, LIST, Exit.READ),
    ("extents", 0, MARK, EXPORT, Exit.READ),  # every healthy file under its own name
    *((btree, number, CHECKSUM, EXPORT, Exit.READ)
      for btree, number in (("extents", 0), ("inodes", 1), ("dirents", 2), ("subvolumes", 8))),
    *(("accounting", 20, CHECKSUM, args, 0) for args in (LIST, EXPORT, SUBVOLUMES)),
]
LOST_LINE = (rb"(?m)^bcw: the image is damaged: files may be missing or wrong\. .*\n"
             rb"bcw: Keep the original image unchanged; .* \(Damaged: %s\)\r?$")
MARKED_LINE = LOST_LINE.replace(rb"damaged: files", rb"marked as having lost data earlier: files").replace(
    rb"wrong\. .*", rb"wrong\. .* The mark stays until a repair\.\r?")
# The journal's newest entry left out, which a power cut explains: said, and no error
TORN_LINE = rb"(?m)^bcw: note: the last changes before a crash or power cut were incomplete"


def asked(args):
    """The command @args, for a message."""
    return " ".join(a for a in args if a not in (IMGS, OUT))


# bti, the image maker

def bti_out(*args):
    """bti's stdout for @args; an error that holds all it said if it fails."""
    r = subprocess.run(BTI + list(args), capture_output=True)
    if r.returncode:
        raise RuntimeError("bti %s exited %d: %s" % (" ".join(args), r.returncode,
                                                     r.stderr.decode(errors="replace").strip()))
    return r.stdout


def profile_rows(profile):
    """(row, type) of each row of bti's @profile, in its order (`bti list --profile P`); type is image,
    refusal or damaged."""
    return [tuple(line.split()[:2]) for line in bti_out("list", "--profile", profile).decode().splitlines()
            if line.strip()]


def build_images(work, profile, oracle, writer=None, fixture=None, reuse=False, rows=()):
    """`bti build` of @profile and @rows into @work, formatted by @oracle (the writer rows by @writer), the
    fixture and damaged rows made by @fixture; with @reuse the images already in @work are taken as they are.
    A row bti could not build is in WORK/index.json, BLOCKED or failed, and the checks say so."""
    cmd = BTI + ["build", "--out", work, "--profile", profile, "--bcachefs-bin", oracle]
    cmd += [a for r in rows for a in ("--row", r)]
    for option, path in (("--writer-bin", writer), ("--fixture-bin", fixture)):
        if path:
            cmd += [option, path]
    code = subprocess.run(cmd + (["--reuse"] if reuse else [])).returncode
    if code not in (0, 1, 3):  # done, a row failed, a row blocked: each row's state is in the index
        raise RuntimeError("bti build exited %d" % code)


def bti_gen(row, d):
    """`bti gen`: @row's tree in @d/tree and its manifest; (the tree, the manifest)."""
    bti_out("gen", row, d)
    return os.path.join(d, "tree"), read_manifest(os.path.join(d, "manifest.tsv"))


def read_index(d):
    """The index.json of the build (or the `bti pack`) in @d."""
    with open(os.path.join(d, INDEX)) as f:
        return json.load(f)


# reading images

def parse_listing(text):
    """bcw list -R output -> path (bytes) -> dict."""
    out = {}
    for line in text.splitlines():
        kind, perm, size, mtime, rest = line.split(" ", 4)
        target = None
        if kind == "l":
            rest, t = rest.rsplit(" -> ", 1)
            target = unesc(t)
        out[unesc(rest)] = {"kind": kind, "perm": int(perm, 8), "size": int(size), "mtime": mtime,
                            "target": target}
    return out


def mask_fresh(listing):
    """A listing with lost+found's mtime blanked: on an empty old-version image the root and
    lost+found are made in memory at open, so they carry the time of each run."""
    return re.sub(rb"^(d \d+ \d+ )\S+( lost\+found)$", rb"\1-\2", listing, flags=re.M)


class Tally:
    def __init__(self):
        self.checks = 0
        self.passes = 0
        self.failures = []

    def check(self, ok, what):
        self.checks += 1
        if ok:
            self.passes += 1
        else:
            self.failures.append(what)
        return ok


def run(cmd, timeout=600, secret=b""):
    """@secret on stdin, where bcw and upstream's tools read a locked filesystem's passphrase. Without
    one stdin is an empty pipe, so they refuse at once: on /dev/null upstream asks
    systemd-ask-password instead, and may wait for it."""
    return subprocess.run(cmd, capture_output=True, timeout=timeout, input=secret)


ON_WINDOWS = os.name == "nt"


@dataclasses.dataclass
class Answer:
    """What a program did: @sha is its stdout's, @files what it wrote to OUT, path -> sha256; @listed: the text of the
    list of an export that says it wrote one."""
    returncode: int
    stdout: bytes
    stderr: bytes
    sha: str
    files: dict
    listed: bytes = b""


class Program:
    """A reader of images. In its arguments IMGS stands for the image files, joined by @sep as in
    PATH or each an argument of its own, and "{name}" for the path given as @name: what it is asked
    does not depend on where things are."""
    def __init__(self, cmd, sep=None):
        self.cmd, self.sep = cmd, sep

    def command(self, args, imgs, **places):
        places = {"{%s}" % name: [path] for name, path in places.items()}
        places[IMGS] = imgs if self.sep is None else [self.sep.join(imgs)]
        return self.cmd + [a for arg in args for a in places.get(arg, [arg])]

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        """The answer to @args, the passphrase line @key on stdin; OUT is removed first."""
        out = places.get("out")
        if out:
            shutil.rmtree(out, ignore_errors=True)
        r = run(self.command(args, imgs, **places), timeout, key)
        a = Answer(r.returncode, r.stdout, r.stderr, sha(r.stdout), file_shas(out) if out else {})
        for name in (f for f in a.files if is_list(a, f)):
            with open(os.path.join(os.fsencode(out), name), "rb") as f:
                a.listed = f.read()
        return a


def question(name, args, imgs, key):
    return json.dumps([name, args, [os.path.basename(i) for i in imgs], key.decode()])


class Recorder:
    """@program, its answers kept in @answers as Recorded takes them."""
    def __init__(self, name, program, answers):
        self.name, self.program, self.answers = name, program, answers

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        a = self.program(args, imgs, key, timeout, **places)
        # a file that cat wrote is known by its sha256 alone
        stdout = None if args[0] == "cat" and a.returncode == 0 else a.stdout.decode("latin-1")
        self.answers[question(self.name, args, imgs, key)] = {
            "returncode": a.returncode, "stdout": stdout, "stderr": a.stderr.decode("latin-1"), "sha": a.sha,
            "files": {esc(f): s for f, s in a.files.items()}}
        return a


class Recorded:
    """The program @name of the recording @answers."""
    def __init__(self, name, answers):
        self.name, self.answers = name, answers

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        q = question(self.name, args, imgs, key)
        if q not in self.answers:
            raise RuntimeError("no recorded answer to %s" % q)
        a = self.answers[q]
        return Answer(a["returncode"], None if a["stdout"] is None else a["stdout"].encode("latin-1"),
                      a["stderr"].encode("latin-1"), a["sha"], {unesc(f): s for f, s in a["files"].items()})


class Programs(typing.NamedTuple):
    """Who reads an image: @windows is bcw.exe; @console: passphrases can be typed at a terminal."""
    oracle: typing.Callable
    native: typing.Callable
    windows: Program
    console: bool


# Windows ends a process whose heap it finds damaged with STATUS_HEAP_CORRUPTION; Wine warns and
# carries on
HEAP_CORRUPTION = 0xC0000374
WINE_HEAP = b":warn:heap:"


class Wine(Program):
    """bcw.exe under Wine, its heap watched: a run Wine warns of a damaged heap in answers with the
    exit code Windows would have ended it with."""
    def __init__(self, exe):
        super().__init__(["env", "WINEDEBUG=-all,warn+heap", "wine", exe], ";")

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        a = super().__call__(args, imgs, key, timeout, **places)
        if WINE_HEAP in a.stderr:
            a.returncode = HEAP_CORRUPTION
        return a


def windows(exe):
    return Program([exe], ";") if ON_WINDOWS else Wine(exe)


def programs(oracle, native, exe):
    return Programs(Program([oracle]), Program([native], ":"), windows(exe), True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def file_shas(d):
    """path (bytes, "/" between its parts) -> sha256 of every file under @d."""
    root = os.fsencode(d)
    paths = [os.path.join(top, f) for top, _, names in os.walk(root) for f in names]
    return {os.path.relpath(f, root).replace(os.fsencode(os.sep), b"/"): file_sha(f) for f in paths}


def same_entry(want, got):
    """Whether a listing's entry @got is the manifest's @want."""
    same = all(want[k] == got[k] for k in ("kind", "perm", "target"))
    return same and (want["kind"] not in "fl" or all(want[k] == got[k] for k in ("size", "mtime")))


def compare_generator(t, row, m, listing):
    """Every path, type, mode, size, mtime and target as generated; for the unclean row, every
    listed path is one the generator made, with its type and mode (what was written is a prefix)."""
    ok = True
    want = set(m)
    got = set(listing) - {LOST_FOUND}
    if SPECS[row]["unclean"]:
        ok &= t.check(bool(got) and got <= want, "%s: %d paths listed, not generated: %s"
                      % (row, len(got), sorted(got - want)[:5]))
    else:
        ok &= t.check(want == got, "%s: paths differ from the generator: missing %s, extra %s"
                      % (row, sorted(want - got)[:5], sorted(got - want)[:5]))
    if SPECS[row]["unclean"]:
        # one check, not one per path: how many paths the kill left varies, the count must not
        bad = [p for p in sorted(want & got) if (m[p]["kind"], m[p]["perm"]) != (listing[p]["kind"], listing[p]["perm"])]
        return ok & t.check(not bad, "%s: %d paths differ in type or mode, first %r" % (row, len(bad), bad[:1]))
    for p in sorted(want & got):
        ok &= t.check(same_entry(m[p], listing[p]), "%s: %r: generator %s, bcw %s" % (row, p, m[p], listing[p]))
    return ok


def check_super(t, row, imgs, p):
    """bcw's show-super is the oracle's, member by member, down to the oracle's device list."""
    ws = p.windows(["show-super", IMGS], imgs, secret(row))
    want = []
    for img in imgs:
        o = p.oracle(["show-super", IMGS], [img], secret(row)).stdout.decode().splitlines()
        o = [line for line in o if not line.startswith(ORACLE_HOST_WARNING)]
        k = next((i for i, line in enumerate(o) if re.match(r"Device \d+:", line)), len(o))
        want += o[:k]
    return t.check(ws.returncode == 0 and len(want) >= MIN_SUPER_LINES and ws.stdout.decode().splitlines() == want,
                   "%s: show-super differs from the oracle's" % row)


def cat_both(t, row, imgs, p, path, want):
    wc, nc = (program(["cat", IMGS, esc(path)], imgs, secret(row)) for program in (p.windows, p.native))
    return t.check(wc.returncode == 0 and wc.sha == want == nc.sha,
                   "%s: cat %r: exit %d, %s" % (row, path, wc.returncode, wc.stderr[-300:]))


def check_data(t, row, imgs, m, listing, p, work):
    """Every file through export, a sample through cat; Windows against the generator and Linux."""
    spec, good = SPECS[row], True
    out = os.path.join(work, row + ".export")
    we = p.windows(["export", IMGS, OUT], imgs, secret(row), out=out)
    files = sorted(f for f, e in m.items() if e["kind"] == "f")
    if spec["unclean"]:
        # what the kill left: Windows against Linux, file by file
        files = sorted(f for f, e in listing.items() if e["kind"] == "f")
        ne = p.native(["export", IMGS, OUT], imgs, out=out + ".native")
        good &= t.check(we.returncode == 0 == ne.returncode, "%s: export exit %d (native %d): %s"
                        % (row, we.returncode, ne.returncode, we.stderr[-300:]))
        bad = [f for f in files if f not in we.files or we.files[f] != ne.files.get(f)]
        good &= t.check(not bad, "%s: %d of %d exported files differ from Linux's" % (row, len(bad), len(files)))
        return good, None
    if not spec["export"]:
        refused = t.check(we.returncode == Exit.NAME and not os.path.exists(out),
                          "%s: export should refuse with exit %d and write nothing: exit %d"
                          % (row, Exit.NAME, we.returncode))
        for f in files:
            good &= cat_both(t, row, imgs, p, f, m[f]["sha256"])
        return good, refused
    good &= t.check(we.returncode == 0, "%s: export exit %d: %s" % (row, we.returncode, we.stderr[-500:]))
    for f in files:
        good &= t.check(we.files.get(f) == m[f]["sha256"], "%s: %r exported %s, generator %s"
                        % (row, f, we.files.get(f), m[f]["sha256"]))
    for f in files[:: max(1, len(files) // 4)]:
        good &= cat_both(t, row, imgs, p, f, m[f]["sha256"])
    if spec["aliases"]:
        # the same files by other cases of their names, through fs/'s casefolded lookup
        for f in files:
            s = f.decode()
            for alias in sorted({s.upper(), s.lower()} - {s}):
                good &= cat_both(t, row, imgs, p, alias.encode(), m[f]["sha256"])
    return good, None


def check_row(t, row, imgs, m, p, work):
    spec = SPECS[row]
    res = {"list": True, "hash": True, "super": True, "refused": None, "extra": True}
    wl, nl = (program(["list", "-R", IMGS], imgs, secret(row)) for program in (p.windows, p.native))
    res["list"] &= t.check(wl.returncode == 0, "%s: list exit %d: %s" % (row, wl.returncode, wl.stderr[-500:]))
    same = mask_fresh(wl.stdout) == mask_fresh(nl.stdout) if spec["empty"] else wl.stdout == nl.stdout
    res["list"] &= t.check(same and nl.returncode == 0, "%s: the listing differs from the native one" % row)
    listing = parse_listing(wl.stdout.decode()) if wl.returncode == 0 else {}
    res["list"] &= compare_generator(t, row, m, listing)
    res["super"] = check_super(t, row, imgs, p)
    res["hash"], res["refused"] = check_data(t, row, imgs, m, listing, p, work)
    if spec["unclean"]:
        r = p.native(["list", IMGS], imgs)
        res["extra"] &= t.check(b"recovering from unclean shutdown" in r.stderr
                                and re.search(rb"Journal keys: [1-9]", r.stderr) is not None,
                                "%s: not opened as unclean with journal keys to overlay" % row)
    return res


def self_check_passed(value):
    """A result of index.json's self_checks: true, or {"min", "got"} with enough got."""
    return value is True or isinstance(value, dict) and value.get("got", -1) >= value.get("min", 0)


def check_self(t, row, entry):
    """The image is what its row says: each self-check `bti build` ran on it (the engine's `list -b` keys,
    dirent btree nodes, the unclean state, `fsck -n` of a fixture row), one check each."""
    checks = entry.get("self_checks")
    if checks is None:
        return t.check(False, "%s: no self-checks in index.json (built with --no-self-check)" % row)
    good = True
    for what, value in sorted(checks.items()):
        good &= t.check(self_check_passed(value), "%s: bti's self-check %s: %s" % (row, what, value))
    return good


def compressed(entry):
    """Whether a self-check of @entry finds compressed extents."""
    return any(k.startswith("list -b extents: ") and "compress" in k for k in entry.get("self_checks") or {})


def subvolumes_golden(row):
    """`bcw subvolumes` of the fixture row @row, as blessed: scripts/corpus/expect/ROW.subvolumes."""
    with open(os.path.join(EXPECT, row + ".subvolumes"), "rb") as f:
        return f.read()


def check_subvolumes(t, row, imgs, p):
    """bcw.exe and bcw on Linux print the row's subvolumes golden."""
    want = subvolumes_golden(row)
    w, n = (program(["subvolumes", IMGS], imgs, secret(row)) for program in (p.windows, p.native))
    return t.check(w.returncode == 0 == n.returncode and w.stdout == want == n.stdout,
                   "%s: bcw subvolumes: exit %d (native %d), not expect/%s.subvolumes: %s"
                   % (row, w.returncode, n.returncode, row, (w.stdout + w.stderr)[-300:]))


def type_passphrases(cmd, lines, timeout=120):
    """@cmd on a terminal of its own (under Wine, Wine's console on it), each of @lines typed at a
    prompt of its own once the terminal's echo is off (Wine turns it off as the read begins, after
    the prompt): its exit code, its stdout (a pipe) and all the terminal showed. Unix only."""
    import pty
    import termios
    terminal, stdio = pty.openpty()
    p = subprocess.Popen(cmd, stdin=stdio, stdout=subprocess.PIPE, stderr=stdio, start_new_session=True)
    shown, typed, deadline = b"", 0, time.monotonic() + timeout
    try:
        while p.poll() is None or select.select([terminal], [], [], 0)[0]:
            if time.monotonic() > deadline:
                return "timeout", b"", shown
            if select.select([terminal], [], [], 0.05)[0]:
                shown += os.read(terminal, 1 << 16)
            echo = termios.tcgetattr(stdio)[3] & termios.ECHO
            if typed < len(lines) and shown.count(b"Enter passphrase:") > typed and not echo:
                os.write(terminal, lines[typed].strip() + b"\r")
                typed += 1
        return p.returncode, p.stdout.read(), shown
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
        os.close(stdio)
        os.close(terminal)


def check_console(t, row, imgs, p):
    """At a terminal: asked again after a wrong passphrase, nothing typed is shown, then opened."""
    wrong, good, outs = b"wrong " + PASSPHRASE, True, []
    for name, program in (("wine", p.windows), ("native", p.native)):
        code, out, shown = type_passphrases(program.command(["list", IMGS], imgs), [wrong, PASSPHRASE])
        outs.append(out)
        good &= t.check(code == 0 and out and shown.count(b"Enter passphrase:") == 2
                        and shown.count(b"incorrect passphrase") == 1, "%s: %s at a terminal: exit %s" % (row, name, code))
        good &= t.check(PASSPHRASE.strip() not in shown, "%s: %s: the terminal showed the passphrase" % (row, name))
    return good & t.check(outs[0] == outs[1], "%s: the listings read at a terminal differ" % row)


def check_locked(t, row, imgs, p, work):
    """Without the passphrase, or with a wrong one, every command is refused by exit code and in
    words, as the oracle's show-super refuses; with it in a file, the filesystem opens. No output
    holds the passphrase."""
    files = {}
    for name, line in (("right", PASSPHRASE), ("wrong", b"wrong " + PASSPHRASE)):
        files[name] = os.path.join(work, name + ".passphrase")
        with open(files[name], "wb") as f:
            f.write(line)
    good, seen = True, []

    def both(cmd, key):
        w, n, out = run_both(cmd, imgs, os.path.join(work, row + ".locked"), p, key, timeout=600, **files)
        seen.extend((w.stdout, w.stderr, n.stdout, n.stderr))
        return w, n, out

    for what, options, key, msg in (
            ("no passphrase", [], b"", b"no_encryption_key"),
            ("a wrong passphrase", [], b"wrong " + PASSPHRASE, b"ENOKEY_passphrase_rejected"),
            ("a wrong passphrase file", ["--passphrase-file", "{wrong}"], b"", b"incorrect passphrase")):
        for cmd in (["show-super", IMGS], ["list", "-R", IMGS], ["cat", IMGS, "any"], ["export", IMGS, OUT]):
            w, n, out = both(cmd + options, key)
            good &= t.check(w.returncode == Exit.OPEN == n.returncode and not w.stdout and not os.path.exists(out)
                            and msg in w.stderr,
                            "%s: %s, %s: exit %d (native %d), want %d and %r"
                            % (row, cmd[0], what, w.returncode, n.returncode, Exit.OPEN, msg))
    for what, key, msg in (("no passphrase", b"", b"no_encryption_key"),
                           ("a wrong passphrase", b"wrong " + PASSPHRASE, b"ENOKEY_passphrase_rejected")):
        o = p.oracle(["show-super", IMGS], imgs, key)
        good &= t.check(o.returncode != 0 and msg in o.stderr, "%s: the oracle's show-super, %s: exit %d"
                        % (row, what, o.returncode))
    w, n, _ = both(["list", "-R", IMGS, "--passphrase-file", "{right}"], b"")
    good &= t.check(w.returncode == 0 == n.returncode and w.stdout and w.stdout == n.stdout,
                    "%s: list with a passphrase file: exit %d (native %d)" % (row, w.returncode, n.returncode))
    return good & t.check(not any(PASSPHRASE.strip() in s for s in seen), "%s: the passphrase was printed" % row)


def write_results(path, values, comment):
    with open(path, "w", newline="\n") as f:
        f.write("# Written by scripts/corpus/corpus.py; do not edit. Floors: scorecard/floors.toml.\n")
        f.write("# %s\n" % comment)
        for k, v in values.items():
            f.write("%s = %d\n" % (k, v))


def manifest_matches(tree, path):
    """Whether the manifest file @path is tree @tree's committed one in bcachefs-test-images' manifests/ (or
    has its committed sha256): the seed still makes the tree."""
    with open(path, "rb") as f:
        got = f.read()
    for name, want in ((tree + ".tsv", got), (tree + ".sha256", (sha(got) + "\n").encode())):
        try:
            with open(os.path.join(MANIFESTS, name), "rb") as f:
                return f.read() == want
        except FileNotFoundError:
            continue
    return False


def run_both(args, imgs, base, p, key=b"", timeout=120, **places):
    """@args by bcw.exe and by bcw on Linux, each with an export directory of its own as OUT: both
    answers, and bcw.exe's directory."""
    out = base + ".wine.out"
    w = p.windows(args, imgs, key, timeout, out=out, **places)
    return w, p.native(args, imgs, key, timeout, out=base + ".native.out", **places), out


def check_refusal(t, name, img, p):
    code, msg, _ = REFUSALS[name]
    before = file_sha(img)
    good = True
    for cmd in (["list", "-R", IMGS], ["cat", IMGS, "files/size-1.bin"], ["export", IMGS, OUT]):
        w, n, out = run_both(cmd, [img], img, p)
        good &= t.check(w.returncode == code == n.returncode and re.search(msg, w.stderr) is not None
                        and (code == 0 or not os.path.exists(out)),
                        "%s: %s: exit %d (native %d), want %d and %r: %s"
                        % (name, cmd[0], w.returncode, n.returncode, code, msg, w.stderr[-300:]))
    good &= t.check(file_sha(img) == before, "%s: the image changed" % name)
    print("%-14s %s %s" % (name, "refused" if code else "read", ok(good)))
    return good


def damaged_wanted(args, code, want, w, n, m):
    """Whether bcw.exe's answer @w and bcw's @n are what DAMAGED wants of @args."""
    # the sha, not stdout: a recorded cat keeps its stdout's sha alone (Recorder)
    if w.returncode != code or n.returncode != code or (w.sha, w.files) != (n.sha, n.files):
        return False
    if code:
        return all(re.search(want, a.stderr) is not None for a in (w, n))
    if args[0] == "cat":
        return want in m and w.sha == m[want]["sha256"]
    return re.search(want, w.stdout) is not None


def rest_given(args, a, below, m):
    """Whether the answer @a to @args, LIST or EXPORT, is that of the undamaged image, whose manifest is @m, but for
    entries below the directory @below; which may be listed itself where @m has none. An export has its list too."""
    if args == LIST:
        got = parse_listing(a.stdout.decode())
        got.pop(LOST_FOUND, None)
        want, right = set(m), all(same_entry(m[p], e) for p, e in got.items() if p in m)
    else:
        got, want = {f: s for f, s in a.files.items() if f != SKIPPED}, {p for p, e in m.items() if e["kind"] == "f"}
        right = a.files.get(SKIPPED) == list_of(a) and all(m[p]["sha256"] == s for p, s in got.items() if p in m)
    needed = {p for p in want if not p.startswith(below + b"/")}
    return right and needed <= set(got) <= want | {below}


def check_damaged(t, name, img, p, m):
    """The DAMAGED row @name on its image @img; @m is the snapshots row's manifest."""
    before = file_sha(img)
    good = True
    for args, code, want in DAMAGED[name]:
        w, n, out = run_both(args, [img], img, p)
        good &= t.check(damaged_wanted(args, code, want, w, n, m) and (
                            rest_given(args, w, UNREAD[name], m) if args in (LIST, EXPORT) else not os.path.exists(out)),
                        "%s: %s: exit %d (native %d), want %d; files unlike native's: %s; want %r: %s"
                        % (name, asked(args), w.returncode, n.returncode, code,
                           sorted({f for f, _ in set(w.files.items()) ^ set(n.files.items())})[:5], want, w.stderr[-300:]))
    good &= t.check(file_sha(img) == before, "%s: the image changed" % name)
    print("%-14s damaged %s" % (name, ok(good)))
    return good


def answered(a):
    """What a reader's answer says of an image: its stdout and the files written, as two runs agree on them."""
    return mask_fresh(a.stdout), a.files


def lost_wanted(a, base, btree, what, code, roots=()):
    """Whether @a, an answer read from a LOST copy, is what it must be, @base being the undamaged image's, which has
    subvolumes at @roots."""
    line = MARKED_LINE if what == MARK else LOST_LINE
    said = re.search(line % (b"btrees: " + btree.encode()), a.stderr) is not None
    got, whole = answered(a), answered(base)
    if a.returncode != code or said != (code != 0):
        return False
    if what == CHECKSUM and code and set(a.files) & set(base.files):
        return False  # each btree is one node here: nothing is to be trusted
    if base.files and what != MARK and code:
        return not untrue(a, base) and (not a.files or any(named(a, p) for p in (b"", *base.files)))
    if what in (CHECKSUM, MARK):
        return got == whole
    if what == ROOT:
        return got != whole
    # a lost key can leave another in sight, of a file that is gone: named as unread then
    changed = got != whole or b"\nbcw: not read: " in a.stderr
    parts = {f for f in a.files if f not in base.files and saved_from(f) != f and named(a, saved_from(f))}
    text = got[0]
    if btree == "subvolumes":
        text = b"".join(line for line in text.splitlines(True) if not cut_short(line, whole[0]))
    got = text, {f: data for f, data in a.files.items() if f not in parts and not is_list(a, f)}
    return changed and any(got) and entries_of(got, roots) <= entries_of(whole, roots)


def cut_short(line, listing):
    """Whether @line of `bcw subvolumes` says that the way from the subvolume up to the root ends too early, all else in
    it being as in the undamaged @listing: with the newest key of a subvolume lost, fs/ takes the one before, whose
    snapshot does not have what was made in it since."""
    m = re.fullmatch(rb"((?:\S+ ){4})\([^()]+: disconnected at \d+\.\d+\)((?:/[^/]+)*)", line.rstrip(b"\r\n"))
    return m is not None and any(whole.startswith(m[1]) and whole[len(m[1]):].endswith(m[2])
                                 for whole in listing.splitlines())


def subvolume_roots(row):
    """The paths of the fixture row @row's subvolumes and snapshots, but for the first one's, by its golden."""
    return [line.split(b" ", 4)[4].strip(b"/") for line in subvolumes_golden(row).splitlines()][1:]


def entries_of(answer, roots):
    """The entries in answered() @answer, each by its path in the subvolume at one of @roots that holds it: with a
    lost key that says a file was deleted in one snapshot, fs/ shows the one of the snapshot it was made from, at the
    same path in that."""
    def inside(path):
        root = max((r for r in roots if path.startswith(r + b"/")), key=len, default=b"")
        return path.removeprefix(root + b"/")
    text, files = answer
    lines = [line.split(b" ", 4) for line in text.splitlines()]
    return {(*head, inside(path)) for *head, path in lines} | {(inside(f), s) for f, s in files.items()}


DAMAGE = {CHECKSUM: damage.break_nodes, ROOT: damage.drop_root, MARK: damage.mark_lost}


def lost_copies(whole, number, what):
    """(how many places are changed, the bytes) of a copy of the image @whole whose btree @number is damaged as LOST's
    @what says; for KEY of one for each set of keys, the newest first."""
    for back in itertools.count():
        data = bytearray(whole)
        changed = damage.break_keys(data, number, back) if what == KEY else DAMAGE[what](data, number)
        if changed or not back:
            yield changed, data
        if what != KEY or not changed:
            return


def check_lost(t, img, p, scratch):
    """The LOST copies of the undamaged image @img, by bcw.exe and by bcw on Linux."""
    with open(img, "rb") as f:
        whole = f.read()
    good, roots = True, subvolume_roots(DAMAGED_BASE)
    copy = os.path.join(scratch, "lost.img")
    for btree, number, what, args, code in LOST:
        base = p.native(args, [img], out=copy + ".base")
        for changed, data in lost_copies(whole, number, what):
            with open(copy, "wb") as f:
                f.write(data)
            w, n, _ = run_both(args, [copy], copy, p)
            wanted = changed > 0 and all(lost_wanted(a, base, btree, what, code, roots) for a in (w, n))
            # how the keys lie in sets depends on the build: a lost one that another set has too is damage that
            # changes no answer. That is right, but then the loss of another key must change it
            if wanted or what != KEY or not all(lost_wanted(a, base, btree, CHECKSUM, code) for a in (w, n)):
                break
        good &= t.check(wanted,
                        "lost data: %s's %s: %s: exit %d (native %d), want %d; %d places changed: %s"
                        % (btree, what, asked(args), w.returncode, n.returncode, code, changed, w.stderr[-300:]))
    print("%-14s %s" % ("lost-data", ok(good)))
    return good


def journal_copies(whole):
    """Copies of @whole, the bytes of an unclean image, that replay several journal entries: (what is wrong,
    its bytes, the code wanted, the line wanted on stderr or None, whether the answer is the undamaged one's; else it
    is that of the state before damage.left_out())."""
    base = bytearray(whole)
    middle, newest = damage.replaying_several(base)
    yield "nothing", base, 0, None, True
    # replayed as it is: what it says is right here, but nothing vouches for it
    bad = bytearray(base)
    damage.break_checksum(bad, middle)
    yield "a replayed entry", bad, Exit.READ, LOST_LINE % rb"journal entries: 1", True
    # the open leaves out a key it finds invalid: nobody knows any more what it was
    bad = bytearray(base)
    damage.drop_key(bad)
    yield "a key in a replayed entry", bad, Exit.READ, LOST_LINE % rb"the journal or a btree root, see above", True
    # not replayed: all it held is in the btrees since
    bad = bytearray(whole)
    damage.break_checksum(bad, damage.not_replayed(bad))
    yield "an entry not replayed", bad, 0, None, True
    # as a power cut leaves a write: the state before it
    bad = bytearray(base)
    damage.break_checksum(bad, newest)
    yield "the newest entry", bad, 0, TORN_LINE, False
    # nothing but its missing number shows it
    bad = bytearray(whole)
    damage.missing_newest(bad)
    yield "the newest entry's header", bad, 0, TORN_LINE, False


def state_before(a, base, names, others):
    """Whether the listing @a is @base without the entries @names, and at most @others of the rest differ in it. No
    two entries of the unclean row have the same name."""
    got, whole = (parse_listing(x.stdout.decode()) for x in (a, base))
    before = {p for p in whole if p.rpartition(b"/")[2] not in names}
    return len(whole) - len(before) == len(names) and set(got) == before and (
        sum(got[p] != whole[p] for p in got) <= others)


UNCLEAN_TRIES = 10


def usable_unclean(oracle, img, scratch):
    """The unclean image @img; or if its journal, which is as the kill left it, has too few entries to damage, another
    build of it. No reader is asked."""
    for i in range(UNCLEAN_TRIES):
        with open(img, "rb") as f:
            if damage.journal_will_do(f.read()):
                return img
        d = os.path.join(scratch, "unclean%d" % i)
        bti_out("build", "--out", d, "--row", "unclean", "--bcachefs-bin", *oracle.cmd)
        img = os.path.join(d, "unclean", "unclean.img")
    raise RuntimeError("no journal of %d unclean images will do" % UNCLEAN_TRIES)


def check_journal(t, img, p, scratch):
    """The unclean image @img with one journal entry's checksum wrong, by bcw.exe and by bcw on Linux."""
    img = usable_unclean(p.oracle, img, scratch)
    with open(img, "rb") as f:
        whole = f.read()
    good, copy = True, os.path.join(scratch, "journal.img")
    base, left_out = p.native(LIST, [img]), damage.left_out(whole)
    for what, data, code, line, same in journal_copies(whole):
        with open(copy, "wb") as f:
            f.write(data)
        w, n, _ = run_both(LIST, [copy], copy, p)
        if code:  # what was replayed can be anywhere
            for who, a in zip(("bcw.exe", "native"), run_both(EXPORT, [copy], copy, p)):
                good &= t.check(a.returncode == code and list(a.files) == [SKIPPED],
                                "journal: %s wrong: export: %s: exit %d, want %d and no file: %s"
                                % (what, who, a.returncode, code, sorted(a.files)[:3]))
        for who, a in (("bcw.exe", w), ("native", n)):
            damaged, torn = (re.search(x, a.stderr) is not None for x in (LOST_LINE % rb".*", TORN_LINE))
            wanted = damaged == (code != 0) and torn == (line == TORN_LINE) and (
                line is None or re.search(line, a.stderr) is not None)
            undamaged, before = answered(a) == answered(base), state_before(a, base, *left_out)
            good &= t.check(a.returncode == code and wanted and (undamaged if same else before),
                            "journal: %s wrong: %s: exit %d, want %d; answer %s: %s" % (
                                what, who, a.returncode, code, "as undamaged" if undamaged else
                                "of the state before" if before else "another", a.stderr[-300:]))
    print("%-14s %s" % ("lost-journal", ok(good)))
    return good


EARLY_TRIES = 40
NEEDED = {1: "inodes", 2: "dirents", 8: "subvolumes", 9: "snapshots"}


def format_early(oracle, img):
    """A new filesystem in @img, its format killed while some btree every filesystem needs was in the journal
    alone; those btrees."""
    for _ in range(EARLY_TRIES):
        with open(img, "wb") as f:
            f.truncate(64 << 20)
        with subprocess.Popen(oracle.command(["format", IMGS], [img]), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as p:
            while p.poll() is None and not journal_only(img):
                time.sleep(0.002)
            p.kill()
        early = journal_only(img)
        if early and not superblock.fields(img)["clean"]:
            return early
    raise RuntimeError("no format of %d was killed early enough" % EARLY_TRIES)


def journal_only(img):
    with open(img, "rb") as f:
        return sorted(NEEDED[b] for b in damage.unwritten(f.read(JOURNAL_END)) if b in NEEDED)


JOURNAL_END = 4 << 20  # past the first journal entries of a new 64 MiB image


def check_early(t, p, scratch, images=5):
    """Undamaged @images whose format was killed before their btrees were written: read, and no damage said."""
    good, img = True, os.path.join(scratch, "early.img")
    for _ in range(images):
        early = format_early(p.oracle, img)
        w, n, _ = run_both(LIST, [img], img, p)
        good &= t.check(all(a.returncode == 0 and b"\nbcw: " not in a.stderr for a in (w, n)),
                        "killed early, %s in the journal alone: exit %d (native %d), want 0: %s"
                        % (", ".join(early), w.returncode, n.returncode, w.stderr[-300:]))
    print("%-14s %s" % ("killed-early", ok(good)))
    return good


PART = re.compile(rb"\.incomplete(-\d+)?$")  # what bcw puts after the name of a file it read a part of
UNVERIFIED = re.compile(rb"\.unverified(-\d+)?(\.[^./]+)?$")  # and before the last ending of one that it cannot verify


def saved_from(path):
    """The file of the image that bcw saved as @path under --rescue; @path itself if its name says nothing of that."""
    if PART.search(path):
        return PART.sub(b"", path)
    return UNVERIFIED.sub(lambda m: m[2] or b"", path)


SKIPPED = b"bcw-skipped.txt"  # bcw's list of all that an export did not copy, or not whole


def is_list(a, path):
    """Whether bcw's answer @a says that the file @path it wrote is its list."""
    return re.fullmatch(rb"bcw-skipped(-\d+)?\.txt", path) is not None and b"  (list: %s)\n" % path in a.stderr


def list_of(a):
    """The sha256 of the list that bcw's answer @a must have written: every line that names an unread entry, then
    those that cannot be verified, those past the output limit, then the symlinks and special files. For at
    most 100 of each, as past that stderr names no more."""
    return sha(b"".join(line + b"\n" for kind in (rb"not read", rb"not verified", rb"too large", rb"not supported")
                        for line in re.findall(rb"(?m)^bcw: (%s: .*?)\r?$" % kind, a.stderr)))


def unsupported(a):
    """How many symlinks and special files bcw's answer @a names."""
    return len(re.findall(rb"(?m)^bcw: not supported: ", a.stderr))


def ending(copied, damaged, rescue=False, left_out=0, others=0):
    """The end of an export of an image not known to be damaged, with @copied files, and @damaged ones that were skipped,
    or saved in part (@rescue), @left_out good ones, and @others that are symlinks or special files."""
    def count(n, what):
        return b"\n  %d %s" % (n, what if n != 1 else what.replace(b"files", b"file").replace(b"symlinks", b"symlink").replace(b"they", b"it").replace(b"them", b"it"))
    text = b"\nbcw: Export finished with errors."
    text += count(copied, b"files copied") if copied else b""
    text += count(damaged, b"damaged files saved as NAME.incomplete, as far as they can be read" if rescue else b"damaged files skipped")
    if left_out:
        text += count(left_out, b"good files left out: --rescue --all copies them too")
    text += count(others, b"symlinks or special files left out: not supported yet") if others else b""
    text += b"\n  (list: %s)\n" % SKIPPED
    again = b"To save what can be read of the skipped %s, run it again with --rescue.\n"
    return text if rescue else text + again % (b"file" if damaged == 1 else b"files")


@functools.lru_cache(maxsize=8)
def unread_paths(text, before=b""):
    """The paths that the lines of bcw's @text that start with @before name as not there or not verified, their bytes: bcw
    writes only what cannot be printed as \\xHH. No name on Windows has a colon."""
    shown = re.findall(rb"(?m)^%s(?:not read|not verified|too large): /(.*?): " % before, text)
    return {re.sub(rb"\\(?:x([0-9a-f]{2})|\\)", lambda m: bytes([int(m[1], 16)]) if m[1] else b"\\", p) for p in shown}


def named(a, path):
    """Whether bcw's answer @a says that @path of the image could not be read."""
    return path in unread_paths(a.stderr, b"bcw: ")


def listed_paths(a):
    return unread_paths(a.listed)


def refused(a):
    """Whether bcw's answer @a is that nothing was exported, as the top directory could not be read: its last line says why,
    and there is no end of an export."""
    return not a.files and re.search(rb"(^|\n)bcw: .*\n\Z", a.stderr) and b"bcw: Export " not in a.stderr


def untrue(a, base):
    """The files that bcw's export @a of a damaged image wrote under their own name, though @base, the undamaged one's,
    has none or another there; and those missing though neither they nor a directory above them is named (R1, R2):
    on stderr, or if there are more than the 100 of a kind that it names there, in its list. None if it ended before the
    export began, as the top directory is lost."""
    if refused(a):
        return []
    more = listed_paths(a) if b": more, only counted from here on" in a.stderr else set()

    def said(path):
        return path in more or named(a, path)
    wrong = [f for f, s in sorted(a.files.items()) if s != base.files.get(f) and not is_list(a, f)
             and not (saved_from(f) != f and said(saved_from(f)))]
    above = {f: [b"", *(f[:i] for i, c in enumerate(f) if c == ord("/")), f] for f in base.files}
    return wrong + [f for f in sorted(set(base.files) - set(a.files)) if not any(said(p) for p in above[f])]


def unexplained(a, base, rescue=False):
    """What is wrong with @a, bcw's export of a damaged image, beside @base, the undamaged one's: every file must be
    the undamaged image's, or named as unread and then not there under its own name, whatever else is said of the
    image. A part of a file may be there if it was asked for (@rescue)."""
    if a.returncode not in CLEAN_CODES:
        return ["exit %d" % a.returncode]
    if a.returncode not in (0, Exit.READ):
        return ["exit %d, but files written" % a.returncode] if a.files else []
    if a.returncode and refused(a):
        return []
    wrong = [] if a.returncode or a.files == base.files else ["exit 0, but not the undamaged image's files"]
    for f, data in sorted(a.files.items()):
        part_of = saved_from(f)
        if f not in base.files and is_list(a, f):
            continue
        if named(a, f):
            wrong.append("%r named as unread, but there" % f)
        elif part_of != f and f not in base.files and not rescue:
            wrong.append("%r is a part, which nobody asked for" % f)
        elif data != base.files.get(f) and not (part_of != f and named(a, part_of)):
            wrong.append("%r with other data" % f)
    for f in sorted(set(base.files) - set(a.files)):
        above = [f[:i] for i, c in enumerate(f) if c == ord("/")]
        if not any(named(a, p) for p in [b"", *above, f]):
            wrong.append("%r missing, and not named" % f)
    return wrong


def all_but(a, base, gone):
    """Whether bcw's answer @a, a listing or an export, is @base but for the paths @gone, each named as unread; by an
    export as it goes and in its list, and counted at its end."""
    (lines, files), (all_lines, all_files) = ((parse_listing(x.stdout.decode()), x.files) for x in (a, base))
    rest = {path: s for path, s in all_files.items() if path not in gone}
    ends = True
    if base.files:
        ends = a.stderr.endswith(ending(len(rest), len(gone), others=unsupported(base)))
        rest[SKIPPED] = list_of(a)
    return (a.returncode == Exit.READ and ends and all(named(a, path) for path in gone)
            and lines == {path: e for path, e in all_lines.items() if path not in gone}
            and files == rest)


def check_rescue(t, img, p, scratch):
    """What the export of a damaged image gives and says, by bcw.exe and by bcw on Linux: copies of the undamaged
    @img with one file's data damaged, with one inode missing, and `bti mutate`'s bit flips of its row."""
    with open(img, "rb") as f:
        whole = f.read()
    good, copy = True, os.path.join(scratch, "rescue.img")
    listed, base = (p.native(args, [img], out=copy + ".base") for args in (LIST, EXPORT))
    sector = p.native(["cat", IMGS, "keep/k"], [img]).stdout[:512]
    shared = {f for f, s in base.files.items() if s == base.files[b"keep/k"]}  # in the snapshots too
    for what, change, args, undamaged, gone in (
            ("a file's data", lambda d: damage.break_data(d, sector), EXPORT, base, shared),
            ("an inode", lambda d: damage.break_dirent(d, b"d.v2"), LIST, listed, {b"snaps/s1/.stage/d.v2"}),
            ("an inode", lambda d: damage.break_dirent(d, b"d.v2"), EXPORT, base, {b"snaps/s1/.stage/d.v2"})):
        data = bytearray(whole)
        changed = change(data)
        with open(copy, "wb") as f:
            f.write(data)
        for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
            good &= t.check(changed > 0 and all_but(a, undamaged, gone),
                            "rescue: %s: %s: %s: exit %d, want %d, all but %s, and those named; %d places changed: %s"
                            % (what, args[0], who, a.returncode, Exit.READ, sorted(gone), changed, a.stderr[-300:]))
    for name, how in variants(img, DAMAGED_BASE):
        if how[0] == "truncate":
            continue
        mutate(img, copy, how)
        for args in (EXPORT, RESCUE):
            for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
                wrong = unexplained(a, base, args == RESCUE)
                good &= t.check(not wrong, "rescue: %s: %s: %s: exit %d: %s"
                                % (name, asked(args), who, a.returncode, wrong[:5]))
    print("%-14s %s" % ("rescue", ok(good)))
    return good


BIG = b"files/size-1500000.bin"
# What check_parts() damages: a file read in more than one piece, and one of which every extent is compressed
PARTS = {"v1.40-plain": (BIG, False), "compress-zstd": (b"text/5.txt", True)}


def broken_extents(extents):
    """The sets of @extents to damage together: the first, one in the middle, the last, and all these."""
    some = [extents[0], extents[len(extents) // 2], extents[-1]]
    return [("first", some[:1]), ("middle", some[1:2]), ("last", some[2:]), ("first, middle, last", some)]


def check_parts(t, row, img, p, scratch):
    """Copies of @row's image @img with extents of one file damaged. Without --rescue nothing of that file may be there;
    with it all but those extents, byte for byte at its place, under a name that says it is a part. Every other file
    must be right. Where the extents are is known from the oracle."""
    path, compressed = PARTS[row]
    with open(img, "rb") as f:
        whole = f.read()
    base = p.native(EXPORT, [img], out=os.path.join(scratch, "base"))
    text = p.native(["cat", IMGS, path.decode()], [img]).stdout
    extents = damage.extents(p.oracle(["list", "-b", "extents", IMGS], [img]).stdout, len(text))
    good = t.check(sha(text) == base.files[path] and len(extents) >= 3 and all(e.compressed == compressed for e in extents),
                   "parts: %s: %r is not the file wanted: %s" % (row, path, extents))
    copy = os.path.join(scratch, "parts.img")
    for which, broken in broken_extents(extents):
        data, part = bytearray(whole), bytearray(text)
        for e in broken:
            data[e.at] ^= 1
            part[e.start:e.end] = bytes(min(e.end, len(text)) - e.start)
        with open(copy, "wb") as f:
            f.write(data)
        missing = sum(min(e.end, len(text)) - e.start for e in broken)
        rest = {f: s for f, s in base.files.items() if f != path}
        for args, want, said in (
                (EXPORT, rest, b""),
                (RESCUE, {**rest, path + b".incomplete": sha(part)},
                 b"; %d of its %d bytes are missing, " % (missing, len(text))),
                (RESCUE_ONLY, {path + b".incomplete": sha(part)},
                 b"; %d of its %d bytes are missing, " % (missing, len(text)))):
            for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
                want = {**want, SKIPPED: list_of(a)}
                good &= t.check(a.returncode == Exit.READ and a.files == want and named(a, path) and said in a.stderr
                                and a.stderr.endswith(ending(0, 1, True, len(rest)) if args == RESCUE_ONLY
                                                        else ending(len(rest), 1, args == RESCUE, others=unsupported(base))),
                                "parts: %s: %s: %s: %s: exit %d, want %d and %r; files not as wanted: %s: %s"
                                % (row, which, asked(args), who, a.returncode, Exit.READ, said,
                                   sorted(set(a.files.items()) ^ set(want.items()))[:5], a.stderr[-300:]))
    print("%-14s %s %s" % ("parts", row, ok(good)))
    return good


def check_counts(t, img, p, scratch):
    """Copies of the image @img of v1.40-plain in which the inode of BIG says something else than its extents do. Of a
    healthy image that proves nothing; of one marked as having lost data BIG is then a damaged file (R1, R2, R4)."""
    with open(img, "rb") as f:
        whole = f.read()
    base = p.native(EXPORT, [img], out=os.path.join(scratch, "base"))
    text = p.native(["cat", IMGS, BIG.decode()], [img]).stdout
    size, sectors, cut = len(text), (len(text) + 511) // 512, 1000000
    rest = {f: s for f, s in base.files.items() if f != BIG}
    good, copy = t.check(sha(text) == base.files[BIG], "counts: %r is not the file wanted" % BIG), os.path.join(scratch, "c.img")
    for what, change, marked, args, part in (
            ("8 sectors too many", {"new_sectors": sectors + 8}, False, EXPORT, None),
            ("8 sectors too many", {"new_sectors": sectors + 8}, True, EXPORT, b""),
            ("8 sectors too many", {"new_sectors": sectors + 8}, True, RESCUE, text),
            ("8 too many, said to be unsure", {"new_sectors": sectors + 8, "flags": damage.SECTORS_DIRTY}, True, EXPORT, None),
            ("data past the end", {"new_size": cut}, True, EXPORT, b""),
            ("data past the end", {"new_size": cut}, True, RESCUE, text[:cut])):
        data = bytearray(whole)
        changed = damage.change_inodes(data, sectors, size, **change)
        if marked:
            damage.mark_lost(data, 0)
        with open(copy, "wb") as f:
            f.write(data)
        for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
            want = base.files if part is None else {**rest, SKIPPED: list_of(a)}
            if part:
                want[BIG + b".incomplete"] = sha(part)
            good &= t.check(changed == 1 and a.returncode == (Exit.READ if marked else 0) and a.files == want
                            and named(a, BIG) == (part is not None),
                            "counts: %s%s: %s: %s: exit %d; %d inodes changed; files not as wanted: %s: %s"
                            % (what, ", marked" if marked else "", asked(args), who, a.returncode, changed,
                               sorted(set(a.files.items()) ^ set(want.items()))[:5], a.stderr[-300:]))
    print("%-14s %s" % ("counts", ok(good)))
    return good


DROPPED = b"Superblock section journal_v2: 8 bytes past its last whole entry, dropped"


def check_repaired(t, img, p, scratch):
    """A copy of the image @img whose superblock has a section with a partial entry at its end, which holds nothing: the open
    drops it and says so, and every answer is the undamaged image's."""
    with open(img, "rb") as f:
        data = bytearray(f.read())
    changed, good, copy = damage.lengthen_field(data, damage.FIELD_JOURNAL_V2), True, os.path.join(scratch, "repaired.img")
    with open(copy, "wb") as f:
        f.write(data)
    for args in (["show-super", IMGS], LIST, EXPORT):
        base = p.native(args, [img], out=copy + ".base")
        for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
            same = (a.stdout.splitlines(), a.files) == (base.stdout.splitlines(), base.files)
            good &= t.check(changed > 0 and a.returncode == 0 == base.returncode and same and DROPPED in a.stderr,
                            "repaired superblock: %s: %s: exit %d, want 0; %d copies changed; %s answer: %s"
                            % (asked(args), who, a.returncode, changed, "the same" if same else "another", a.stderr[-300:]))
    print("%-14s %s" % ("repaired-super", ok(good)))
    return good


def check_above(t, img, p, scratch):
    """Copies of the image @img, whose btrees have more than one level and nearly all files in one directory, with the nodes
    above the leaves damaged, or the leaves with that directory's names but for the first, also so that they cannot be
    read: no file is to be trusted, and finding that out must not end bcw."""
    with open(img, "rb") as f:
        whole = f.read()
    good, copy = True, os.path.join(scratch, "above.img")
    base = p.native(EXPORT, [img], out=copy + ".base")
    above = [("%s above the leaves" % btree, functools.partial(damage.break_above, number=number, keys=keys), keys)
             for btree, number in (("extents", 0), ("inodes", 1), ("dirents", 2)) for keys in (False, True)]
    later = [(place, functools.partial(damage.break_later_leaves, number=2, field=field), False) for place, field in
             (("dirents in later leaves", damage.CSUM), ("dirents in later leaves, not readable", damage.MAGIC))]
    for place, change, keys in (*above, *later):
        data = bytearray(whole)
        changed = change(data)
        with open(copy, "wb") as f:
            f.write(data)
        for args in (EXPORT, RESCUE):
            for who, a in zip(("bcw.exe", "native"), run_both(args, [copy], copy, p)):
                wrong = untrue(a, base) or sorted(set(a.files) & set(base.files))
                good &= t.check(changed > 0 and a.returncode == Exit.READ and not wrong,
                                "%s: %s: %s: %s: exit %d, want %d; %d nodes changed; %d files wrong, trusted or missing "
                                "without a word: %s: %s" % (place, KEY if keys else CHECKSUM, asked(args), who, a.returncode,
                                                            Exit.READ, changed, len(wrong), wrong[:3], a.stderr[-300:]))
    print("%-14s %s" % ("above-leaves", ok(good)))
    return good


# The files of format_own()'s filesystems. Upstream's format writes no inline data, whatever the size
OWN = {"data": 1500000, "small": 9000, "empty": 0}
HOLE = 1 << 20  # and "hole", without any data


def own_data(name):
    return random.Random("own " + name).randbytes(OWN[name])


def format_own(oracle, scratch, options, images):
    """New @images in @scratch, one filesystem formatted with @options that holds the files OWN and "hole"; their paths."""
    src, imgs = os.path.join(scratch, "own"), [os.path.join(scratch, i) for i in images]
    shutil.rmtree(src, ignore_errors=True)
    os.mkdir(src)
    for name in OWN:
        with open(os.path.join(src, name), "wb") as f:
            f.write(own_data(name))
    for path, size in [(os.path.join(src, "hole"), HOLE), *((i, 64 << 20) for i in imgs)]:
        with open(path, "wb") as f:
            f.truncate(size)
    r = run(oracle.command(["format", "-q", *options, "--source=" + src, IMGS], imgs))
    if r.returncode:
        raise RuntimeError("format %s exited %d: %s" % (options, r.returncode, r.stderr[-300:]))
    return imgs


UNCHECKED = (b"\nbcw: Export finished. 4 files copied.\n"
             b"  2 files have no checksums, so damage in them cannot be noticed.\n")


def check_unchecked(t, p, scratch):
    """A filesystem whose data has no checksums, and that with a changed byte in a file: nobody can notice it, so bcw copies
    all and says of how many files that is so. Not of an empty one or a hole, nor of any with checksums."""
    good, sector = True, own_data("small")[:512]
    for options, end in ((["--data_checksum=none"], UNCHECKED), (["--nocow"], UNCHECKED),
                         ([], b"bcw: Export finished. 4 files copied.\n")):
        img, = format_own(p.oracle, scratch, options, ["unchecked.img"])
        base = p.native(EXPORT, [img], out=img + ".base")
        copies = [("whole", base.files)]
        if options:
            copies.append(("a changed byte", {**base.files, b"small": sha(bytes([sector[0] ^ 1]) + own_data("small")[1:])}))
        good &= t.check(base.files.get(b"data") == sha(own_data("data")), "unchecked: %s: the image is not the one wanted" % options)
        for what, want in copies:
            changed = 1
            if what != "whole":
                with open(img, "r+b") as f:
                    data = bytearray(f.read())
                    changed = damage.break_data(data, sector)
                    f.seek(0)
                    f.write(data)
            for who, a in zip(("bcw.exe", "native"), run_both(EXPORT, [img], img, p)):
                good &= t.check(changed == 1 and a.returncode == 0 and a.files == want and a.stderr.endswith(end),
                                "unchecked: %s: %s: %s: exit %d, want 0; %d places changed: %s"
                                % (options, what, who, a.returncode, changed, a.stderr[-300:]))
    print("%-14s %s" % ("unchecked", ok(good)))
    return good


NO_DISK = (rb"(?s)\nbcw: Export finished, but a disk of this file system is missing \(1 of 2 given\)\.\n.*"
           rb"\nGive all its image files together, joined by `[:;]`\. Then export again into an empty folder\.\r?\n\Z")


def check_one_disk(t, p, scratch):
    """Each of the two images of a filesystem whose index is on both and whose data is not: what bcw cannot read alone it may
    not call damaged, and all images are what helps, not --rescue."""
    imgs = format_own(p.oracle, scratch, ["--metadata_replicas=2", "--data_replicas=1"], ["disk0.img", "disk1.img"])
    base, good, skipped = p.native(EXPORT, imgs, out=imgs[0] + ".base"), True, 0
    for img in imgs:
        for args in (EXPORT, RESCUE):
            for who, a in zip(("bcw.exe", "native"), run_both(args, [img], img, p)):
                wrong = untrue(a, base)
                skipped += len(set(base.files) - set(a.files))
                called = [w for w in (b" damaged file", b": damaged: ", b"--rescue") if w in a.stderr]
                good &= t.check(base.returncode == 0 and a.returncode == Exit.READ and not wrong and not called
                                and re.search(NO_DISK, a.stderr) is not None,
                                "one disk: %s: %s: exit %d, want %d; says %s; wrong or missing without a word: %s: %s"
                                % (asked(args), who, a.returncode, Exit.READ, called, wrong[:3], a.stderr[-300:]))
    good &= t.check(skipped > 0, "one disk: every file could be read from each image alone")
    print("%-14s %s" % ("one-disk", ok(good)))
    return good


# A filesystem whose writer is killed after it took snapshots, by bc-fixture's ops: what is done and shut down before; what is
# changed then, before the snapshots and after them
SHUT_DOWN = "mkdir /d\ntouch /d/old 644 1500000000000000000\ntouch /d/gone 644 1500000000000000000\nsubvol /vol\nmkdir /vol/v\n"
UNPLUGGED = ("rename /d/old /d/renamed\nunlink /d/gone\ntouch /d/new 640 1400000000000000000\nmkdir /d/sub\n"
             "touch /d/sub/deep 600 1400000000000000000\nsubvol /vol2\nrename /vol/v /vol/w\nmkdir /vol/in\n"
             "snapshot / /snap\nsnapshot /vol /volsnap ro\nmkdir /d/after\nmkdir /last\n")
BUSY = "rename /last /last2\nrename /last2 /last\n" * 20000  # keeps the writer from its end
CHANGED = {b"renamed", b"new", b"sub", b"deep", b"vol2", b"w", b"in", b"after", b"last"}  # the names in the journal
FOUND = {b"d/renamed", b"d/new", b"d/after", b"vol2", b"vol/in", b"snap/d/renamed", b"snap/d/sub/deep", b"volsnap/w", b"volsnap/in"}
UNPLUG_TRIES = 10


def unplug(cmd, img):
    """The writer @cmd of the image @img killed once CHANGED is in its newest journal entry; the image's bytes, or None if
    it ended before. It is stopped for each look, as it would soon use its journal again."""
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as p:
        try:
            while p.poll() is None:
                p.send_signal(signal.SIGSTOP)
                with open(img, "rb") as f:
                    data = f.read()
                # it is often in a btree node first, which counts for nothing until the journal is written
                if b"last\0" in data and CHANGED <= damage.newest_names(data):
                    return bytearray(data)
                p.send_signal(signal.SIGCONT)
                time.sleep(0.002)
        finally:
            p.kill()  # also ends one that is stopped
    return None


def format_unplugged(oracle, scratch, fixture):
    """A new image in @scratch with UNPLUGGED in its journal. The writer may have written the inodes since: that is undone,
    so that they are in the journal alone."""
    ops = [os.path.join(scratch, name) for name in ("shut-down.ops", "unplugged.ops")]
    for path, text in zip(ops, (SHUT_DOWN, UNPLUGGED + BUSY)):
        with open(path, "w") as f:
            f.write(text)
    why = "the writer ended"
    for _ in range(UNPLUG_TRIES):
        img, = format_own(oracle, scratch, [], ["unplugged.img"])
        r = run([fixture, img, ops[0]])
        if r.returncode:
            raise RuntimeError("bc-fixture exited %d: %s" % (r.returncode, r.stderr[-300:]))
        data = unplug([fixture, img, ops[1]], img)
        try:
            if data:
                damage.not_written_since(data, damage.INODES)
                with open(img, "wb") as f:
                    f.write(data)
                return img
        except ValueError as e:  # it was too fast
            why = e
    raise RuntimeError("no journal of %d killed writers will do: %s" % (UNPLUG_TRIES, why))


def check_unplugged(t, p, scratch, fixture):
    """A filesystem that was not shut down after snapshots were taken: every answer, dates too, is that of a copy that Linux
    has recovered."""
    img, copy = format_unplugged(p.oracle, scratch, fixture), os.path.join(scratch, "recovered.img")
    shutil.copyfile(img, copy)
    fsck, there = p.oracle(["fsck", "-y", IMGS], [copy]), set(parse_listing(p.native(LIST, [copy]).stdout.decode()))
    good = t.check(fsck.returncode == 0 and FOUND <= there, "unplugged: fsck: exit %d, want 0; not there: %s: %s"
                   % (fsck.returncode, sorted(FOUND - there), fsck.stderr[-300:]))
    for args in (LIST, EXPORT, SUBVOLUMES):
        base = p.native(args, [copy], out=copy + ".base")
        for who, a in zip(("bcw.exe", "native"), run_both(args, [img], img, p)):
            differ = set(a.stdout.splitlines()) ^ set(base.stdout.splitlines())
            good &= t.check(a.returncode == 0 == base.returncode and not differ and a.files == base.files,
                            "unplugged: %s: %s: exit %d, want 0; not as Linux recovers it: %s: %s"
                            % (asked(args), who, a.returncode, sorted(differ)[:4], a.stderr[-300:]))
    print("%-14s %s" % ("unplugged", ok(good)))
    return good


def check_losses(t, built, p, work, fixture=None):
    """The checks of what fs/ loses and reads past, on the rows that were built; how many passed whole. @fixture is
    there if a row that needs it was built."""
    def own(check):
        return lambda t, img, p, scratch: check(t, p, scratch)
    checks = [(DAMAGED_BASE, check_lost), (DAMAGED_BASE, check_rescue),
              *((row, functools.partial(check_parts, row=row)) for row in PARTS),
              ("v1.40-plain", check_counts), ("v1.40-plain", check_repaired), ("big-dir", check_above), ("unclean", check_journal),
              ("unclean", own(check_early)), ("v1.40-plain", own(check_unchecked)), ("multi-2dev", own(check_one_disk)),
              (DAMAGED_BASE, own(functools.partial(check_unplugged, fixture=fixture)))]
    passed = 0
    for row, check in checks:
        if row not in built.rows or row in built.blocked():
            continue
        with tempfile.TemporaryDirectory(dir=work) as scratch:
            try:
                passed += check(t, img=built.row(row)[0][0], p=p, scratch=scratch)
            except STOPS as e:
                t.check(False, "lost data: %s: %s: %s" % (row, type(e).__name__, e))
    return passed


def check_limits(t, work, p, counts):
    """The output cap (bcw --max-output): over it, cat and export exit 8 and write nothing."""
    imgs = [os.path.join(work, "v1.40-plain", "v1.40-plain.img")]
    if not t.check(os.path.exists(imgs[0]), "output limit: %s was not built" % imgs[0]):
        return
    good = True
    for cmd in (["cat", "--max-output", "1", IMGS, "files/size-4096.bin"],
                ["export", "--max-output", "1", IMGS, OUT]):
        w, n, out = run_both(cmd, imgs, imgs[0] + ".limit", p)
        good &= t.check(w.returncode == Exit.TOO_BIG == n.returncode and not w.stdout and not os.path.exists(out)
                        and b"output limit" in w.stderr,
                        "output limit: %s: exit %d (native %d), want %d and nothing written: %s"
                        % (cmd[0], w.returncode, n.returncode, Exit.TOO_BIG, w.stderr[-300:]))
    counts["output_limited"] += good
    print("%-14s %s" % ("output-limit", ok(good)))


class Images:
    """The rows of a build's (or a pack's) @index, image rows first, each in @order (bti's list order; rows it
    leaves out come last): what `bti build` made of each row, and where its files are."""
    def __init__(self, index, order):
        self.index = index
        rows = index["rows"]
        known = [n for n in order if n in rows] + sorted(set(rows) - set(order))
        self.rows = [n for n in known if rows[n]["base"] is None]
        register(index)

    def entry(self, name):
        """@name's index entry, if it was built (or reused); else an error that says why not."""
        e = self.index["rows"].get(name)
        if e is None:
            raise RuntimeError("not in %s" % INDEX)
        if e["status"] not in DONE:
            raise RuntimeError("bti build: %s: %s" % (e["status"], e.get("why")))
        return e

    def blocked(self):
        """row -> why, of the image rows bti could not build without an engine (BLOCKED)."""
        return {n: self.index["rows"][n].get("why") for n in self.rows if self.index["rows"][n]["status"] == "blocked"}


class Built(Images):
    """The images `bti build` made in @work, as its index.json has them."""
    def __init__(self, work, order):
        super().__init__(read_index(work), order)
        self.work = work

    def row(self, row):
        d = os.path.join(self.work, row)
        imgs = [os.path.join(d, i["name"]) for i in self.entry(row)["images"]]
        return imgs, read_manifest(os.path.join(d, "manifest.tsv"))

    def changed(self, name):
        """The image of refusal or damaged row @name."""
        return os.path.join(self.work, name, self.entry(name)["images"][0]["name"])


class Bundle(Images):
    """The images of the bundle @path, unpacked in @work, and its recorded answers."""
    def __init__(self, path, work):
        with open(os.path.join(path, "bundle.json")) as f:
            content = json.load(f)
        super().__init__(read_index(path), content["order"])
        self.path, self.work = path, work
        self.images, self.answers = content["images"], content["answers"]

    def unpack(self, img):
        name = os.path.basename(img)
        try:
            with gzip.open(os.path.join(self.path, name + ".gz")) as src, open(img, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        except (EOFError, zlib.error) as e:
            raise RuntimeError("%s.gz: %s" % (name, e)) from e
        if file_sha(img) != self.images.get(name):
            raise RuntimeError("%s is not the image the answers were recorded from" % name)
        return img

    def row(self, row):
        imgs = self.entry(row)["images"]
        d = os.path.join(self.work, row)
        os.makedirs(d)
        manifest = os.path.join(d, "manifest.tsv")
        shutil.copyfile(os.path.join(self.path, row + ".tsv"), manifest)
        return [self.unpack(os.path.join(d, i["name"])) for i in imgs], read_manifest(manifest)

    def changed(self, name):
        img = self.entry(name)["images"][0]["name"]
        d = os.path.join(self.work, name)
        os.makedirs(d, exist_ok=True)
        return self.unpack(os.path.join(d, img))


def write_bundle(path, work, built, answers, order):
    """DIR of `corpus.py bundle` (docs/contracts/test-images.md, "The bundle"): `bti pack` of every row of
    @built, and bundle.json: the image hashes, the answers, the rows' order."""
    names = [n for n, e in built.index["rows"].items() if e["status"] in DONE]
    bti_out("pack", "--from", work, "--out", path, *[a for n in names for a in ("--row", n)])
    packed = read_index(path)
    images = {i["name"]: i["sha256"] for e in packed["rows"].values() for i in e["images"]}
    with open(os.path.join(path, "bundle.json"), "w") as f:
        json.dump({"images": images, "answers": answers, "order": order}, f, indent=1)


# what stops one row or refusal, and fails it, but not the run
STOPS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


def check_images(t, source, p, work, blocked_ok=True):
    """Every check of @source's rows: the image rows, the refusals, the damaged rows (with snapshots among
    them) and the output limit: the counts. A BLOCKED row is counted, or with @blocked_ok false, fails."""
    counts = {"images": 0, "list_match": 0, "hash_match": 0, "show_super_match": 0, "refused_correctly": 0,
              "compressed_rows_verified": 0, "blocked_rows": 0, "images_unchanged": 0, "old_version_rows": 0,
              "unclean_rows": 0, "casefold_rows": 0, "big_dir_rows": 0, "multi_device_rows": 0, "encrypted_rows": 0,
              "snapshot_rows": 0, "damaged_subvol": 0,
              "refused_future": 0, "future_compatible_read": 0,
              "refused_damaged": 0, "output_limited": 0}
    blocked = source.blocked()
    counts["blocked_rows"] = len(blocked)
    manifests = {}
    for row in source.rows:
        if row in blocked:
            t.check(blocked_ok, "%s: BLOCKED: %s" % (row, blocked[row]))
            continue
        try:
            imgs, m = source.row(row)
            manifests[row] = m
            counts["images"] += 1
            check_image(t, row, imgs, m, p, os.path.join(work, row), counts, source.entry(row))
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (row, type(e).__name__, e))
    for name, expected in REFUSALS.items():
        try:
            counts[expected[-1]] += check_refusal(t, name, source.changed(name), p)
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (name, type(e).__name__, e))
    for name in DAMAGED if DAMAGED_BASE in manifests else ():
        try:
            counts["damaged_subvol"] += check_damaged(t, name, source.changed(name), p, manifests[DAMAGED_BASE])
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (name, type(e).__name__, e))
    check_limits(t, work, p, counts)
    counts["checks"], counts["passes"] = t.checks, t.passes
    return counts


def check_image(t, row, imgs, m, p, d, counts, entry):
    spec = SPECS[row]
    t.check(manifest_matches(entry["tree"], os.path.join(d, "manifest.tsv")),
            "%s: the manifest differs from bcachefs-test-images' manifests/%s" % (row, entry["tree"]))
    held = check_self(t, row, entry)
    counts["compressed_rows_verified"] += held and compressed(entry)
    before = [file_sha(i) for i in imgs]
    r = check_row(t, row, imgs, m, p, d)
    r["extra"] &= held
    if spec["fixture"]:
        r["extra"] &= check_subvolumes(t, row, imgs, p)
    if spec["locked"]:
        r["extra"] &= check_locked(t, row, imgs, p, d)
        if p.console:
            r["extra"] &= check_console(t, row, imgs, p)
    unchanged = t.check([file_sha(i) for i in imgs] == before, "%s: the reads changed the image" % row)
    counts["images_unchanged"] += unchanged
    counts["list_match"] += r["list"]
    counts["hash_match"] += r["hash"]
    counts["show_super_match"] += r["super"]
    counts["refused_correctly"] += bool(r["refused"])
    whole = r["list"] and r["hash"] and r["super"] and r["extra"] and unchanged
    for flag, key in (("empty", "old_version_rows"), ("unclean", "unclean_rows"), ("aliases", "casefold_rows"),
                      ("locked", "encrypted_rows"), ("fixture", "snapshot_rows")):
        counts[key] += bool(spec[flag]) and whole
    counts["big_dir_rows"] += "dirent btree nodes" in (entry.get("self_checks") or {}) and whole
    counts["multi_device_rows"] += spec["devices"] > 1 and whole
    print("%-14s list %s  data %s  show-super %s  unchanged %s%s" % (
        row, ok(r["list"]), ok(r["hash"]), ok(r["super"] and r["extra"]), ok(unchanged),
        "" if r["refused"] is None else "  export refused %s" % ok(r["refused"])), flush=True)


def report(t, counts):
    """The counts and the first failures, printed; the exit code."""
    print("images %d, checks %d, passes %d" % (counts["images"], t.checks, t.passes))
    for f in t.failures[:40]:
        print("FAIL:", f)
    return 0 if not t.failures else 1


ANNOTATIONS = 10  # GitHub keeps no more errors of one step


def annotate(failures):
    """On GitHub the first @failures as error annotations, a line each: a job's log needs a login, these do not
    (scripts/ci-findings.py)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    for f in failures[:ANNOTATIONS]:
        line = " ".join(f.split()).encode("ascii", "backslashreplace").decode()
        print("::error::" + line.replace("%", "%25"), flush=True)


def cmd_check(work, oracle, native, exe, results, writer=None, fixture=None, profile=FULL):
    build_images(work, profile, oracle, writer, fixture, rows=list(DAMAGED))  # damaged rows: --subset too
    built = Built(work, [r for r, _ in profile_rows(profile)])
    for row, why in built.blocked().items():
        print("%-14s BLOCKED: %s" % (row, why))
    t = Tally()
    p = programs(oracle, native, exe)
    counts = check_images(t, built, p, work)
    counts["lost_data"] = check_losses(t, built, p, work, fixture)
    counts["checks"], counts["passes"] = t.checks, t.passes
    write_results(results, counts, "check: bcw.exe under Wine vs the generator, bcw native and the oracle")
    return report(t, counts)


def cmd_bundle(work, oracle, native, path, fixture):
    build_images(work, BUNDLE, oracle, fixture=fixture, reuse=True)
    order = [r for r, _ in profile_rows(BUNDLE)]
    t, answers = Tally(), {}
    linux = Program([native], ":")
    p = Programs(Recorder("oracle", Program([oracle]), answers), Recorder("native", linux, answers), linux, False)
    built = Built(work, order)
    code = report(t, check_images(t, built, p, work, blocked_ok=False))
    if code == 0:
        write_bundle(path, work, built, answers, order)
    return code


def cmd_check_bundle(path, exe, results):
    t = Tally()
    try:
        code = check_bundle(t, path, exe, results)
    except Exception as e:
        annotate(["check-bundle ended early: %s: %s" % (type(e).__name__, e), *t.failures])
        raise
    annotate(t.failures)
    return code


def check_bundle(t, path, exe, results):
    with tempfile.TemporaryDirectory() as work:
        bundle = Bundle(path, work)
        p = Programs(Recorded("oracle", bundle.answers), Recorded("native", bundle.answers), windows(exe), False)
        counts = check_images(t, bundle, p, work, blocked_ok=False)
    where = "on " + platform.platform() if ON_WINDOWS else "under Wine"
    write_results(results, counts, "check-bundle: bcw.exe %s vs the generator and the recorded answers of bcw on "
                                   "Linux and the oracle" % where)
    return report(t, counts)


def ok(b):
    return "ok" if b else "FAIL"


def variants(img, row):
    """`bti mutate`'s hostile variants of @img, row @row's: (name, ("truncate", size) or ("flip", bits))."""
    for line in bti_out("mutate", img, "--list", "--seed", HOSTILE_SEED % row).decode().splitlines():
        name, how, arg = line.split("\t")
        yield name, (how, int(arg) if how == "truncate" else [int(b) for b in arg.split(",")])


def mutate(src, dst, how):
    """@dst, a copy of @src changed as a variant of variants() says."""
    shutil.copyfile(src, dst)
    if how[0] == "truncate":
        os.truncate(dst, how[1])
        return
    with open(dst, "r+b") as f:
        for bit in how[1]:
            f.seek(bit // 8)
            b = f.read(1)
            f.seek(bit // 8)
            f.write(bytes([b[0] ^ (1 << (bit % 8))]))


HOSTILE = (LIST, EXPORT, RESCUE, SUBVOLUMES)
KINDS = ("clean", "wrong", "crash", "hang")  # how a hostile variant ends, the worst last
TORN = "clean (torn write)"  # a clean one that ends as torn_base() says; counted as clean, and by itself


def hostile_ask(exe, cmd, imgs, scratch, timeout, key):
    """bcw.exe's answer to @cmd, None; or None, and what kind of failure was seen."""
    try:
        a = windows(exe)(cmd, imgs, key, timeout, out=os.path.join(scratch, "out"))
    except subprocess.TimeoutExpired as e:
        subprocess.run(["wineserver", "-k"], capture_output=True)
        return None, ("hang", "%s: no exit within %ds; last output: %s" % (asked(cmd), timeout, tail(e.stderr)))
    if a.returncode not in CLEAN_CODES:
        return None, ("crash", "%s: exit %d: %s" % (asked(cmd), a.returncode, a.stderr.decode(errors="replace")[-300:]))
    return a, None


def hostile_base(exe, imgs, scratch, timeout, key, exports=True):
    """What bcw.exe answers to each command on the undamaged image: a list of answers, None; or None, and what
    kind of failure was seen. Any exit code but 0 is one: nothing can be compared with an error. But for the
    export of a row with names Windows cannot hold (not @exports)."""
    answers = []
    for cmd in HOSTILE:
        a, failure = hostile_ask(exe, cmd, imgs, scratch, timeout, key)
        if failure:
            return None, failure
        want = 0 if exports or cmd not in (EXPORT, RESCUE) else Exit.NAME
        if a.returncode != want:
            return None, ("wrong", "%s: exit %d, want %d: %s"
                          % (asked(cmd), a.returncode, want, a.stderr.decode(errors="replace")[-300:]))
        answers.append(a)
    return answers, None


def torn_base(exe, img, scratch, timeout, key):
    """What bcw.exe answers to each command on a copy of the unclean image @img whose newest flushed journal entry is
    broken as a torn write is: a list of answers, None. None, None if that is no state that bcw reads with exit 0
    and its note (docs/gaps.md, G7: "Torn, but exit 6"); or None, and what kind of failure was seen."""
    with open(img, "rb") as f:
        data = bytearray(f.read())
    try:
        _, newest = damage.last_two_flushed(damage.entries(data))
    except ValueError as e:
        print("hostile: no torn write to compare with: %s" % e)
        return None, None
    damage.break_checksum(data, newest)
    copy = os.path.join(scratch, "torn.img")
    with open(copy, "wb") as f:
        f.write(data)
    answers = []
    for cmd in HOSTILE:
        a, failure = hostile_ask(exe, cmd, [copy], scratch, timeout, key)
        if failure:
            return None, failure
        if a.returncode or not re.search(TORN_LINE, a.stderr):
            print("hostile: no torn write to compare with: %s: exit %d, %s"
                  % (asked(cmd), a.returncode, tail(a.stderr, 1)))
            return None, None
        answers.append(a)
    return answers, None


def difference(got, base):
    """How the answer @got, of exit 0, differs from the undamaged image's @base; None if it doesn't."""
    if base.returncode:
        return "exit 0, but %d on the undamaged image" % base.returncode
    (text, files), (base_text, base_files) = answered(got), answered(base)
    if (text, files) == (base_text, base_files):
        return None
    lines, base_lines = set(text.splitlines()), set(base_text.splitlines())
    kinds = [("lines missing", sorted(base_lines - lines)),
             ("lines added", sorted(lines - base_lines)),
             ("files missing", sorted(set(base_files) - set(files))),
             ("files added", sorted(set(files) - set(base_files))),
             ("files with other data", sorted(f for f in set(files) & set(base_files) if files[f] != base_files[f]))]
    said = ["%d %s, first %r" % (len(items), kind, items[0]) for kind, items in kinds if items]
    return "; ".join(said) or "the same lines in another order or number"


def hostile_one(exe, imgs, scratch, timeout, key, base, torn=None):
    """'clean', or 'wrong'/'crash'/'hang' and what was seen; @base: hostile_base()'s answers. A wrong answer
    doesn't end the variant: a crash or a hang after it is worse. TORN if an exit 0 has another answer, but bcw's note
    and the answer of @torn, torn_base()'s, to the same command."""
    wrong, clean = [], "clean"
    for cmd, undamaged, before in zip(HOSTILE, base, torn or [None] * len(HOSTILE)):
        a, failure = hostile_ask(exe, cmd, imgs, scratch, timeout, key)
        if failure:
            return failure
        if a.returncode == Exit.OPEN:
            break  # refused at open: export opens the same way, so it would be refused the same
        what = difference(a, undamaged) if a.returncode == 0 else None
        if what and before and re.search(TORN_LINE, a.stderr) and difference(a, before) is None:
            what, clean = None, TORN
        if cmd in (EXPORT, RESCUE) and a.returncode == Exit.READ and undamaged.returncode == 0:
            files = untrue(a, undamaged)
            what = "exit 6: %d files wrong or missing without a word, first %r" % (len(files), files[0]) if files else None
        if what:
            wrong.append("%s: %s" % (asked(cmd), what))
    return ("wrong", "wrong answer: " + " | ".join(wrong)) if wrong else (clean, None)


def tail(err, lines=8):
    """The last lines a hung run wrote: bcw logs each recovery step, so they show where it sits."""
    return " | ".join((err or b"").decode(errors="replace").splitlines()[-lines:])


def shard_key(row, imgs, exe):
    """A shard's result stands only for the same images and the same bcw.exe; and for this way of judging
    (answers: exit 0 is compared with the undamaged image's answer; rescue: that command is asked too; strict: the
    files of exit 6 are compared as well; all: --rescue with --all; listed: a file missing after the first 100 too;
    torn, of an unclean row alone: exit 0 may have torn_base()'s answer)."""
    return "%s %s %s answers rescue strict all listed%s" % (
        row, sha(b"".join(file_sha(i).encode() for i in imgs))[:16], file_sha(exe)[:16], " torn" if SPECS[row]["unclean"] else "")


def load_shards(state):
    done = {}
    try:
        with open(state) as f:
            for line in f:
                try:
                    s = json.loads(line)
                except ValueError:
                    continue  # a line cut off by a stop: that shard runs again
                done[s["key"]] = s
    except FileNotFoundError:
        pass
    return done


def hostile_shard(row, imgs, exe, scratch, timeout):
    """One row's variants, from a seed of its own so a shard is the same whatever ran before it."""
    s = {"row": row, "variants": 0, **dict.fromkeys(KINDS, 0), "torn": 0, "bad": []}
    base, failure = hostile_base(exe, imgs, scratch, timeout, secret(row), SPECS[row]["export"])
    if failure:  # nothing to compare with: no variant runs, so the row is short of clean ones
        s[failure[0]] += 1
        s["bad"].append("%s/undamaged %s" % (row, failure[1]))
        return s
    torn = None
    if SPECS[row]["unclean"]:
        torn, failure = torn_base(exe, imgs[0], scratch, timeout, secret(row))
        if failure:  # a finding of its own; the variants are judged without it
            s[failure[0]] += 1
            s["bad"].append("%s/torn %s" % (row, failure[1]))
    for name, how in variants(imgs[0], row):  # the first member damaged; the others as built
        v = os.path.join(scratch, "v.img")
        mutate(imgs[0], v, how)
        s["variants"] += 1
        worst, what = hostile_one(exe, [v] + imgs[1:], scratch, timeout, secret(row), base, torn)
        if what:
            s["bad"].append("%s/%s %s" % (row, name, what))
        s["torn"] += worst == TORN
        s["clean" if worst == TORN else worst] += 1
        print("%-14s %-22s %s" % (row, name, worst), flush=True)
    return s


def hostile_images(work, subset):
    """row -> its image files, of every image row of bti's profile (windi-subset with @subset) that check built
    in @work; None (and why, printed) when one is missing that was not BLOCKED."""
    try:
        built = Built(work, [])
    except FileNotFoundError:
        print("hostile: no %s: run check first" % os.path.join(work, INDEX))
        return None
    out = {}
    for row, kind in profile_rows(SUBSET if subset else FULL):
        if kind != "image" or row in built.blocked():
            continue
        try:
            imgs = built.row(row)[0]
        except STOPS as e:
            print("hostile: %s: %s: run check%s first" % (row, e, " --subset" if subset else ""))
            return None
        missing = [i for i in imgs if not os.path.exists(i)]
        if missing:
            print("hostile: %s missing: run check first" % missing[0])
            return None
        out[row] = imgs
    return out


def cmd_hostile(work, exe, results, state=None, rerun=(), timeout=120, subset=False):
    """Sharded by row and resumable: each finished row is appended to STATE (default
    WORK/hostile-state.jsonl), a rerun skips the rows already there, so a stop loses one row.
    The rows in RERUN run again; their new line comes later in STATE, so it is the one read."""
    state = state or os.path.join(work, "hostile-state.jsonl")
    done = {k: s for k, s in load_shards(state).items() if s["row"] not in rerun}
    built = hostile_images(work, subset)  # every image is looked for before any row runs
    if built is None:
        return 1
    shards = []
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        for row, imgs in built.items():
            key = shard_key(row, imgs, exe)
            if key in done:
                print("%-14s done earlier (%s)" % (row, state))
            else:
                done[key] = dict(hostile_shard(row, imgs, exe, scratch, timeout), key=key)
                with open(state, "a") as f:
                    f.write(json.dumps(done[key]) + "\n")
            shards.append(done[key])
    counts = {"hostile_" + k: 0 for k in ("variants",) + KINDS}
    for s in shards:
        for k in ("variants",) + KINDS:
            counts["hostile_" + k] += s[k]
    counts["hostile_rows"] = len(shards)
    write_results(results, counts, "hostile: truncated and bit-flipped corpus images, bcw.exe under Wine")
    print("hostile: %d rows, %d variants, %s" % (
        len(shards), counts["hostile_variants"], ", ".join("%d %s" % (counts["hostile_" + k], k) for k in KINDS)))
    torn = sum(s.get("torn", 0) for s in shards)  # not in a shard of an older run
    if torn:
        print("hostile: %d of the clean ones: the state before a torn write, and bcw says so" % torn)
    bad = [b for s in shards for b in s["bad"]]
    for b in bad:
        print("BAD:", b)
    return 0 if not bad else 1


def main(argv):
    if argv[:2] == ["check", "--subset"] and len(argv) in (7, 8, 9):
        return cmd_check(*argv[2:], profile=SUBSET)
    if len(argv) in (6, 7, 8) and argv[0] == "check":
        return cmd_check(*argv[1:])
    if argv[:1] == ["bundle"] and len(argv) == 6:
        return cmd_bundle(*argv[1:])
    if argv[:1] == ["check-bundle"] and len(argv) == 4:
        return cmd_check_bundle(*argv[1:])
    if argv[:1] == ["hostile"]:
        rest, rerun, kw, args = [], [], {}, iter(argv)
        for a in args:
            if a == "--subset":
                kw["subset"] = True
            else:
                (rerun if a == "--rerun" else rest).append(next(args, "") if a == "--rerun" else a)
        if len(rest) in (4, 5) and all(r in dict(profile_rows(FULL)) for r in rerun):
            return cmd_hostile(*rest[1:], rerun=rerun, **kw)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
