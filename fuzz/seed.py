#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Seed images for the fuzz targets (fuzz/fuzz_targets/common.rs): images only, never a device.

  fuzz/seed.py ORACLE [DIR]     DIR defaults to $BCW_FUZZ_SEEDS or /var/tmp/bcw/fuzz-seeds

For each target, DIR/<target>.img and DIR/<target>.region ("offset length", bytes): the on-disk
structure the target overwrites, found with the oracle (`list -m nodes`, `show-super -f
journal_v2`). Also DIR/corpus/<target>/seed, the region's own bytes, as libFuzzer's first input.
"""

import os
import re
import shutil
import struct
import subprocess
import sys
import time

sys.dont_write_bytecode = True  # nothing written next to the scripts
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "corpus"))

import superblock  # noqa: E402
import trees  # noqa: E402

SIZE = 32 << 20
MAX_REGION = 64 << 10


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    out, err = (b.decode(errors="replace") for b in (r.stdout, r.stderr))
    if r.returncode:
        raise SystemExit("seed: %s exited %d\n--- stdout\n%s--- stderr\n%s" % (
            subprocess.list2cmdline(cmd), r.returncode, out, err))
    return out


def small_tree(root, rng):
    """A little of everything a read touches: dirs, small and compressible files, a symlink."""
    for i in range(12):
        trees.put(root, b"d%d/f%02d.txt" % (i % 3, i), trees.TEXT * rng.randrange(1, 40), 0o644, rng)
    words = [rng.choice([b"alpha", b"beta", b"gamma"]) for _ in range(60000)]
    trees.put(root, b"big.txt", b" ".join(words), 0o644, rng)
    trees.put(root, b"random.bin", rng.randbytes(20000), 0o600, rng)
    trees.link(root, b"link", b"d0/f00.txt", rng)


def bucket_size(oracle, img):
    m = re.search(r"Bucket size:\s+([\d.]+)([kMG]?)", run([oracle, "show-super", img]))
    return int(float(m.group(1)) * {"": 1, "k": 1 << 10, "M": 1 << 20, "G": 1 << 30}[m.group(2)])


def root_node(oracle, img, btree):
    """offset and length of @btree's first node: `ptr: <dev> 0:<bucket>:<sector>`, `written <n>`."""
    out = run([oracle, "list", "-b", btree, "-m", "nodes", img])
    m = re.search(r"written (\d+).*?ptr: \S+ \d+:(\d+):(\d+)", out, re.S)
    if not m:
        raise SystemExit("seed: no %s node in %s" % (btree, img))
    written, bucket, sector = (int(g) for g in m.groups())
    return bucket * bucket_size(oracle, img) + sector * 512, written * 512


def newest_journal_bucket(oracle, img):
    """The journal bucket whose first jset has the highest sequence number."""
    m = re.search(r"Buckets:\s+(\d+)-(\d+)", run([oracle, "show-super", "-f", "journal_v2", img]))
    first, last = int(m.group(1)), int(m.group(2))
    bs = bucket_size(oracle, img)
    with open(img, "rb") as f:
        d = f.read()
    best = max(range(first, last + 1), key=lambda b: struct.unpack_from("<Q", d, b * bs + 24)[0]
               if any(d[b * bs:b * bs + 64]) else -1)
    return best * bs, min(bs, MAX_REGION)


def format_image(oracle, tree, img, kill_after=None):
    if os.path.exists(img):
        os.remove(img)
    with open(img, "wb") as f:
        f.truncate(SIZE)
    cmd = [oracle, "format", "--compression=zstd", "--source=" + tree, img]
    if kill_after is None:
        run(cmd)
        return
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(kill_after)
    p.kill()
    p.wait()
    if superblock.fields(img)["clean"]:
        raise SystemExit("seed: the format finished before it was killed")


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    oracle = argv[0]
    out = argv[1] if len(argv) > 1 else os.environ.get("BCW_FUZZ_SEEDS", "/var/tmp/bcw/fuzz-seeds")
    os.makedirs(out, exist_ok=True)
    import random
    work = os.path.join(out, "trees")
    shutil.rmtree(work, ignore_errors=True)
    for name, gen in (("small", small_tree), ("many", trees.gen_many)):
        os.makedirs(os.path.join(work, name))
        gen(os.path.join(work, name), random.Random("fuzz/%s/%d" % (name, trees.SEED)))

    clean = os.path.join(out, "clean.img")
    format_image(oracle, os.path.join(work, "small"), clean)
    unclean = os.path.join(out, "unclean.img")
    format_image(oracle, os.path.join(work, "many"), unclean, kill_after=0.4)

    with open(clean, "rb") as f:
        f.seek(superblock.SB_OFFSET + 124)
        u64s = struct.unpack("<I", f.read(4))[0]
    regions = {
        "superblock": (clean, (superblock.SB_OFFSET, 752 + u64s * 8)),
        "btree_node": (clean, root_node(oracle, clean, "inodes")),
        "extent": (clean, root_node(oracle, clean, "extents")),
        "dirent": (clean, root_node(oracle, clean, "dirents")),
        "journal": (unclean, newest_journal_bucket(oracle, unclean)),
    }
    for target, (img, (offset, length)) in regions.items():
        length = min(length, MAX_REGION)
        shutil.copyfile(img, os.path.join(out, target + ".img"))
        with open(os.path.join(out, target + ".region"), "w") as f:
            f.write("%d %d\n" % (offset, length))
        corpus = os.path.join(out, "corpus", target)
        os.makedirs(corpus, exist_ok=True)
        with open(img, "rb") as f:
            f.seek(offset)
            seed = f.read(length)
        with open(os.path.join(corpus, "seed"), "wb") as f:
            f.write(seed)
        print("%-11s %s at %d, %d bytes" % (target, os.path.basename(img), offset, length))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
