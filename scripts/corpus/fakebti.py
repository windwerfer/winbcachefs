# SPDX-License-Identifier: GPL-2.0
"""For the tests of corpus.py: a directory as `bti build` leaves it (bcachefs-test-images docs/format.md,
"bti build"), its images stand-in bytes. The manifests are the real ones (`bti gen`, run once per tree).
"""

import json
import os
import tempfile

import corpus

SELF = "list -b %s: %s"
# The image rows of profile windi-full as `bti list` shows them: devices, flags, tree, self_checks
ROWS = {
    "v1.40-plain": (1, [], "v1.40-plain", {}),
    "compress-lz4": (1, ["writer", "self-checks=1"], "compress-lz4", {SELF % ("extents", r"compress lz4\b"): True}),
    "compress-gzip": (1, ["writer", "self-checks=1"], "compress-gzip", {SELF % ("extents", r"compress gzip\b"): True}),
    "compress-zstd": (1, ["self-checks=1"], "compress-zstd", {SELF % ("extents", r"compress zstd\b"): True}),
    "names": (1, [], "names", {}),
    **{"v%s-empty" % v: (1, ["empty"], "v%s-empty" % v, {}) for v in ("1.0", "1.1", "1.9", "1.24", "1.33", "1.37")},
    "unclean": (1, ["unclean"], "unclean", {"unclean: clean bit 0, files written": True}),
    "casefold": (1, [], "casefold", {}),
    "big-dir": (1, ["dirents_min=2"], "big-dir", {"dirent btree nodes": {"min": 2, "got": 3}}),
    "multi-2dev": (2, [], "multi-2dev", {}),
    "encrypted": (1, ["locked", "self-checks=1"], "v1.40-plain", {SELF % ("extents", "csum chacha20_poly1305"): True}),
    "encrypted-zstd": (1, ["locked", "self-checks=2"], "compress-zstd",
                       {SELF % ("extents", "csum chacha20_poly1305"): True, SELF % ("extents", r"compress zstd\b"): True}),
    "encrypted-big-dir": (1, ["locked", "dirents_min=2", "self-checks=1"], "big-dir",
                          {SELF % ("extents", "csum chacha20_poly1305"): True,
                           "dirent btree nodes": {"min": 2, "got": 3}}),
    "snapshots": (1, ["fixture=snapshots", "self-checks=4"], "snapshots",
                  {SELF % ("subvolumes", "ro snapshot live"): True, SELF % ("subvolumes", "snapshot live"): True,
                   SELF % ("subvolumes", "fs_parent"): True, SELF % ("snapshots", " tree 2 depth 0 "): True,
                   "fsck -n": True}),
    "snapshots-deep": (1, ["fixture=snapshots-deep", "self-checks=2"], "snapshots-deep",
                       {SELF % ("subvolumes", "ro snapshot live"): True, SELF % ("snapshots", " subvol 1 "): True,
                        "fsck -n": True}),
}
REFUSAL_BASE = {name: "encrypted" if name == "scrypt-huge" else "v1.40-plain" for name in corpus.REFUSALS}
MANIFESTS = {}  # tree -> its manifest file's bytes


def manifest_text(tree):
    """The manifest `bti gen` writes for @tree, generated once."""
    if tree not in MANIFESTS:
        with tempfile.TemporaryDirectory() as d:
            corpus.bti_gen(tree, d)
            with open(os.path.join(d, "manifest.tsv"), "rb") as f:
                MANIFESTS[tree] = f.read()
    return MANIFESTS[tree]


def image_names(row, devices):
    return [row + ".img"] if devices == 1 else ["%s-%d.img" % (row, i) for i in range(devices)]


def write_image(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return {"name": os.path.basename(path), "sha256": corpus.file_sha(path), "bytes": len(data)}


def build(work, rows, blocked=(), failed=(), checks=None, manifests=True, image=None):
    """@work as `bti build` of @rows leaves it, with every refusal row and, with a built snapshots row,
    the damaged rows: path -> row (or refusal or damaged name) of every image. @blocked and
    @failed rows have no images; @checks: row -> self_checks to use instead (None: none ran); without
    @manifests a row's manifest is the header alone; @image(path) writes an image (default: stand-in bytes)."""
    index, made = {"schema": 1, "rows": {}}, {}
    for row in rows:
        devices, flags, tree, self_checks = ROWS[row]
        e = {"status": "built", "base": None, "devices": devices, "flags": flags, "tree": tree, "images": [],
             "self_checks": (checks or {}).get(row, dict(self_checks)), "manifest": row + "/manifest.tsv",
             "passphrase": row + "/passphrase" if "locked" in flags else None, "ops": None}
        index["rows"][row] = e
        if row in blocked or row in failed:
            e.update(status="blocked" if row in blocked else "failed", manifest=None,
                     why="needs writer (--writer-bin)" if row in blocked else "format exited 1")
            continue
        d = os.path.join(work, row)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "manifest.tsv"), "wb") as f:
            f.write(manifest_text(tree) if manifests else b"# path\tkind\tperm\tsize\tmtime\tsha256\ttarget\n")
        if e["passphrase"]:
            with open(os.path.join(d, "passphrase"), "wb") as f:
                f.write(corpus.PASSPHRASE)
        for i, name in enumerate(image_names(row, devices)):
            path = os.path.join(d, name)
            if image:
                image(path)
                with open(path, "rb") as f:
                    e["images"].append(write_image(path, f.read()))
            else:
                e["images"].append(write_image(path, b"%s member %d" % (row.encode(), i)))
            made[path] = row
    built = {r for r, e in index["rows"].items() if e["status"] == "built"}
    changes = list(REFUSAL_BASE.items())  # stand-ins: also where the base row is not among @rows
    changes += [(n, corpus.DAMAGED_BASE) for n in corpus.DAMAGED if corpus.DAMAGED_BASE in built]
    for name, base in changes:
        d = os.path.join(work, name)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name + ".img")
        index["rows"][name] = {"status": "built", "base": base, "devices": None, "flags": None, "tree": None,
                               "images": [write_image(path, name.encode())], "self_checks": None, "manifest": None,
                               "passphrase": None, "ops": None}
        made[path] = name
    with open(os.path.join(work, corpus.INDEX), "w") as f:
        json.dump(index, f, indent=1, sort_keys=True)
    return made
