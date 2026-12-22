#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""The corpus differential on real partitions (docs/contracts/test-images.md, "Real devices").

  realdev.py WORK ORACLE WRITER NATIVE EXE RESULTS [--full-hash] [--on NAME,...] [CASE]...

Run it through scripts/realdev.sh run. Each case of DEVICE_ROWS: ORACLE (WRITER for lz4) formats the
case's partitions with its tree (`bti gen` of bcachefs-test-images, the device rows of its `bti list`),
ERASING them, and sets the passphrase of a locked case; then EXE
(bcw.exe under Wine) reads them and is compared as corpus.py compares an image. From then on nothing
may write: each partition's kernel write counter and the sha256 of its first and last GiB, and with
--full-hash of all of it, must be the same before and after the reads. A partition is named by
name; its path comes from realdev.sh, which refuses everything else. RESULTS keeps one [case]
table each, replaced when the case runs again. --on names other partitions than the SD card's, for a
case the first as many as it needs; such a run is printed, not recorded.
"""

import hashlib
import os
import re
import subprocess
import sys
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import corpus  # noqa: E402
from corpus import IMGS, run  # noqa: E402

REALDEV = os.path.join(HERE, "..", "realdev.sh")
GIB = 1 << 30
# The partitions of a case by how many it needs: the small one alone, the two equal ones, all.
PARTITIONS = {1: ["4"], 2: ["2", "3"], 3: ["2", "3", "4"]}


def F(fmt=(), tree="dev-bulk", devices=1, writer=False, locked=False, fmt_dev=(), extents=()):
    """How a case formats its partitions, which bti cannot do (it writes image files only): format
    arguments (@fmt_dev before each partition), the tree (bti's row whose tree and manifest it takes), the
    partitions it needs, whether the writer formats it, whether it is locked with corpus.PASSPHRASE, and
    the patterns the oracle's `list -b extents` must show, else the case tests nothing."""
    return dict(fmt=list(fmt), tree=tree, devices=devices, writer=writer, locked=locked, fmt_dev=list(fmt_dev),
                extents=list(extents))


# format's own passphrase options leave the tree out (docs/gaps.md G11): lock() adds the passphrase.
ENCRYPTED = ["--encrypted", "--no_passphrase"]
CHACHA20 = rb"csum chacha20_poly1305"
ZSTD = rb"compress zstd\b"

# The cases, each a device row of bcachefs-test-images (`bti gen ROW` makes its tree).
DEVICE_ROWS = {
    "dev-plain": F(),
    "dev-zstd": F(["--compression=zstd"], tree="compress-zstd", extents=[ZSTD]),
    "dev-lz4": F(["--compression=lz4"], writer=True, tree="compress-lz4", extents=[rb"compress lz4\b"]),
    **{"dev-" + c: F(["--data_checksum=" + c, "--metadata_checksum=" + c], extents=[rb"csum %s\b" % c.encode()])
       for c in ("crc32c", "crc64", "xxhash")},
    # format writes most file data once on big members (docs/gaps.md G12): the small one has both copies
    "dev-replicas": F(["--replicas=2"], devices=2),
    "dev-replicas-small": F(["--replicas=2"], devices=2, fmt_dev=["--fs_size=128M"], extents=[rb"durability: 2\b"]),
    "dev-ec": F(["--replicas=2", "--erasure_code"], devices=3, extents=[rb"stripe_ptr: "]),
    "dev-encrypted-nopass": F(ENCRYPTED, extents=[CHACHA20]),
    "dev-encrypted": F(ENCRYPTED, extents=[CHACHA20], locked=True),
}
# ... and prepare_nvme.py's case, the image row encrypted-zstd on the NVMe drive
FORMATS = {**DEVICE_ROWS, "encrypted-zstd": F(ENCRYPTED + ["--compression=zstd"], tree="compress-zstd", locked=True,
                                              extents=[CHACHA20, ZSTD])}
corpus.SPECS.update({row: corpus.spec(devices=f["devices"], locked=f["locked"]) for row, f in FORMATS.items()})

# What the oracle's `list -b inodes -m nodes`
NODES = {"dev-replicas": rb"durability: 2\b"}
# ... and its show-super
SUPER = {"dev-" + c: rb"metadata_checksum: .*\[%s\]" % c.encode() for c in ("crc32c", "crc64", "xxhash")}


class Device:
    def __init__(self, path):
        self.path = path
        rdev = os.stat(path).st_rdev
        self.sys = "/sys/dev/block/%d:%d" % (os.major(rdev), os.minor(rdev))
        with open(self.sys + "/size") as f:
            self.size = int(f.read()) * 512

    def sectors(self):
        """Sectors read from and written to it since boot (Documentation/block/stat.rst)."""
        with open(self.sys + "/stat") as f:
            s = f.read().split()
        return int(s[2]), int(s[6])

    def settle(self):
        """Dirty pages written out, so they count as writes; clean ones dropped, so the next
        read comes from the device."""
        fd = os.open(self.path, os.O_RDONLY)
        try:
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)

    def sha(self, start, end):
        h = hashlib.sha256()
        with open(self.path, "rb", buffering=0) as f:
            f.seek(start)
            while start < end:
                block = f.read(min(1 << 22, end - start))
                if not block:
                    raise RuntimeError("%s ends at %d, not %d" % (self.path, start, end))
                h.update(block)
                start += len(block)
        return h.hexdigest()

    def state(self, full):
        """What must not change: the write counter and the hashes."""
        self.settle()
        s = {"written_sectors": self.sectors()[1], "sha256_first_gib": self.sha(0, GIB),
             "sha256_last_gib": self.sha(self.size - GIB, self.size)}
        if full:
            s["sha256_whole"] = self.sha(0, self.size)
        self.settle()
        return s


