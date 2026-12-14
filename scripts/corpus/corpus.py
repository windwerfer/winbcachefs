#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""winbcachefs image corpus: generate, build, check (docs/contracts/test-images.md).

  corpus.py gen    ROW DIR             seeded tree in DIR/tree, its manifest in DIR/manifest.tsv
  corpus.py check  [--subset] WORK ORACLE NATIVE EXE RESULTS [WRITER]
        build every row in WORK, read each image with EXE (bcw.exe, under Wine) and compare
        with (a) the generator's manifest, (b) NATIVE (bcw on Linux, upstream's linux_user port)
        and ORACLE's show-super; then the refusal rows (future version, unknown feature): each
        must be refused with a clean exit code and a message. Every image must be unchanged by
        the reads. Write the counts to RESULTS (TOML). Exit 1 on any difference.
        WRITER (scripts/corpus/build-writer.sh) builds the rows the pure oracle cannot write;
        without it they are BLOCKED, never passes. --subset builds and checks only the SUBSET
        rows (CI: deterministic, quick, no writer), and every refusal row.
  corpus.py hostile WORK EXE RESULTS [STATE] [--rerun ROW]...   truncated and bit-flipped copies of every built image:
        each must end in a clean exit code (0 or bcw's error codes), never a crash or a hang.
        One shard per row (32 seeded variants); finished shards are appended to STATE (default
        WORK/hostile-state.jsonl) and skipped by a rerun, so a stop loses one row; --rerun ROW
        runs that row again. RESULTS merges every shard of the current images and EXE. A hang
        records the last lines bcw wrote.

Stdlib only. Images live under WORK (never in the repository); every run rebuilds them from the
seed, so they are reproducible without a corpus repository (the unclean row excepted: where the
kill lands varies, so that row is judged against the Linux build, not the generator).
"""

import enum
import hashlib
import json
import os
import pty
import re
import random
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time

sys.dont_write_bytecode = True  # nothing written next to the scripts
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import superblock  # noqa: E402
import trees  # noqa: E402
from trees import esc  # noqa: E402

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
    tests nothing), locked (filled with its key in the clear, then locked with PASSPHRASE)."""
    spec = dict(kind=kind, fmt=list(fmt), export=export, writer=False, devices=1, empty=False,
                unclean=False, aliases=False, dirents_min=0, tree=None, fmt_dev=[],
                extents=[], locked=False)
    spec.update(kw)
    return spec


# format's own passphrase options leave the tree out (docs/gaps.md G11): lock() adds the passphrase.
ENCRYPTED = ["--encrypted", "--no_passphrase"]
CHACHA20 = rb"csum chacha20_poly1305"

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
SUBSET = ("v1.40-plain", "compress-zstd", "names", "v1.37-empty", "casefold", "multi-2dev", "encrypted")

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


def arg(imgs, wine):
    """The image argument: member files joined as in PATH, Windows' way under Wine."""
    return (";" if wine else ":").join(imgs)


def generate(row, d):
    """@row's tree under @d and its manifest."""
    return trees.gen(SPECS[row]["tree"] or row, SPECS[row]["kind"], d)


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


def build(row, d, oracle):
    """@row's images in @d, made by @oracle (the corpus writer, for writer rows)."""
    spec = ROWS[row]
    tree, m = generate(row, d)
    imgs = images_of(row, d)
    make_image(format_cmd(row, oracle, tree, imgs), oracle, imgs, killed=spec["unclean"])
    if spec["locked"]:
        lock(oracle, imgs)
    return imgs, m


def unesc(s):
    out, i = bytearray(), 0
    while i < len(s):
        if s[i] == "\\":
            if s[i + 1] == "\\":
                out += b"\\"
                i += 2
            else:
                out.append(int(s[i + 2:i + 4], 16))
                i += 4
        else:
            out += s[i].encode()
            i += 1
    return bytes(out)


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


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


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


def check_super(t, row, imgs, oracle, exe):
    """bcw's show-super is the oracle's, member by member, down to the oracle's device list."""
    ws = run(["wine", exe, "show-super", arg(imgs, True)], secret=secret(row))
    want = []
    for img in imgs:
        o = run([oracle, "show-super", img], secret=secret(row)).stdout.decode().splitlines()
        o = [line for line in o if not line.startswith(ORACLE_HOST_WARNING)]
        k = next((i for i, line in enumerate(o) if re.match(r"Device \d+:", line)), len(o))
        want += o[:k]
    return t.check(ws.returncode == 0 and len(want) >= MIN_SUPER_LINES and ws.stdout.decode().splitlines() == want,
                   "%s: show-super differs from the oracle's" % row)


def cat_both(t, row, imgs, native, exe, p, want):
    a, key = esc(p), secret(row)
    wc = run(["wine", exe, "cat", arg(imgs, True), a], secret=key)
    nc = run([native, "cat", arg(imgs, False), a], secret=key)
    return t.check(wc.returncode == 0 and sha(wc.stdout) == want == sha(nc.stdout),
                   "%s: cat %r: exit %d, %s" % (row, p, wc.returncode, wc.stderr[-300:]))


def exported(out, files):
    got = {}
    for p in files:
        try:
            got[p] = file_sha(os.path.join(os.fsencode(out), p))
        except OSError as e:
            got[p] = str(e)
    return got


def check_data(t, row, imgs, m, listing, native, exe, work):
    """Every file through export, a sample through cat; Windows against the generator and Linux."""
    spec, ok = SPECS[row], True
    out = os.path.join(work, row + ".export")
    shutil.rmtree(out, ignore_errors=True)
    we = run(["wine", exe, "export", arg(imgs, True), out], secret=secret(row))
    files = sorted(p for p, e in m.items() if e["kind"] == "f")
    if spec["unclean"]:
        # what the kill left: Windows against Linux, file by file
        files = sorted(p for p, e in listing.items() if e["kind"] == "f")
        nout = out + ".native"
        shutil.rmtree(nout, ignore_errors=True)
        ne = run([native, "export", arg(imgs, False), nout])
        ok &= t.check(we.returncode == 0 == ne.returncode, "%s: export exit %d (native %d): %s"
                      % (row, we.returncode, ne.returncode, we.stderr[-300:]))
        w, n = exported(out, files), exported(nout, files)
        ok &= t.check(w == n, "%s: %d of %d exported files differ from Linux's"
                      % (row, sum(w[p] != n[p] for p in files), len(files)))
        return ok, None
    if not spec["export"]:
        refused = t.check(we.returncode == Exit.NAME and not os.path.exists(out),
                          "%s: export should refuse with exit %d and write nothing: exit %d"
                          % (row, Exit.NAME, we.returncode))
        for p in files:
            ok &= cat_both(t, row, imgs, native, exe, p, m[p]["sha256"])
        return ok, refused
    ok &= t.check(we.returncode == 0, "%s: export exit %d: %s" % (row, we.returncode, we.stderr[-500:]))
    got = exported(out, files)
    for p in files:
        ok &= t.check(got[p] == m[p]["sha256"], "%s: %r exported %s, generator %s" % (row, p, got[p], m[p]["sha256"]))
    for p in files[:: max(1, len(files) // 4)]:
        ok &= cat_both(t, row, imgs, native, exe, p, m[p]["sha256"])
    if spec["aliases"]:
        # the same files by other cases of their names, through fs/'s casefolded lookup
        for p in files:
            s = p.decode()
            for alias in {s.upper(), s.lower()} - {s}:
                ok &= cat_both(t, row, imgs, native, exe, alias.encode(), m[p]["sha256"])
    return ok, None


def check_row(t, row, imgs, m, oracle, native, exe, work):
    spec = SPECS[row]
    res = {"list": True, "hash": True, "super": True, "refused": None, "extra": True}
    wl = run(["wine", exe, "list", "-R", arg(imgs, True)], secret=secret(row))
    nl = run([native, "list", "-R", arg(imgs, False)], secret=secret(row))
    res["list"] &= t.check(wl.returncode == 0, "%s: wine list exit %d: %s" % (row, wl.returncode, wl.stderr[-500:]))
    same = mask_fresh(wl.stdout) == mask_fresh(nl.stdout) if spec["empty"] else wl.stdout == nl.stdout
    res["list"] &= t.check(same and nl.returncode == 0, "%s: wine and native listings differ" % row)
    listing = parse_listing(wl.stdout.decode()) if wl.returncode == 0 else {}
    res["list"] &= compare_generator(t, row, m, listing)
    res["super"] = check_super(t, row, imgs, oracle, exe)
    res["hash"], res["refused"] = check_data(t, row, imgs, m, listing, native, exe, work)
    if spec["unclean"]:
        r = run([native, "list", arg(imgs, False)])
        res["extra"] &= t.check(b"recovering from unclean shutdown" in r.stderr
                                and re.search(rb"Journal keys: [1-9]", r.stderr) is not None,
                                "%s: not opened as unclean with journal keys to overlay" % row)
    if spec["dirents_min"]:
        r = run([oracle, "list", "-b", "dirents", "-m", "nodes"] + imgs, secret=secret(row))
        n = r.stdout.count(b"type btree_ptr")
        res["extra"] &= t.check(n >= spec["dirents_min"], "%s: dirents in %d btree nodes, want %d or more"
                                % (row, n, spec["dirents_min"]))
    return res


def check_extents(t, row, imgs, oracle):
    """The image really holds the extents the row is named for."""
    good = True
    if SPECS[row]["extents"]:
        r = run([oracle, "list", "-b", "extents"] + imgs, secret=secret(row))
        for want in SPECS[row]["extents"]:
            good &= t.check(re.search(want, r.stdout) is not None, "%s: no extent shows %r" % (row, want))
    return good


def type_passphrases(cmd, lines, timeout=120):
    """@cmd on a terminal of its own (under Wine, Wine's console on it), each of @lines typed at a
    prompt of its own once the terminal's echo is off (Wine turns it off as the read begins, after
    the prompt): its exit code, its stdout (a pipe) and all the terminal showed."""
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


def check_console(t, row, imgs, native, exe):
    """At a terminal: asked again after a wrong passphrase, nothing typed is shown, then opened."""
    wrong, good, outs = b"wrong " + PASSPHRASE, True, []
    for name, cmd in (("wine", ["wine", exe, "list", arg(imgs, True)]), ("native", [native, "list", arg(imgs, False)])):
        code, out, shown = type_passphrases(cmd, [wrong, PASSPHRASE])
        outs.append(out)
        good &= t.check(code == 0 and out and shown.count(b"Enter passphrase:") == 2
                        and shown.count(b"incorrect passphrase") == 1, "%s: %s at a terminal: exit %s" % (row, name, code))
        good &= t.check(PASSPHRASE.strip() not in shown, "%s: %s: the terminal showed the passphrase" % (row, name))
    return good & t.check(outs[0] == outs[1], "%s: the listings read at a terminal differ" % row)


def check_locked(t, row, imgs, oracle, native, exe, work):
    """Without the passphrase, or with a wrong one, every command is refused by exit code and in
    words, as the oracle's show-super refuses; with it in a file, the filesystem opens. No output
    holds the passphrase."""
    out, files = os.path.join(work, row + ".locked"), {}
    for name, line in (("right", PASSPHRASE), ("wrong", b"wrong " + PASSPHRASE)):
        files[name] = os.path.join(work, name + ".passphrase")
        with open(files[name], "wb") as f:
            f.write(line)
    good, seen = True, []

    def both(cmd, options, key):
        w = run(["wine", exe] + [c.format(imgs=arg(imgs, True)) for c in cmd] + options, secret=key)
        n = run([native] + [c.format(imgs=arg(imgs, False)) for c in cmd] + options, secret=key)
        seen.extend((w.stdout, w.stderr, n.stdout, n.stderr))
        return w, n

    for what, options, key, msg in (
            ("no passphrase", [], b"", b"no_encryption_key"),
            ("a wrong passphrase", [], b"wrong " + PASSPHRASE, b"ENOKEY_passphrase_rejected"),
            ("a wrong passphrase file", ["--passphrase-file", files["wrong"]], b"", b"incorrect passphrase")):
        for cmd in (["show-super", "{imgs}"], ["list", "-R", "{imgs}"], ["cat", "{imgs}", "any"],
                    ["export", "{imgs}", out]):
            w, n = both(cmd, options, key)
            good &= t.check(w.returncode == Exit.OPEN == n.returncode and not w.stdout and not os.path.exists(out)
                            and msg in w.stderr,
                            "%s: %s, %s: exit %d (native %d), want %d and %r"
                            % (row, cmd[0], what, w.returncode, n.returncode, Exit.OPEN, msg))
    for what, key, msg in (("no passphrase", b"", b"no_encryption_key"),
                           ("a wrong passphrase", b"wrong " + PASSPHRASE, b"ENOKEY_passphrase_rejected")):
        o = run([oracle, "show-super"] + imgs, secret=key)
        good &= t.check(o.returncode != 0 and msg in o.stderr, "%s: the oracle's show-super, %s: exit %d"
                        % (row, what, o.returncode))
    w, n = both(["list", "-R", "{imgs}"], ["--passphrase-file", files["right"]], b"")
    good &= t.check(w.returncode == 0 == n.returncode and w.stdout and w.stdout == n.stdout,
                    "%s: list with a passphrase file: exit %d (native %d)" % (row, w.returncode, n.returncode))
    return good & t.check(not any(PASSPHRASE.strip() in s for s in seen), "%s: the passphrase was printed" % row)


def write_results(path, values, comment):
    with open(path, "w") as f:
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


def run_both(cmd, base, native, exe):
    """@cmd by bcw.exe under Wine and by bcw on Linux, each with an export directory of its own in
    place of "{out}", absent before: both results, and Wine's directory."""
    outs, results = (base + ".wine.out", base + ".native.out"), []
    for out, program in zip(outs, (["wine", exe], [native])):
        shutil.rmtree(out, ignore_errors=True)
        results.append(run(program + [c.format(out=out) for c in cmd], timeout=120))
    return (*results, outs[0])


def check_refusals(t, work, native, exe, counts):
    """SAFE-5: future versions and unknown incompatible features refused, never read; a newer
    compatible minor version read; a damaged superblock flag an error, not a hang."""
    for name, (base, change, code, msg, key) in REFUSALS.items():
        src = images_of(base, os.path.join(work, base))[0]
        if not os.path.exists(src):
            t.check(False, "%s: %s was not built" % (name, src))
            continue
        img = os.path.join(work, base, name + ".img")
        shutil.copyfile(src, img)
        try:
            change(img)
        except ValueError as e:
            t.check(False, "%s: %s is not a built image: %s" % (name, src, e))
            continue
        before = file_sha(img)
        good = True
        for cmd in (["list", "-R", img], ["cat", img, "files/size-1.bin"], ["export", img, "{out}"]):
            w, n, out = run_both(cmd, img, native, exe)
            good &= t.check(w.returncode == code == n.returncode and re.search(msg, w.stderr) is not None
                            and (code == 0 or not os.path.exists(out)),
                            "%s: %s: exit %d (native %d), want %d and %r: %s"
                            % (name, cmd[0], w.returncode, n.returncode, code, msg, w.stderr[-300:]))
        good &= t.check(file_sha(img) == before, "%s: the image changed" % name)
        counts[key] += good
        print("%-14s %s %s" % (name, "refused" if code else "read", ok(good)))


def check_limits(t, work, native, exe, counts):
    """The output cap (bcw --max-output): over it, cat and export exit 8 and write nothing."""
    imgs = images_of("v1.40-plain", os.path.join(work, "v1.40-plain"))
    if not t.check(os.path.exists(imgs[0]), "output limit: %s was not built" % imgs[0]):
        return
    good = True
    for cmd in (["cat", "--max-output", "1", imgs[0], "files/size-4096.bin"],
                ["export", "--max-output", "1", imgs[0], "{out}"]):
        w, n, out = run_both(cmd, imgs[0] + ".limit", native, exe)
        good &= t.check(w.returncode == Exit.TOO_BIG == n.returncode and not w.stdout and not os.path.exists(out)
                        and b"output limit" in w.stderr,
                        "output limit: %s: exit %d (native %d), want %d and nothing written: %s"
                        % (cmd[0], w.returncode, n.returncode, Exit.TOO_BIG, w.stderr[-300:]))
    counts["output_limited"] += good
    print("%-14s %s" % ("output-limit", ok(good)))


def cmd_check(work, oracle, native, exe, results, writer=None, rows=tuple(ROWS)):
    t = Tally()
    counts = {"images": 0, "list_match": 0, "hash_match": 0, "show_super_match": 0, "refused_correctly": 0,
              "compressed_rows_verified": 0, "blocked_rows": 0, "images_unchanged": 0, "old_version_rows": 0,
              "unclean_rows": 0, "casefold_rows": 0, "big_dir_rows": 0, "multi_device_rows": 0, "encrypted_rows": 0,
              "refused_future": 0, "future_compatible_read": 0,
              "refused_damaged": 0, "output_limited": 0}
    for row in rows:
        spec = ROWS[row]
        d = os.path.join(work, row)
        os.makedirs(d, exist_ok=True)
        maker = oracle
        if spec["writer"]:
            if not writer:
                counts["blocked_rows"] += 1
                print("%-14s BLOCKED: no corpus writer given (scripts/corpus/build-writer.sh)" % row)
                continue
            maker = writer
        try:
            imgs, m = build(row, d, maker)
        except (subprocess.CalledProcessError, RuntimeError) as e:
            t.check(False, "%s: %s could not build the image: %s" % (row, maker, e))
            continue
        counts["images"] += 1
        t.check(manifest_matches(row, d), "%s: the generated manifest differs from scripts/corpus/manifests/%s"
                % (row, row))
        held = check_extents(t, row, imgs, oracle)
        counts["compressed_rows_verified"] += held and any(b"compress" in e for e in spec["extents"])
        before = [file_sha(i) for i in imgs]
        r = check_row(t, row, imgs, m, oracle, native, exe, work)
        if spec["locked"]:
            r["extra"] &= held & check_locked(t, row, imgs, oracle, native, exe, d)
            r["extra"] &= check_console(t, row, imgs, native, exe)
        unchanged = t.check([file_sha(i) for i in imgs] == before, "%s: the reads changed the image" % row)
        counts["images_unchanged"] += unchanged
        counts["list_match"] += r["list"]
        counts["hash_match"] += r["hash"]
        counts["show_super_match"] += r["super"]
        counts["refused_correctly"] += bool(r["refused"])
        whole = r["list"] and r["hash"] and r["super"] and r["extra"] and unchanged
        for flag, key in (("empty", "old_version_rows"), ("unclean", "unclean_rows"), ("aliases", "casefold_rows"),
                          ("dirents_min", "big_dir_rows"), ("locked", "encrypted_rows")):
            counts[key] += bool(spec[flag]) and whole
        counts["multi_device_rows"] += spec["devices"] > 1 and whole
        print("%-14s list %s  data %s  show-super %s  unchanged %s%s" % (
            row, ok(r["list"]), ok(r["hash"]), ok(r["super"] and r["extra"]), ok(unchanged),
            "" if r["refused"] is None else "  export refused %s" % ok(r["refused"])))
    check_refusals(t, work, native, exe, counts)
    check_limits(t, work, native, exe, counts)
    counts["checks"], counts["passes"] = t.checks, t.passes
    write_results(results, counts, "check: bcw.exe under Wine vs the generator, bcw native and the oracle")
    print("images %d, checks %d, passes %d" % (counts["images"], t.checks, t.passes))
    for f in t.failures[:40]:
        print("FAIL:", f)
    return 0 if not t.failures else 1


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
    for cmd in (["list", "-R", arg(imgs, True)], ["export", arg(imgs, True), out]):
        shutil.rmtree(out, ignore_errors=True)
        try:
            r = run(["wine", exe] + cmd, timeout=timeout, secret=key)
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


def cmd_hostile(work, exe, results, state=None, rerun=(), timeout=120):
    """Sharded by row and resumable: each finished row is appended to STATE (default
    WORK/hostile-state.jsonl), a rerun skips the rows already there, so a stop loses one row.
    The rows in RERUN run again; their new line comes later in STATE, so it is the one read."""
    state = state or os.path.join(work, "hostile-state.jsonl")
    done = {k: s for k, s in load_shards(state).items() if s["row"] not in rerun}
    shards = []
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        for row, spec in ROWS.items():
            imgs = images_of(row, os.path.join(work, row))
            if not all(os.path.exists(i) for i in imgs):
                if spec["writer"]:
                    continue
                print("hostile: %s missing: run check first" % imgs[0])
                return 1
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
        trees.gen(argv[1], ROWS[argv[1]]["kind"], argv[2])
        return 0
    if argv[:2] == ["check", "--subset"] and len(argv) == 7:
        return cmd_check(*argv[2:], rows=SUBSET)
    if len(argv) in (6, 7) and argv[0] == "check":
        return cmd_check(*argv[1:])
    if argv[:1] == ["hostile"]:
        rest, rerun, args = [], [], iter(argv)
        for a in args:
            (rerun if a == "--rerun" else rest).append(next(args, "") if a == "--rerun" else a)
        if len(rest) in (4, 5) and all(r in ROWS for r in rerun):
            return cmd_hostile(*rest[1:], rerun=rerun)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
