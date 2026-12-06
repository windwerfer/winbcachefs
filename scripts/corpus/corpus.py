#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""winbcachefs image corpus: generate, build, check (docs/contracts/test-images.md).

  corpus.py gen    ROW DIR             seeded tree in DIR/tree, its manifest in DIR/manifest.tsv
  corpus.py build  ROW DIR ORACLE      gen, then DIR/ROW.img with ORACLE's `format --source`
  corpus.py check  WORK ORACLE NATIVE EXE RESULTS [WRITER]
        build every row in WORK, read each image with EXE (bcw.exe, under Wine) and compare
        with (a) the generator's manifest, (b) NATIVE (bcw on Linux, upstream's linux_user port)
        and ORACLE's show-super; write the counts to RESULTS (TOML). Exit 1 on any difference.
        WRITER (scripts/corpus/build-writer.sh) builds the rows the pure oracle cannot write;
        without it they are BLOCKED, never passes.
  corpus.py hostile WORK EXE RESULTS   truncated and bit-flipped copies of every built image:
        each must end in a clean exit code (0 or bcw's error codes), never a crash or a hang.

Stdlib only. Images live under WORK (never in the repository); every run rebuilds them from the
seed, so they are reproducible without a corpus repository.
"""

import hashlib
import os
import re
import random
import shutil
import subprocess
import sys
import tempfile

SEED = 20261206
MTIME_BASE = 1_700_000_000
LOST_FOUND = b"lost+found"
# bcw's exit codes for a clean failure (bcw-core error.rs Class::CODES)
CLEAN_CODES = {0, 2, 3, 4, 5, 6, 7}

TEXT = (b"bcachefs on Windows reads what Linux wrote. " * 3 + b"\n")

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFESTS = os.path.join(HERE, "manifests")

# Rows the pure oracle cannot write at the pin: upstream 11c35f7's `format --source` (and `image
# create`) panics with lz4 or gzip, "Mempool<Compress> used before it was made" at
# fs/data/compress.rs:506: in userspace both codecs need no workspace, a pool of 0-byte elements
# never counts as made. The writer is the pin plus writer-fix.patch (`size.max(1)`); the pure
# oracle still reads and checks what it wrote (docs/gaps.md G6).
WRITER_ROWS = {"compress-lz4", "compress-gzip"}

# row -> (tree kind, extra format arguments, export expected to succeed)
ROWS = {
    "v1.40-plain": ("plain", [], True),
    "compress-lz4": ("compressible", ["--compression=lz4"], True),
    "compress-gzip": ("compressible", ["--compression=gzip"], True),
    "compress-zstd": ("compressible", ["--compression=zstd"], True),
    "names": ("names", [], False),
}


def mtime_ns(rng):
    return (MTIME_BASE + rng.randrange(0, 10**8)) * 10**9 + rng.randrange(0, 10**9)


def put(root, rel, data, mode, rng):
    p = os.path.join(root, os.fsdecode(rel))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    os.chmod(p, mode)
    os.utime(p, ns=(mtime_ns(rng), mtime_ns(rng)))


def link(root, rel, target, rng):
    p = os.path.join(root, os.fsdecode(rel))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    os.symlink(os.fsdecode(target), p)
    t = mtime_ns(rng)
    os.utime(p, ns=(t, t), follow_symlinks=False)


def gen_plain(root, rng):
    sizes = [0, 1, 511, 512, 513, 4095, 4096, 4097, 65537, 300_000, 1_500_000]
    for i, n in enumerate(sizes):
        put(root, b"files/size-%d.bin" % n, rng.randbytes(n), 0o644, rng)
    for d in range(4):
        sub = b"/".join(b"d%d" % k for k in range(d + 1))
        for j in range(3):
            put(root, sub + b"/f%d.txt" % j, TEXT * rng.randrange(1, 50), 0o600 + j * 0o44, rng)
    put(root, b"modes/exec.sh", b"#!/bin/sh\necho hi\n", 0o755, rng)
    put(root, b"modes/readonly", b"ro\n", 0o444, rng)
    os.makedirs(os.path.join(root, "empty-dir"))
    link(root, b"links/relative", b"../files/size-1.bin", rng)
    link(root, b"links/absolute", b"/etc/hostname", rng)
    link(root, b"links/dangling", b"nowhere/at/all", rng)
    os.mkfifo(os.path.join(root, "special-fifo"))
    t = mtime_ns(rng)
    os.utime(os.path.join(root, "special-fifo"), ns=(t, t))


def gen_compressible(root, rng):
    for i in range(6):
        words = [rng.choice([b"alpha", b"beta", b"gamma", b"delta", b"\n"]) for _ in range(20000 * (i + 1))]
        put(root, b"text/%d.txt" % i, b" ".join(words), 0o644, rng)
    put(root, b"zeros.bin", bytes(700_000), 0o644, rng)
    put(root, b"incompressible.bin", rng.randbytes(400_000), 0o644, rng)
    put(root, b"small.txt", TEXT, 0o644, rng)


NAMES = [
    b"plain.txt", b"caf\xc3\xa9 \xe2\x98\x95.txt", b"bad-utf8-\xff\xfe", b"trunc-\xe2\x82",
    b"colon:name", b"question?", b"star*", b"pipe|", b"lt<gt>", b'quote"', b"back\\slash",
    b"trailing.", b"trailing ", b"CON", b"nul.txt", b"com1", b"Readme", b"README",
    b"tab\tname", b"nl\nname", b"x" * 255, b"\x01ctrl",
]


def gen_names(root, rng):
    for i, n in enumerate(NAMES):
        put(root, b"n/" + n, b"%d\n" % i, 0o644, rng)
    put(root, b"deep/" + b"/".join(b"level%02d" % k for k in range(40)) + b"/leaf", b"deep\n", 0o644, rng)


GENERATORS = {"plain": gen_plain, "compressible": gen_compressible, "names": gen_names}


def kind_of(st_mode):
    import stat
    for test, k in ((stat.S_ISDIR, "d"), (stat.S_ISREG, "f"), (stat.S_ISLNK, "l"),
                    (stat.S_ISFIFO, "p"), (stat.S_ISCHR, "c"), (stat.S_ISBLK, "b"), (stat.S_ISSOCK, "s")):
        if test(st_mode):
            return k
    return "?"


def manifest(tree):
    """path (bytes) -> dict(kind, perm, size, mtime, sha256, target), from the generated tree."""
    out = {}
    btree = os.fsencode(tree)
    for dirpath, dirnames, filenames in os.walk(btree):
        for name in dirnames + filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, btree)
            st = os.lstat(full)
            k = kind_of(st.st_mode)
            # a directory's size is the host filesystem's, not the generator's
            e = {"kind": k, "perm": st.st_mode & 0o7777, "size": st.st_size if k in "fl" else 0,
                 "mtime": "%d.%09d" % divmod(st.st_mtime_ns, 10**9), "sha256": "-", "target": None}
            if k == "f":
                with open(full, "rb") as f:
                    e["sha256"] = hashlib.sha256(f.read()).hexdigest()
            if k == "l":
                e["target"] = os.readlink(full)
            out[rel] = e
    return out


def esc(b):
    return "".join(chr(c) if 0x21 <= c < 0x7f and c != 0x5c else "\\x%02x" % c for c in b)


def write_manifest(m, path):
    with open(path, "w") as f:
        f.write("# path\tkind\tperm\tsize\tmtime\tsha256\ttarget (bytes as \\xHH)\n")
        for p in sorted(m):
            e = m[p]
            f.write("%s\t%s\t%04o\t%d\t%s\t%s\t%s\n" % (esc(p), e["kind"], e["perm"], e["size"], e["mtime"],
                                                       e["sha256"], esc(e["target"]) if e["target"] else "-"))


def gen(row, d):
    kind = ROWS[row][0]
    tree = os.path.join(d, "tree")
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(tree)
    rng = random.Random("%s/%d" % (row, SEED))
    os.umask(0o022)  # directory and FIFO modes in the manifest are the generator's, not the host's
    GENERATORS[kind](tree, rng)
    # directories last, deepest first, so adding their entries does not move them
    for dirpath, _, _ in sorted(os.walk(tree), key=lambda w: -w[0].count(os.sep)):
        if dirpath != tree:
            t = mtime_ns(rng)
            os.utime(dirpath, ns=(t, t))
    m = manifest(tree)
    write_manifest(m, os.path.join(d, "manifest.tsv"))
    return tree, m


def build(row, d, oracle):
    """@row's image in @d, made by @oracle (the writer, for WRITER_ROWS)."""
    tree, m = gen(row, d)
    img = os.path.join(d, row + ".img")
    if os.path.exists(img):
        os.remove(img)
    with open(img, "wb") as f:
        f.truncate(64 << 20)
    subprocess.run([oracle, "format", "--source=" + tree] + ROWS[row][1] + [img],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return img, m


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


def run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, timeout=timeout)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compare_generator(t, row, m, listing):
    ok = True
    want = set(m)
    got = set(listing) - {LOST_FOUND}
    ok &= t.check(want == got, "%s: paths differ from the generator: missing %s, extra %s"
                  % (row, sorted(want - got)[:5], sorted(got - want)[:5]))
    for p in sorted(want & got):
        e, g = m[p], listing[p]
        same = e["kind"] == g["kind"] and e["perm"] == g["perm"] and e["target"] == g["target"]
        if e["kind"] in "fl":
            same &= e["size"] == g["size"] and e["mtime"] == g["mtime"]
        ok &= t.check(same, "%s: %r: generator %s, bcw %s" % (row, p, e, g))
    return ok


def check_row(t, row, img, m, oracle, native, exe, work):
    res = {"list": True, "hash": True, "super": True, "refused": None}
    wl, nl = run(["wine", exe, "list", "-R", img]), run([native, "list", "-R", img])
    res["list"] &= t.check(wl.returncode == 0, "%s: wine list exit %d: %s" % (row, wl.returncode, wl.stderr[-500:]))
    res["list"] &= t.check(wl.stdout == nl.stdout and nl.returncode == 0, "%s: wine and native listings differ" % row)
    listing = parse_listing(wl.stdout.decode()) if wl.returncode == 0 else {}
    res["list"] &= compare_generator(t, row, m, listing)

    ws, os_ = run(["wine", exe, "show-super", img]), run([oracle, "show-super", img])
    wlines = ws.stdout.decode().splitlines()
    olines = os_.stdout.decode().splitlines()
    olines = [l for l in olines if not l.startswith("WARNING:") and not l.startswith("         please")]
    res["super"] &= t.check(ws.returncode == 0 and len(wlines) > 20 and olines[:len(wlines)] == wlines
                            and len(olines) > len(wlines) and olines[len(wlines)].startswith("Device"),
                            "%s: show-super differs from the oracle's" % row)

    files = sorted(p for p, e in m.items() if e["kind"] == "f")
    exportable = ROWS[row][2]
    out = os.path.join(work, row + ".export")
    shutil.rmtree(out, ignore_errors=True)
    we = run(["wine", exe, "export", img, out])
    if exportable:
        res["hash"] &= t.check(we.returncode == 0, "%s: export exit %d: %s" % (row, we.returncode, we.stderr[-500:]))
        for p in files:
            try:
                with open(os.path.join(os.fsencode(out), p), "rb") as f:
                    got = sha(f.read())
            except OSError as e:
                got = str(e)
            res["hash"] &= t.check(got == m[p]["sha256"], "%s: %r exported %s, generator %s" % (row, p, got, m[p]["sha256"]))
        # a sample through cat, Windows against Linux
        for p in files[:: max(1, len(files) // 4)]:
            arg = esc(p)
            wc, nc = run(["wine", exe, "cat", img, arg]), run([native, "cat", img, arg])
            res["hash"] &= t.check(wc.returncode == 0 and sha(wc.stdout) == m[p]["sha256"] == sha(nc.stdout),
                                   "%s: cat %r differs" % (row, p))
    else:
        res["refused"] = t.check(we.returncode == 7 and not os.path.exists(out),
                                 "%s: export should refuse with exit 7 and write nothing: exit %d"
                                 % (row, we.returncode))
        for p in files:
            arg = esc(p)
            wc, nc = run(["wine", exe, "cat", img, arg]), run([native, "cat", img, arg])
            res["hash"] &= t.check(wc.returncode == 0 and sha(wc.stdout) == m[p]["sha256"] == sha(nc.stdout),
                                   "%s: cat %r: exit %d, %s" % (row, p, wc.returncode, wc.stderr[-300:]))
    return res


def compressed_extents(oracle, img, algo):
    """Whether the image really holds extents of @algo: else the row tests nothing."""
    r = run([oracle, "list", "-b", "extents", img])
    return re.search(rb"compress %s\b" % algo.encode(), r.stdout) is not None


def write_results(path, values, comment):
    with open(path, "w") as f:
        f.write("# Written by scripts/corpus/corpus.py; do not edit. Floors: scorecard/floors.toml.\n")
        f.write("# %s\n" % comment)
        for k, v in values.items():
            f.write("%s = %d\n" % (k, v))


def manifest_matches(row, d):
    """Whether the manifest just generated is the committed one: the seed still makes the tree."""
    try:
        with open(os.path.join(MANIFESTS, row + ".tsv"), "rb") as f:
            want = f.read()
    except OSError:
        return False
    with open(os.path.join(d, "manifest.tsv"), "rb") as f:
        return f.read() == want


def cmd_check(work, oracle, native, exe, results, writer=None):
    t = Tally()
    counts = {"images": 0, "list_match": 0, "hash_match": 0, "show_super_match": 0, "refused_correctly": 0,
              "compressed_rows_verified": 0, "blocked_rows": 0}
    for row in ROWS:
        d = os.path.join(work, row)
        os.makedirs(d, exist_ok=True)
        maker = oracle
        if row in WRITER_ROWS:
            if not writer:
                counts["blocked_rows"] += 1
                print("%-14s BLOCKED: no corpus writer given (scripts/corpus/build-writer.sh)" % row)
                continue
            maker = writer
        try:
            img, m = build(row, d, maker)
        except subprocess.CalledProcessError as e:
            t.check(False, "%s: %s could not build the image: %s" % (row, maker, e))
            continue
        counts["images"] += 1
        t.check(manifest_matches(row, d), "%s: the generated manifest differs from scripts/corpus/manifests/%s.tsv"
                % (row, row))
        if row.startswith("compress-"):
            algo = row.split("-", 1)[1]
            if t.check(compressed_extents(oracle, img, algo), "%s: no %s extents in the image" % (row, algo)):
                counts["compressed_rows_verified"] += 1
        r = check_row(t, row, img, m, oracle, native, exe, work)
        counts["list_match"] += r["list"]
        counts["hash_match"] += r["hash"]
        counts["show_super_match"] += r["super"]
        counts["refused_correctly"] += bool(r["refused"])
        print("%-14s list %s  data %s  show-super %s%s" % (
            row, ok(r["list"]), ok(r["hash"]), ok(r["super"]),
            "" if r["refused"] is None else "  export refused %s" % ok(r["refused"])))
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


def cmd_hostile(work, exe, results, timeout=120):
    rng = random.Random(SEED)
    counts = {"hostile_variants": 0, "hostile_clean": 0, "hostile_crash": 0, "hostile_hang": 0}
    bad = []
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        for row in ROWS:
            img = os.path.join(work, row, row + ".img")
            if not os.path.exists(img):
                if row in WRITER_ROWS:
                    continue
                print("hostile: %s missing: run check first" % img)
                return 1
            for name, how in variants(img, rng):
                v = os.path.join(scratch, "v.img")
                mutate(img, v, how)
                counts["hostile_variants"] += 1
                worst = "clean"
                for cmd in (["list", "-R", v], ["export", v, os.path.join(scratch, "out")]):
                    shutil.rmtree(os.path.join(scratch, "out"), ignore_errors=True)
                    try:
                        r = run(["wine", exe] + cmd, timeout=timeout)
                        if r.returncode not in CLEAN_CODES:
                            worst = "crash"
                            bad.append("%s/%s %s: exit %d: %s" % (row, name, cmd[0], r.returncode,
                                                                 r.stderr.decode(errors="replace")[-300:]))
                    except subprocess.TimeoutExpired:
                        subprocess.run(["wineserver", "-k"], capture_output=True)
                        worst = "hang"
                        bad.append("%s/%s %s: no exit within %ds" % (row, name, cmd[0], timeout))
                    if worst != "clean":
                        break
                counts["hostile_" + worst] += 1
                print("%-14s %-22s %s" % (row, name, worst))
    write_results(results, counts, "hostile: truncated and bit-flipped corpus images, bcw.exe under Wine")
    print("hostile: %d variants, %d clean, %d crash, %d hang" % (
        counts["hostile_variants"], counts["hostile_clean"], counts["hostile_crash"], counts["hostile_hang"]))
    for b in bad:
        print("CRASH:", b)
    return 0 if not bad else 1


def main(argv):
    if len(argv) >= 3 and argv[0] == "gen":
        gen(argv[1], argv[2])
        return 0
    if len(argv) >= 4 and argv[0] == "build":
        build(argv[1], argv[2], argv[3])
        return 0
    if len(argv) in (6, 7) and argv[0] == "check":
        return cmd_check(*argv[1:])
    if len(argv) == 4 and argv[0] == "hostile":
        return cmd_hostile(*argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