def partitions(n, on):
    names = on[:n] if on else PARTITIONS[n]
    if len(names) < n:
        raise RuntimeError("needs %d partitions, --on names %d" % (n, len(names)))
    r = run([REALDEV, "path"] + names)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace"))
    return [Device(p) for p in r.stdout.decode().split()]


def format_cmd(row, bcachefs, tree, targets):
    f = FORMATS[row]
    devs = [a for t in targets for a in f["fmt_dev"] + [t]]
    return [bcachefs, "format", "--source=" + tree] + f["fmt"] + devs


def checked(cmd, secret=b""):
    """@cmd's stdout; a failure is an error that holds all it said."""
    r = run(cmd, timeout=None, secret=secret)
    if r.returncode:
        raise RuntimeError("%s exited %d\n--- stdout\n%s--- stderr\n%s" % (
            subprocess.list2cmdline(cmd), r.returncode, r.stdout.decode(errors="replace"),
            r.stderr.decode(errors="replace")))
    return r.stdout


def lock(oracle, targets):
    """corpus.PASSPHRASE set on a filesystem formatted with its key in the clear."""
    checked([oracle, "set-passphrase"] + targets, secret=corpus.PASSPHRASE)


def generate(row, d):
    """@row's tree and manifest in @d (`bti gen`), and whether the manifest is the committed one."""
    tree, m = corpus.bti_gen(row, d)
    return tree, m, corpus.manifest_matches(FORMATS[row]["tree"], os.path.join(d, "manifest.tsv"))


def check_extents(t, row, devs, p):
    """The extents the case is named for are there."""
    good, extents = True, FORMATS[row]["extents"]
    listed = p.oracle(["list", "-b", "extents", IMGS], devs, corpus.secret(row)).stdout if extents else b""
    for want in extents:
        good &= t.check(re.search(want, listed) is not None, "%s: no key in extents shows %r" % (row, want))
    return good


def check_evidence(t, row, devs, p):
    """The filesystem really has what the case is named for."""
    check_extents(t, row, devs, p)
    if row in NODES:
        r = p.oracle(["list", "-b", "inodes", "-m", "nodes", IMGS], devs)
        t.check(re.search(NODES[row], r.stdout) is not None, "%s: no btree node shows %r" % (row, NODES[row]))
    if row in SUPER:
        r = p.oracle(["show-super", IMGS], devs[:1])
        t.check(re.search(SUPER[row], r.stdout) is not None, "%s: show-super lacks %r" % (row, SUPER[row]))


def check_degraded(t, row, devs, m, p):
    """Each member left out in turn. The listing (it reads symlink targets, which are data) and each
    file are right, or refused as bcw on Linux refuses them, never wrong: a stripe gives them all,
    two copies those format wrote twice. The files read, per member left out."""
    def refused(r):
        return row != "dev-ec" and r.returncode == corpus.Exit.READ and b"no_device_to_read_from" in r.stderr

    files, counts = sorted(f for f, e in m.items() if e["kind"] == "f"), []
    bulk = 0
    for gone in devs:
        left = [d for d in devs if d != gone]
        what = "%s without %s" % (row, os.path.basename(gone))
        wl, nl = (program(["list", "-R", IMGS], left) for program in (p.windows, p.native))
        t.check((wl.returncode == 0 or refused(wl)) and (wl.returncode, wl.stdout) == (nl.returncode, nl.stdout),
                "%s: list exit %d (native %d): %s" % (what, wl.returncode, nl.returncode, wl.stderr[-300:]))
        if wl.returncode == 0:
            listing = corpus.parse_listing(wl.stdout.decode())
            corpus.compare_generator(t, row, m, listing)
        got = 0
        for f in files:
            w, n = (program(["cat", IMGS, corpus.esc(f)], left) for program in (p.windows, p.native))
            right = w.returncode == 0 and w.sha == m[f]["sha256"]
            t.check(w.returncode == n.returncode and (right or refused(w)),
                    "%s: cat %r: exit %d (native %d): %s" % (what, f, w.returncode, n.returncode, w.stderr[-300:]))
            got += right
            bulk += right and f.startswith(b"bulk/")
        counts.append(got)
    if FORMATS[row]["extents"]:
        t.check(bulk, "%s: no large file read with a member left out" % row)
    return counts


