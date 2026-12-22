#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Seed images for the fuzz targets (fuzz/fuzz_targets/common.rs): images only, never a device.

  fuzz/seed.py ORACLE [DIR]     DIR defaults to $BCW_FUZZ_SEEDS, else a new private temporary directory

For each target, DIR/<target>.img and DIR/<target>.region ("offset length", bytes): the on-disk
structure the target overwrites, found with the oracle (`list -m nodes`, `show-super -f
journal_v2`). Also DIR/corpus/<target>/seed, the region's own bytes, as libFuzzer's first input.
"""

import os
import re
import shutil
import struct
import sys
import tempfile

sys.dont_write_bytecode = True  # nothing written next to the scripts
# The trees, the image maker and the superblock layout of the pinned bcachefs-test-images checkout (CORPUS,
# scripts/corpus-fetch.sh): its library, as its own `bti` uses it
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKOUT = os.environ.get("BCW_CORPUS") or os.path.join(REPO, "..", "bcachefs-test-images")
sys.path.insert(0, os.path.join(CHECKOUT, "lib"))

from bti import build, superblock, trees  # noqa: E402

SIZE = 32 << 20
MAX_REGION = 64 << 10
JSET_HEADER = 56
JSET_NO_FLUSH = 1 << 5


def run(cmd):
    return build.checked(cmd).decode(errors="replace")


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
    written = re.search(r"written (\d+)", out)
    ptr = written and re.compile(r"ptr: \S+ \d+:(\d+):(\d+)").search(out, written.end())
    if not ptr:
        raise SystemExit("seed: no %s node in %s" % (btree, img))
    written, bucket, sector = int(written.group(1)), int(ptr.group(1)), int(ptr.group(2))
    return bucket * bucket_size(oracle, img) + sector * 512, written * 512


def jsets(bucket):
    """(sequence number, whether it is a flush) of each entry of a journal bucket, on 512-byte blocks as our
    images have: struct Jset, fs/format.rs."""
    at, magic = 0, bucket[16:24]
    while any(magic) and bucket[at + 16:at + 24] == magic:
        seq, _version, flags, u64s = struct.unpack_from("<QIII", bucket, at + 24)
        yield seq, not flags & JSET_NO_FLUSH
        at += (JSET_HEADER + u64s * 8 + 511) // 512 * 512


def replayed_journal_bucket(oracle, img):
    """The journal bucket with the newest flush entry: recovery replays that one, and ignores the newer
    ones that are no flush."""
    m = re.search(r"Buckets:\s+(\d+)-(\d+)", run([oracle, "show-super", "-f", "journal_v2", img]))
    first, end = int(m.group(1)), int(m.group(2))  # end is one past the last: fs/journal/sb.rs to_text()
    bs = bucket_size(oracle, img)
    with open(img, "rb") as f:
        d = f.read()
    flushes = [(seq, b) for b in range(first, end) for seq, flush in jsets(d[b * bs:(b + 1) * bs]) if flush]
    if not flushes:
        raise SystemExit("seed: no flush entry in the journal of %s" % img)
    return max(flushes)[1] * bs, min(bs, MAX_REGION)


def format_image(oracle, tree, img, killed=False):
    cmd = [oracle, "format", "--compression=zstd", "--source=" + tree, img]
    build.make_image(cmd, oracle, [img], killed=killed, size=SIZE)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    oracle = argv[0]
    out = argv[1] if len(argv) > 1 else os.environ.get("BCW_FUZZ_SEEDS")
    out = out or tempfile.mkdtemp(prefix="bcw-fuzz-seeds-")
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
    format_image(oracle, os.path.join(work, "many"), unclean, killed=True)

    with open(clean, "rb") as f:
        sb_length = superblock.length(f.read(superblock.SB_OFFSET + superblock.SB_FIELDS), superblock.SB_OFFSET)
    regions = {
        "superblock": (clean, (superblock.SB_OFFSET, sb_length)),
        "btree_node": (clean, root_node(oracle, clean, "inodes")),
        "extent": (clean, root_node(oracle, clean, "extents")),
        "dirent": (clean, root_node(oracle, clean, "dirents")),
        "journal": (unclean, replayed_journal_bucket(oracle, unclean)),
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
    print("BCW_FUZZ_SEEDS=%s" % out)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except RuntimeError as e:
        sys.exit("seed: %s" % e)
