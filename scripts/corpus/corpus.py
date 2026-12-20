#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""winbcachefs image corpus: generate, build, check (docs/contracts/test-images.md).

  corpus.py gen    ROW DIR             seeded tree in DIR/tree, its manifest in DIR/manifest.tsv
  corpus.py check  [--subset] WORK ORACLE NATIVE EXE RESULTS [WRITER [FIXTURE]]
        build every row in WORK, read each image with EXE (bcw.exe, under Wine) and compare
        with (a) the generator's manifest, (b) NATIVE (bcw on Linux, upstream's linux_user port)
        and ORACLE's show-super; then the refusal rows (future version, unknown feature): each
        must be refused with a clean exit code and a message; with the snapshots row, the damaged
        rows (DAMAGED: copies of it broken by FIXTURE --damage), each command with its exit code
        and message. Every image must be unchanged by the reads. Write the counts to RESULTS (TOML). Exit 1 on any difference.
        WRITER (scripts/corpus/build-writer.sh) builds the rows the pure oracle cannot write;
        without it they are BLOCKED, never passes. FIXTURE (crates/bcw-fixture) adds the subvolumes
        and snapshots of the fixture rows; without it they are BLOCKED. An empty WRITER is none.
        --subset builds and checks only the SUBSET rows (CI: deterministic, quick, no writer), and
        every refusal row.
  corpus.py bundle WORK ORACLE NATIVE DIR FIXTURE
        check the BUNDLE_ROWS with NATIVE in EXE's place, building what WORK lacks (the damaged rows
        always, by FIXTURE), and write to DIR (new) the images, the manifests and every answer of
        ORACLE and NATIVE
  corpus.py check-bundle DIR EXE RESULTS
        check on those images, with the recorded answers: EXE is the only program that runs, so
        this works on Windows. Passphrases are not typed at a terminal.
  corpus.py hostile [--subset] WORK EXE RESULTS [STATE] [--rerun ROW]...
        truncated and bit-flipped copies of every built image, read by list -R, export and
        subvolumes: each must end in a clean exit code (0 or bcw's error codes), never a crash or
        a hang.
        One shard per row (32 seeded variants); finished shards are appended to STATE (default
        WORK/hostile-state.jsonl) and skipped by a rerun, so a stop loses one row; --rerun ROW
        runs that row again. RESULTS merges every shard of the current images and EXE. A hang
        records the last lines bcw wrote. --subset runs only the SUBSET rows (what
        check --subset builds; the nightly canary).

Stdlib only. Images live under WORK (never in the repository); every run rebuilds them from the
seed, so they are reproducible without a corpus repository (the unclean row excepted: where the
kill lands varies, so that row is judged against the Linux build, not the generator).
"""

import dataclasses
import enum
import gzip
import hashlib
import json
import os
import platform
import random
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import typing
import zlib

sys.dont_write_bytecode = True  # nothing written next to the scripts
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import superblock  # noqa: E402
import trees  # noqa: E402
from trees import esc, unesc  # noqa: E402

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
HERE = os.path.dirname(os.path.abspath(__file__))
MANIFESTS = os.path.join(HERE, "manifests")
# A manifest of more entries is committed as its sha256 only (scripts/corpus/manifests/ROW.sha256).
MANIFEST_INLINE_MAX = 500
MIN_SUPER_LINES = 20  # an oracle show-super shorter than this printed an error, not a superblock
# upstream src/bcachefs.rs warns about the host kernel (no CONFIG_RUST), not about the image
ORACLE_HOST_WARNING = ("WARNING:", "         please")
PASSPHRASE = b"test-only passphrase\n"  # no secret: it protects generated trees
IMAGE_SIZE = 64 << 20
KILL_AFTER = 0.4  # seconds into an unclean image's format, about a third of its run here
KILL_RETRIES = 5  # rebuilds, each with twice the delay, while the kill lands before the first file


def R(kind, fmt=(), export=True, **kw):
    """A row: generator @kind, extra format arguments, whether export must succeed, and flags:
    writer (needs the corpus writer), devices (image files), empty (formatted without a tree),
    unclean (the writer killed mid-format), aliases (casefolded lookups), dirents_min (nodes),
    tree (the row whose seed and manifest it takes, when not its own), fmt_dev (format arguments
    before each device), extents (patterns the oracle's `list -b extents` must show, else the row
    tests nothing), locked (filled with its key in the clear, then locked with PASSPHRASE), fixture
    (the trees.OPS crates/bcw-fixture applies after format; the oracle's `fsck -n` must pass, and
    `bcw subvolumes` print manifests/ROW.subvolumes),
    btree_keys ((btree, pattern) pairs the oracle's `list -b BTREE` must show, as extents)."""
    spec = dict(kind=kind, fmt=list(fmt), export=export, writer=False, devices=1, empty=False,
                unclean=False, aliases=False, dirents_min=0, tree=None, fmt_dev=[],
                extents=[], locked=False, fixture=None, btree_keys=[])
    spec.update(kw)
    return spec


# format's own passphrase options leave the tree out (docs/gaps.md G11): lock() adds the passphrase.
ENCRYPTED = ["--encrypted", "--no_passphrase"]
CHACHA20 = rb"csum chacha20_poly1305"

# Subvolume::to_text and Snapshot::to_text (fs/snapshots/) as the oracle's `list -b` prints them: a
# ro and a writable snapshot of the root, a snapshot of another subvolume, a second snapshot tree
# (a fresh subvolume); for the deep row, a leaf 70 or more levels down.
SNAPSHOT_KEYS = [("subvolumes", rb"creation_parent 1 fs_parent 1 ro snapshot live"),
                 ("subvolumes", rb"creation_parent 1 fs_parent 1 snapshot live"),
                 ("subvolumes", rb"creation_parent ([2-9]|\d\d+) fs_parent \d+ ro snapshot live"),
                 ("snapshots", rb" tree 2 depth 0 ")]
DEEP_KEYS = [("snapshots", rb" subvol 1 tree 1 depth (7\d|[89]\d|\d{3,}) skiplist ")]

# Old milestones of docs/contracts/on-disk-format.md: upstream's format refuses --version with
# --source ("populating ... upgrades it to the current version"), so those images are empty and
# their root is made in memory when opened (nochanges: never written).
OLD_VERSIONS = ["1.0", "1.1", "1.9", "1.24", "1.33", "1.37"]

ROWS = {
    "v1.40-plain": R("plain"),
    # The pure oracle panics writing lz4 or gzip at 11c35f7 (docs/gaps.md G6): the corpus writer
    # (the pin plus writer-fix.patch) writes them, the pure oracle reads them.
    "compress-lz4": R("compressible", ["--compression=lz4"], writer=True, extents=[rb"compress lz4\b"]),
    "compress-gzip": R("compressible", ["--compression=gzip"], writer=True, extents=[rb"compress gzip\b"]),
    "compress-zstd": R("compressible", ["--compression=zstd"], extents=[rb"compress zstd\b"]),
    "names": R("names", export=False),
    **{"v%s-empty" % v: R("empty", ["--version=" + v], empty=True) for v in OLD_VERSIONS},
    "unclean": R("many", unclean=True),
    "casefold": R("casefold", ["--casefold"], aliases=True),
    "big-dir": R("bigdir", dirents_min=2),
    "multi-2dev": R("plain", devices=2),
    "encrypted": R("plain", ENCRYPTED, tree="v1.40-plain", locked=True, extents=[CHACHA20]),
    "encrypted-zstd": R("compressible", ENCRYPTED + ["--compression=zstd"], tree="compress-zstd", locked=True,
                        extents=[CHACHA20, rb"compress zstd\b"]),
    "encrypted-big-dir": R("bigdir", ENCRYPTED, tree="big-dir", dirents_min=2, locked=True, extents=[CHACHA20]),
    # subvolumes and snapshots, added by crates/bcw-fixture (docs/gaps.md G6)
    "snapshots": R("snapshots", fixture="snapshots", btree_keys=SNAPSHOT_KEYS),
    "snapshots-deep": R("snapshots-deep", fixture="snapshots-deep", btree_keys=SNAPSHOT_KEYS[:1] + DEEP_KEYS),
}

# The rows on real partitions (scripts/corpus/realdev.py), never built as images by check.
DEVICE_ROWS = {
    "dev-plain": R("bulk", tree="dev-bulk"),
    "dev-zstd": R("compressible", ["--compression=zstd"], tree="compress-zstd", extents=[rb"compress zstd\b"]),
    "dev-lz4": R("compressible", ["--compression=lz4"], writer=True, tree="compress-lz4",
                 extents=[rb"compress lz4\b"]),
    **{"dev-" + c: R("bulk", ["--data_checksum=" + c, "--metadata_checksum=" + c], tree="dev-bulk",
                    extents=[rb"csum %s\b" % c.encode()])
       for c in ("crc32c", "crc64", "xxhash")},
    # format writes most file data once on big members (docs/gaps.md G12): the small one has both copies
    "dev-replicas": R("bulk", ["--replicas=2"], devices=2, tree="dev-bulk"),
    "dev-replicas-small": R("bulk", ["--replicas=2"], devices=2, tree="dev-bulk", fmt_dev=["--fs_size=128M"],
                            extents=[rb"durability: 2\b"]),
    "dev-ec": R("bulk", ["--replicas=2", "--erasure_code"], devices=3, tree="dev-bulk",
                extents=[rb"stripe_ptr: "]),
    "dev-encrypted-nopass": R("bulk", ENCRYPTED, tree="dev-bulk", extents=[CHACHA20]),
    "dev-encrypted": R("bulk", ENCRYPTED, tree="dev-bulk", extents=[CHACHA20], locked=True),
}
SPECS = {**ROWS, **DEVICE_ROWS}

# CI's rows (docs/development.md): each deterministic, needing no writer, and one per code path;
# the refusal rows are made from v1.40-plain and encrypted.
# snapshots needs FIXTURE (decisions.md 2026-12-19, D7).
SUBSET = ("v1.40-plain", "compress-zstd", "names", "v1.37-empty", "casefold", "multi-2dev", "encrypted", "snapshots")
BUNDLE_ROWS = ("v1.40-plain", "compress-zstd", "names", "v1.37-empty", "casefold", "multi-2dev", "encrypted",
               "unclean", "snapshots")

# Refusal rows (SAFE-5): a copy of a built row's image with its superblock changed. Every command
# must exit with @code and say @msg, Wine and Linux alike; nothing may hang or crash. A newer minor
# version alone is readable by design (upstream: minor versions are compatible unless the
# filesystem's incompatible version is newer than ours), so that row must open, read-only.
REFUSALS = {
    "future-minor-ok": ("v1.40-plain", lambda p: superblock.set_version(p, 1, 99), 0,
                        rb"Version downgrade required", "future_compatible_read"),
    "future-incompat": ("v1.40-plain", lambda p: superblock.set_version_incompat(p, 1, 99), Exit.OPEN,
                        rb"incompatible version", "refused_future"),
    "future-major": ("v1.40-plain", lambda p: superblock.set_version(p, 2, 0), Exit.OPEN,
                     rb"Unsupported superblock version", "refused_future"),
    "unknown-incompat": ("v1.40-plain", lambda p: superblock.set_feature(p, 62), Exit.OPEN,
                         rb"incompatible feature bit 62", "refused_future"),
    "unknown-incompat-hi": ("v1.40-plain", lambda p: superblock.set_feature(p, 64), Exit.OPEN,
                            rb"incompatible feature bit 64", "refused_future"),
    # The clean bit cleared on a cleanly written image: its journal holds nothing, so the btree
    # roots are gone (docs/contracts/test-images.md).
    "clean-bit-cleared": ("v1.40-plain", superblock.clear_clean, Exit.READ, rb"inode 1:4096",
                          "refused_damaged"),
    # scrypt's N 2^40: its memory cannot be had, and an allocation that fails aborts
    "scrypt-huge": ("encrypted", lambda p: superblock.set_scrypt_n(p, 40), Exit.OPEN,
                    rb"scrypt parameters", "refused_damaged"),
}


def images_of(row, d):
    if ROWS[row]["devices"] == 1:
        return [os.path.join(d, row + ".img")]
    return [os.path.join(d, "%s-%d.img" % (row, i)) for i in range(ROWS[row]["devices"])]


def generate(row, d):
    """@row's tree under @d and its manifest."""
    return trees.gen(SPECS[row]["tree"] or row, SPECS[row]["kind"], d, SPECS[row]["fixture"])


def format_cmd(row, oracle, tree, targets):
    spec = SPECS[row]
    devs = [a for t in targets for a in spec["fmt_dev"] + [t]]
    return [oracle, "format"] + ([] if spec["empty"] else ["--source=" + tree]) + spec["fmt"] + devs


def checked(cmd, secret=b""):
    """@cmd's stdout; a failure is an error that holds all it said."""
    r = run(cmd, timeout=None, secret=secret)
    if r.returncode:
        raise RuntimeError("%s exited %d\n--- stdout\n%s--- stderr\n%s" % (
            subprocess.list2cmdline(cmd), r.returncode, r.stdout.decode(errors="replace"),
            r.stderr.decode(errors="replace")))
    return r.stdout


def lock(oracle, targets):
    """PASSPHRASE set on a filesystem formatted with its key in the clear."""
    checked([oracle, "set-passphrase"] + targets, secret=PASSPHRASE)


def secret(row):
    return PASSPHRASE if SPECS[row]["locked"] else b""


def blank(imgs, size):
    for img in imgs:
        if os.path.exists(img):
            os.remove(img)
        with open(img, "wb") as f:
            f.truncate(size)


def holds_files(oracle, imgs):
    """Whether @oracle sees a dirent besides lost+found."""
    r = run([oracle, "list", "-b", "dirents"] + imgs)
    return any(b" type dirent " in line and b": lost+found -> " not in line for line in r.stdout.splitlines())


def format_killed(cmd, oracle, imgs, size=IMAGE_SIZE):
    """@imgs as @cmd leaves them when it is killed with some, but not all, of its files written."""
    for attempt in range(KILL_RETRIES + 1):
        blank(imgs, size)
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(KILL_AFTER * 2 ** attempt)
        p.kill()
        p.wait()
        if superblock.fields(imgs[0])["clean"] != 0:
            raise RuntimeError("the format finished before it was killed: the image is clean")
        if holds_files(oracle, imgs):
            return
    raise RuntimeError("the format was killed before it wrote a file, %d times" % (KILL_RETRIES + 1))


def make_image(cmd, oracle, imgs, killed=False, size=IMAGE_SIZE):
    """New image files @imgs of @size bytes, formatted by @cmd; @killed: unclean, see format_killed()."""
    if killed:
        format_killed(cmd, oracle, imgs, size)
    else:
        blank(imgs, size)
        checked(cmd)


def build(row, d, oracle, fixture=None):
    """@row's images in @d, made by @oracle (the corpus writer, for writer rows), then changed by
    @fixture (crates/bcw-fixture) with the row's ops."""
    spec = ROWS[row]
    tree, m = generate(row, d)
    imgs = images_of(row, d)
    make_image(format_cmd(row, oracle, tree, imgs), oracle, imgs, killed=spec["unclean"])
    if spec["locked"]:
        lock(oracle, imgs)
    if spec["fixture"]:
        checked([fixture, imgs[0], os.path.join(d, "ops.txt")])
    return imgs, m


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
IMGS, OUT = "{imgs}", "{out}"


@dataclasses.dataclass
class Answer:
    """What a program did: @sha is its stdout's, @files what it wrote to OUT, path -> sha256."""
    returncode: int
    stdout: bytes
    stderr: bytes
    sha: str
    files: dict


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
        return Answer(r.returncode, r.stdout, r.stderr, sha(r.stdout), file_shas(out) if out else {})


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
        e, g = m[p], listing[p]
        same = e["kind"] == g["kind"] and e["perm"] == g["perm"] and e["target"] == g["target"]
        if e["kind"] in "fl":
            same &= e["size"] == g["size"] and e["mtime"] == g["mtime"]
        ok &= t.check(same, "%s: %r: generator %s, bcw %s" % (row, p, e, g))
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
    if spec["dirents_min"]:
        r = p.oracle(["list", "-b", "dirents", "-m", "nodes", IMGS], imgs, secret(row))
        n = r.stdout.count(b"type btree_ptr")
        res["extra"] &= t.check(n >= spec["dirents_min"], "%s: dirents in %d btree nodes, want %d or more"
                                % (row, n, spec["dirents_min"]))
    return res


def check_extents(t, row, imgs, p):
    """The image really holds the extents and keys the row is named for."""
    good, spec, listed = True, SPECS[row], {}
    for btree, want in [("extents", e) for e in spec["extents"]] + spec["btree_keys"]:
        if btree not in listed:
            listed[btree] = p.oracle(["list", "-b", btree, IMGS], imgs, secret(row)).stdout
        good &= t.check(re.search(want, listed[btree]) is not None, "%s: no key in %s shows %r" % (row, btree, want))
    return good


def check_fsck(t, row, imgs, p):
    """The oracle's read-only fsck finds nothing wrong with what the fixture wrote."""
    r = p.oracle(["fsck", "-n", IMGS], imgs, secret(row))
    return t.check(r.returncode == 0, "%s: the oracle's fsck -n exited %d: %s"
                   % (row, r.returncode, r.stdout[-300:] + r.stderr[-300:]))


def subvolumes_golden(row):
    """`bcw subvolumes` of the fixture row @row, as blessed: scripts/corpus/manifests/ROW.subvolumes."""
    with open(os.path.join(MANIFESTS, row + ".subvolumes"), "rb") as f:
        return f.read()


def check_subvolumes(t, row, imgs, p):
    """bcw.exe and bcw on Linux print the row's subvolumes golden."""
    want = subvolumes_golden(row)
    w, n = (program(["subvolumes", IMGS], imgs, secret(row)) for program in (p.windows, p.native))
    return t.check(w.returncode == 0 == n.returncode and w.stdout == want == n.stdout,
                   "%s: bcw subvolumes: exit %d (native %d), not manifests/%s.subvolumes: %s"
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


def manifest_matches(row, d):
    """Whether the manifest just generated is the committed one (or has its committed sha256):
    the seed still makes the tree."""
    with open(os.path.join(d, "manifest.tsv"), "rb") as f:
        got = f.read()
    row = SPECS[row]["tree"] or row
    for name, want in ((row + ".tsv", got), (row + ".sha256", (sha(got) + "\n").encode())):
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
    _, _, code, msg, _ = REFUSALS[name]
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


# Damaged subvolume rows (docs/hardening.md): a copy of the snapshots image, broken by `bcw-fixture
# --damage` with the ops line @ops. Each (command, code, want) must hold for bcw.exe under Wine and bcw
# on Linux alike, with the same stdout; nothing may hang or crash, the image must not change, and a
# failed export writes nothing. @want: a failure's message (a regex on stderr); a list's line (a regex
# on stdout); for cat, the manifest path of the file it must print. One dangling subvolume dirent
# makes its whole directory unreadable: the error comes from fs/'s readdir (docs/gaps.md G7).
DAMAGED = {
    "dangling-subvol": ("dangling-subvol /keep/ghost 999", [
        (["list", IMGS, "/keep"], Exit.READ, rb"(?m)^bcw: /keep: reading a directory: "),
        (["list", "-R", IMGS], Exit.READ, rb"(?m)^bcw: /keep: reading a directory: "),
        (["export", IMGS, OUT], Exit.READ, rb"(?m)^bcw: /keep: reading a directory: "),
        (["cat", IMGS, "/keep/k"], 0, b"keep/k"),
        (["cat", IMGS, "/keep/ghost"], Exit.NOT_FOUND, rb"(?m)^bcw: /keep/ghost: no such file or directory"),
    ]),
    "subvol-loop": ("subvol-loop /vol/x/back", [
        (["list", "-R", IMGS], Exit.READ, rb"(?m)^bcw: vol/x/back: a directory reached twice: the image is damaged"),
        (["export", IMGS, OUT], Exit.READ, rb"(?m)^bcw: vol/x/back: a directory reached twice"),
        (["list", IMGS, "/vol/x"], 0, rb"(?m)^d 0755 \d+ [\d.]+ back$"),
        (["cat", IMGS, "/vol/x/back/keep/k"], 0, b"keep/k"),
    ]),
    "drop-subvol": ("drop-subvol /snaps/s2", [
        (["list", IMGS, "/snaps"], Exit.READ, rb"(?m)^bcw: /snaps: reading a directory: "),
        (["list", "-R", IMGS], Exit.READ, rb"(?m)^bcw: /snaps: reading a directory: "),
        (["cat", IMGS, "/snaps/s1/keep/k"], 0, b"snaps/s1/keep/k"),
        (["cat", IMGS, "/snaps/s2/keep/k"], Exit.NOT_FOUND, rb"(?m)^bcw: /snaps/s2: no such file or directory"),
    ]),
}


def damaged_wanted(args, code, want, w, n, m):
    """Whether bcw.exe's answer @w and bcw's @n are what DAMAGED wants of @args."""
    # the sha, not stdout: a recorded cat keeps its stdout's sha alone (Recorder)
    if w.returncode != code or n.returncode != code or w.sha != n.sha:
        return False
    if code:
        return all(re.search(want, a.stderr) is not None for a in (w, n))
    if args[0] == "cat":
        return want in m and w.sha == m[want]["sha256"]
    return re.search(want, w.stdout) is not None


def check_damaged(t, name, img, p, m):
    """The DAMAGED row @name on its image @img; @m is the snapshots row's manifest."""
    before = file_sha(img)
    good = True
    for args, code, want in DAMAGED[name][1]:
        w, n, out = run_both(args, [img], img, p)
        asked = " ".join(a for a in args if a not in (IMGS, OUT))
        good &= t.check(damaged_wanted(args, code, want, w, n, m) and (code == 0 or not os.path.exists(out)),
                        "%s: %s: exit %d (native %d), want %d and %r: %s"
                        % (name, asked, w.returncode, n.returncode, code, want, w.stderr[-300:]))
    good &= t.check(file_sha(img) == before, "%s: the image changed" % name)
    print("%-14s damaged %s" % (name, ok(good)))
    return good


def check_limits(t, work, p, counts):
    """The output cap (bcw --max-output): over it, cat and export exit 8 and write nothing."""
    imgs = images_of("v1.40-plain", os.path.join(work, "v1.40-plain"))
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


class Built:
    """The images, built in @work by @oracle, the writer rows by @writer, the fixture rows changed by
    @fixture; with @reuse those that are there already are taken as they are."""
    def __init__(self, work, oracle, writer=None, reuse=False, fixture=None):
        self.work, self.oracle, self.writer, self.reuse, self.fixture = work, oracle, writer, reuse, fixture

    def row(self, row):
        d = os.path.join(self.work, row)
        os.makedirs(d, exist_ok=True)
        imgs = images_of(row, d)
        if self.reuse and all(map(os.path.exists, imgs)):
            return imgs, generate(row, d)[1]
        return build(row, d, self.writer if ROWS[row]["writer"] else self.oracle, self.fixture)

    def refusal(self, name):
        base, change = REFUSALS[name][:2]
        img = refusal_image(name, self.work)
        shutil.copyfile(images_of(base, os.path.join(self.work, base))[0], img)
        change(img)
        return img

    def damaged(self, name):
        """A copy of the snapshots image, broken by the fixture with DAMAGED[name]'s ops."""
        d = os.path.join(self.work, "snapshots")
        img, ops = damaged_image(name, self.work), os.path.join(d, name + ".ops")
        shutil.copyfile(images_of("snapshots", d)[0], img)
        with open(ops, "w") as f:
            f.write(DAMAGED[name][0] + "\n")
        checked([self.fixture, "--damage", img, ops])
        return img


def refusal_image(name, work):
    return os.path.join(work, REFUSALS[name][0], name + ".img")


def damaged_image(name, work):
    return os.path.join(work, "snapshots", name + ".img")


class Bundle:
    """The images of the bundle @path, unpacked in @work, and its recorded answers."""
    def __init__(self, path, work):
        self.path, self.work = path, work
        with open(os.path.join(path, "bundle.json")) as f:
            content = json.load(f)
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
        d = os.path.join(self.work, row)
        os.makedirs(d)
        manifest = os.path.join(d, "manifest.tsv")
        shutil.copyfile(os.path.join(self.path, row + ".tsv"), manifest)
        return [self.unpack(i) for i in images_of(row, d)], trees.read_manifest(manifest)

    def refusal(self, name):
        return self.unpack(refusal_image(name, self.work))

    def damaged(self, name):
        return self.unpack(damaged_image(name, self.work))


def write_bundle(path, work, answers):
    """DIR of `corpus.py bundle` (docs/contracts/test-images.md, "The bundle")."""
    os.makedirs(path)
    images = [i for row in BUNDLE_ROWS for i in images_of(row, os.path.join(work, row))]
    images += [refusal_image(name, work) for name in REFUSALS]
    images += [damaged_image(name, work) for name in DAMAGED if "snapshots" in BUNDLE_ROWS]
    for img in images:
        with open(img, "rb") as src, gzip.open(os.path.join(path, os.path.basename(img) + ".gz"), "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
    for row in BUNDLE_ROWS:
        shutil.copyfile(os.path.join(work, row, "manifest.tsv"), os.path.join(path, row + ".tsv"))
    with open(os.path.join(path, "bundle.json"), "w") as f:
        json.dump({"images": {os.path.basename(i): file_sha(i) for i in images}, "answers": answers}, f, indent=1)


# what stops one row or refusal, and fails it, but not the run
STOPS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


def check_images(t, rows, source, p, work):
    """Every check of @rows, the refusals, the damaged rows (with snapshots among @rows) and the output
    limit on @source's images: the counts."""
    counts = {"images": 0, "list_match": 0, "hash_match": 0, "show_super_match": 0, "refused_correctly": 0,
              "compressed_rows_verified": 0, "blocked_rows": 0, "images_unchanged": 0, "old_version_rows": 0,
              "unclean_rows": 0, "casefold_rows": 0, "big_dir_rows": 0, "multi_device_rows": 0, "encrypted_rows": 0,
              "snapshot_rows": 0, "damaged_subvol": 0,
              "refused_future": 0, "future_compatible_read": 0,
              "refused_damaged": 0, "output_limited": 0}
    manifests = {}
    for row in rows:
        try:
            imgs, m = source.row(row)
            manifests[row] = m
            counts["images"] += 1
            check_image(t, row, imgs, m, p, os.path.join(work, row), counts)
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (row, type(e).__name__, e))
    for name, spec in REFUSALS.items():
        try:
            counts[spec[-1]] += check_refusal(t, name, source.refusal(name), p)
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (name, type(e).__name__, e))
    for name in DAMAGED if "snapshots" in manifests else ():
        try:
            counts["damaged_subvol"] += check_damaged(t, name, source.damaged(name), p, manifests["snapshots"])
        except STOPS as e:
            t.check(False, "%s: %s: %s" % (name, type(e).__name__, e))
    check_limits(t, work, p, counts)
    counts["checks"], counts["passes"] = t.checks, t.passes
    return counts


def check_image(t, row, imgs, m, p, d, counts):
    spec = ROWS[row]
    t.check(manifest_matches(row, d), "%s: the manifest differs from scripts/corpus/manifests/%s" % (row, row))
    held = check_extents(t, row, imgs, p)
    counts["compressed_rows_verified"] += held and any(b"compress" in e for e in spec["extents"])
    fsck = not spec["fixture"] or check_fsck(t, row, imgs, p)
    before = [file_sha(i) for i in imgs]
    r = check_row(t, row, imgs, m, p, d)
    if spec["fixture"]:
        r["extra"] &= held and fsck and check_subvolumes(t, row, imgs, p)
    if spec["locked"]:
        r["extra"] &= held & check_locked(t, row, imgs, p, d)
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
                      ("dirents_min", "big_dir_rows"), ("locked", "encrypted_rows"), ("fixture", "snapshot_rows")):
        counts[key] += bool(spec[flag]) and whole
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


def blocked_rows(rows, writer, fixture):
    """row -> why it cannot be built without @writer or @fixture."""
    out = {}
    for row in rows:
        if ROWS[row]["writer"] and not writer:
            out[row] = "no corpus writer given (scripts/corpus/build-writer.sh)"
        elif ROWS[row]["fixture"] and not fixture:
            out[row] = "no fixture writer given (crates/bcw-fixture)"
    return out


def cmd_check(work, oracle, native, exe, results, writer=None, fixture=None, rows=tuple(ROWS)):
    blocked = blocked_rows(rows, writer, fixture)
    for row, why in blocked.items():
        print("%-14s BLOCKED: %s" % (row, why))
    t = Tally()
    counts = check_images(t, [row for row in rows if row not in blocked], Built(work, oracle, writer, fixture=fixture),
                          programs(oracle, native, exe), work)
    counts["blocked_rows"] = len(blocked)
    write_results(results, counts, "check: bcw.exe under Wine vs the generator, bcw native and the oracle")
    return report(t, counts)


def cmd_bundle(work, oracle, native, path, fixture):
    t, answers = Tally(), {}
    linux = Program([native], ":")
    p = Programs(Recorder("oracle", Program([oracle]), answers), Recorder("native", linux, answers), linux, False)
    code = report(t, check_images(t, BUNDLE_ROWS, Built(work, oracle, reuse=True, fixture=fixture), p, work))
    if code == 0:
        write_bundle(path, work, answers)
    return code


def cmd_check_bundle(path, exe, results):
    t = Tally()
    with tempfile.TemporaryDirectory() as work:
        bundle = Bundle(path, work)
        p = Programs(Recorded("oracle", bundle.answers), Recorded("native", bundle.answers), windows(exe), False)
        counts = check_images(t, BUNDLE_ROWS, bundle, p, work)
    where = "on " + platform.platform() if ON_WINDOWS else "under Wine"
    write_results(results, counts, "check-bundle: bcw.exe %s vs the generator and the recorded answers of bcw on "
                                   "Linux and the oracle" % where)
    return report(t, counts)


def ok(b):
    return "ok" if b else "FAIL"


def variants(img, rng):
    size = os.path.getsize(img)
    for n in (0, 511, 4096, 8191, 65536, 1 << 20, size // 2, size - 512):
        yield "truncate-%d" % n, ("truncate", n)
    with open(img, "rb") as f:
        data = f.read()
    used = [o for o in range(0, len(data), 4096) if any(data[o:o + 4096])]
    for i in range(24):
        block = rng.choice(used)
        flips = [(block + rng.randrange(4096)) * 8 + rng.randrange(8) for _ in range(rng.choice((1, 1, 4, 32)))]
        yield "flip-%02d-block%d" % (i, block // 4096), ("flip", flips)


def mutate(src, dst, how):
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


def hostile_one(exe, imgs, scratch, timeout, key):
    """'clean', or 'crash'/'hang' and what was seen."""
    out = os.path.join(scratch, "out")
    for cmd in (["list", "-R", IMGS], ["export", IMGS, OUT], ["subvolumes", IMGS]):
        try:
            r = windows(exe)(cmd, imgs, key, timeout, out=out)
        except subprocess.TimeoutExpired as e:
            subprocess.run(["wineserver", "-k"], capture_output=True)
            return "hang", "%s: no exit within %ds; last output: %s" % (cmd[0], timeout, tail(e.stderr))
        if r.returncode not in CLEAN_CODES:
            return "crash", "%s: exit %d: %s" % (cmd[0], r.returncode, r.stderr.decode(errors="replace")[-300:])
        if r.returncode == Exit.OPEN:
            break  # refused at open: export opens the same way, so it would be refused the same
    return "clean", None


def tail(err, lines=8):
    """The last lines a hung run wrote: bcw logs each recovery step, so they show where it sits."""
    return " | ".join((err or b"").decode(errors="replace").splitlines()[-lines:])


def shard_key(row, imgs, exe):
    """A shard's result stands only for the same images and the same bcw.exe."""
    return "%s %s %s" % (row, sha(b"".join(file_sha(i).encode() for i in imgs))[:16], file_sha(exe)[:16])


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
    rng = random.Random("%d:%s" % (trees.SEED, row))
    s = {"row": row, "variants": 0, "clean": 0, "crash": 0, "hang": 0, "bad": []}
    for name, how in variants(imgs[0], rng):  # the first member damaged; the others as built
        v = os.path.join(scratch, "v.img")
        mutate(imgs[0], v, how)
        s["variants"] += 1
        worst, what = hostile_one(exe, [v] + imgs[1:], scratch, timeout, secret(row))
        if what:
            s["bad"].append("%s/%s %s" % (row, name, what))
        s[worst] += 1
        print("%-14s %-22s %s" % (row, name, worst), flush=True)
    return s


def cmd_hostile(work, exe, results, state=None, rerun=(), timeout=120, rows=tuple(ROWS)):
    """Sharded by row and resumable: each finished row is appended to STATE (default
    WORK/hostile-state.jsonl), a rerun skips the rows already there, so a stop loses one row.
    The rows in RERUN run again; their new line comes later in STATE, so it is the one read."""
    state = state or os.path.join(work, "hostile-state.jsonl")
    done = {k: s for k, s in load_shards(state).items() if s["row"] not in rerun}
    built = {}
    for row in rows:  # every image is looked for before any row runs
        imgs = images_of(row, os.path.join(work, row))
        if all(os.path.exists(i) for i in imgs):
            built[row] = imgs
        elif not (ROWS[row]["writer"] or ROWS[row]["fixture"]):
            print("hostile: %s missing: run check first" % imgs[0])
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
    counts = {"hostile_variants": 0, "hostile_clean": 0, "hostile_crash": 0, "hostile_hang": 0}
    for s in shards:
        for k in ("variants", "clean", "crash", "hang"):
            counts["hostile_" + k] += s[k]
    counts["hostile_rows"] = len(shards)
    write_results(results, counts, "hostile: truncated and bit-flipped corpus images, bcw.exe under Wine")
    print("hostile: %d rows, %d variants, %d clean, %d crash, %d hang" % (
        len(shards), counts["hostile_variants"], counts["hostile_clean"], counts["hostile_crash"],
        counts["hostile_hang"]))
    bad = [b for s in shards for b in s["bad"]]
    for b in bad:
        print("CRASH:", b)
    return 0 if not bad else 1


def main(argv):
    if len(argv) >= 3 and argv[0] == "gen":
        generate(argv[1], argv[2])
        return 0
    if argv[:2] == ["check", "--subset"] and len(argv) in (7, 8, 9):
        return cmd_check(*argv[2:], rows=SUBSET)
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
                kw["rows"] = SUBSET
            else:
                (rerun if a == "--rerun" else rest).append(next(args, "") if a == "--rerun" else a)
        if len(rest) in (4, 5) and all(r in ROWS for r in rerun):
            return cmd_hostile(*rest[1:], rerun=rerun, **kw)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