def run_case(row, work, oracle, writer, native, exe, full, on):
    spec, t, p = DEVICE_ROWS[row], corpus.Tally(), corpus.programs(oracle, native, exe)
    devices = partitions(spec["devices"], on)
    devs = [d.path for d in devices]
    d = os.path.join(work, row)
    os.makedirs(d, exist_ok=True)
    tree, m, committed = generate(row, d)
    t.check(committed, "%s: the manifest is not the committed one" % row)
    cmd = format_cmd(row, writer if spec["writer"] else oracle, tree, ["--force"] + devs)
    res = {"partitions": [os.path.basename(dev) for dev in devs], "files": sum(e["kind"] == "f" for e in m.values()),
           "bytes": sum(e["size"] for e in m.values() if e["kind"] == "f")}

    start = time.monotonic()
    checked(cmd)
    if spec["locked"]:
        lock(oracle, devs)
    for dev in devices:
        dev.settle()
    res["format_seconds"] = round(time.monotonic() - start)
    check_evidence(t, row, devs, p)

    before = [dev.state(full) for dev in devices]
    read_before = [dev.sectors()[0] for dev in devices]
    start = time.monotonic()
    corpus.check_row(t, row, devs, m, p, d)
    if spec["locked"]:
        corpus.check_locked(t, row, devs, p, d)
        corpus.check_console(t, row, devs, p)
    if spec["devices"] > 1:
        res["files_read_per_member_left_out"] = check_degraded(t, row, devs, m, p)
    res["compare_seconds"] = round(time.monotonic() - start)
    res["read_sectors"] = [dev.sectors()[0] - r for dev, r in zip(devices, read_before)]
    t.check(all(res["read_sectors"]), "%s: a partition was never read: %s" % (row, res["read_sectors"]))
    after = [dev.state(full) for dev in devices]
    unchanged = t.check(before == after, "%s: the reads changed a partition: %s, then %s" % (row, before, after))

    res.update(unchanged=unchanged, checks=t.checks, passes=t.passes)
    for k in before[0]:
        res[k + "_before"], res[k + "_after"] = [b[k] for b in before], [a[k] for a in after]
    return res, t.failures


def toml(v):
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, list):
        return "[%s]" % ", ".join(map(toml, v))
    return '"%s"' % v if isinstance(v, str) else str(v)


def record(path, row, res):
    try:
        with open(path, "rb") as f:
            cases = tomllib.load(f)
    except FileNotFoundError:
        cases = {}
    cases[row] = res
    with open(path + ".new", "w") as f:
        f.write("# Written by scripts/corpus/realdev.py (scripts/realdev.sh run); do not edit.\n"
                "# bcw.exe under Wine on real partitions: no evidence about Windows itself (W13).\n")
        for name in DEVICE_ROWS:
            if name in cases:
                f.write("\n[%s]\n" % name)
                f.writelines("%s = %s\n" % (k, toml(v)) for k, v in cases[name].items())
    os.replace(path + ".new", path)


def options(args):
    """(full, on, cases) of the arguments after RESULTS, or None if they are wrong."""
    full, on, cases = False, [], []
    args = iter(args)
    for a in args:
        if a == "--full-hash":
            full = True
        elif a == "--on":
            on = next(args, "").split(",")
            if "" in on or len(set(on)) < len(on):
                return None
        elif a in DEVICE_ROWS:
            cases.append(a)
        else:
            return None
    return full, on, cases


def main(argv):
    opts = options(argv[6:])
    if len(argv) < 6 or opts is None:
        print(__doc__ + "\ncases: " + " ".join(DEVICE_ROWS))
        return 2
    full, on, cases = opts
    work, oracle, writer, native, exe, results = argv[:6]
    failed = False
    for row in cases or DEVICE_ROWS:
        try:
            res, failures = run_case(row, work, oracle, writer, native, exe, full, on)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print("%-20s FAIL: %s" % (row, e), flush=True)
            failed = True
            continue
        if not on:
            record(results, row, res)
        print("%-20s %d of %d checks, unchanged %s, format %ds, compare %ds" % (
            row, res["passes"], res["checks"], corpus.ok(res["unchanged"]), res["format_seconds"],
            res["compare_seconds"]), flush=True)
        for f in failures[:20]:
            print("FAIL:", f)
        failed |= bool(failures)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
