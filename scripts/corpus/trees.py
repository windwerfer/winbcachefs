# SPDX-License-Identifier: GPL-2.0
"""Seeded directory trees for the corpus rows, and their manifests (docs/contracts/test-images.md).

Every byte, mode and time of a tree comes from the row's seed, so a manifest is the same on every
host: the umask is pinned, every mtime is set, a directory's size is not recorded.
"""

import hashlib
import os
import random
import shutil
import stat

SEED = 20261206
MTIME_BASE = 1_700_000_000

TEXT = (b"bcachefs on Windows reads what Linux wrote. " * 3 + b"\n")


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
    for n in sizes:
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


def gen_bulk(root, rng):
    """gen_plain's shapes and 44 MiB of larger files: extents over many buckets, and on every member
    of a multi-device filesystem."""
    gen_plain(root, rng)
    for i, mib in enumerate([16, 8, 4, 4, 4, 2, 2, 1, 1, 1, 1]):
        put(root, b"bulk/%02d-%dMiB.bin" % (i, mib), rng.randbytes(mib << 20), 0o644, rng)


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


def gen_empty(root, rng):
    """No tree: the image is formatted empty (`--version` refuses `--source`)."""


def gen_many(root, rng):
    """Enough small files that writing them takes the oracle about a second: the unclean row
    kills it halfway."""
    for i in range(6000):
        put(root, b"d%d/f%05d" % (i % 8, i), rng.randbytes(rng.randrange(0, 4096)), 0o644, rng)


# Names whose upper- and lower-case forms casefold to themselves (no collisions inside a directory).
CASEFOLD_NAMES = ["ReadMe.TXT", "Stra\u00dfe.txt", "\u00c9COLE", "MiXeD/Sub/File.Dat", "\u03a9mega.bin",
                  "lower/only.txt"]


def gen_casefold(root, rng):
    for i, n in enumerate(CASEFOLD_NAMES):
        put(root, n.encode(), b"%d: %s\n" % (i, n.encode()), 0o644, rng)


def gen_bigdir(root, rng):
    """One directory spanning several dirent btree nodes (10 at the default 256k node size)."""
    for i in range(5000):
        put(root, b"big/entry-%05d-%s" % (i, b"n" * (i % 40)), b"%d\n" % i, 0o644, rng)


GENERATORS = {"plain": gen_plain, "bulk": gen_bulk, "compressible": gen_compressible, "names": gen_names,
              "empty": gen_empty, "many": gen_many, "casefold": gen_casefold, "bigdir": gen_bigdir}


def kind_of(st_mode):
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


def write_manifest(m, path):
    with open(path, "w") as f:
        f.write("# path\tkind\tperm\tsize\tmtime\tsha256\ttarget (bytes as \\xHH)\n")
        for p in sorted(m):
            e = m[p]
            f.write("%s\t%s\t%04o\t%d\t%s\t%s\t%s\n" % (esc(p), e["kind"], e["perm"], e["size"], e["mtime"],
                                                       e["sha256"], esc(e["target"]) if e["target"] else "-"))


def read_manifest(path):
    """What write_manifest() wrote there, as manifest() gave it."""
    out = {}
    with open(path) as f:
        for line in f:
            if line.startswith("# "):
                continue
            p, kind, perm, size, mtime, sha256, target = line.rstrip("\n").split("\t")
            out[unesc(p)] = {"kind": kind, "perm": int(perm, 8), "size": int(size), "mtime": mtime,
                             "sha256": sha256, "target": unesc(target) if kind == "l" else None}
    return out


def gen(row, kind, d):
    """@row's tree (generator @kind) in @d/tree and its manifest in @d/manifest.tsv."""
    tree = os.path.join(d, "tree")
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(tree)
    rng = random.Random("%s/%d" % (row, SEED))
    os.umask(0o022)  # directory and FIFO modes in the manifest are the generator's, not the host's
    GENERATORS[kind](tree, rng)
    # directories last, deepest first, so adding their entries does not move them;
    # same-depth order is the path, not readdir (which differs between hosts)
    for dirpath, _, _ in sorted(os.walk(tree), key=lambda w: (-w[0].count(os.sep), w[0])):
        if dirpath != tree:
            t = mtime_ns(rng)
            os.utime(dirpath, ns=(t, t))
    m = manifest(tree)
    write_manifest(m, os.path.join(d, "manifest.tsv"))
    return tree, m
