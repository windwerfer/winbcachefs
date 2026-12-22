#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""The native manifest of a bcachefs filesystem, for the test on a real Windows PC (docs/real-windows-test.md).

  manifest.py DIR OUT                  the tree under DIR, which must be on a read-only mount
  manifest.py --tree DIR OUT           the same, of any directory (a generated tree, not a device)
  manifest.py --bcw BCW SOURCE OUT     SOURCE (an image file or a device) as BCW, bcw built for Linux, reads it
  manifest.py --bundle BUNDLE ROW OUT  ROW of a corpus bundle as bcw on Linux read it there (its recorded answers)
  manifest.py compare WANT GOT         two manifests, as test-real.ps1 compares them; exit 1 if they differ

OUT is the corpus's manifest format (schema v1, bcachefs-test-images' lib/bti/manifest.py): one line per path,
tab-separated: path, kind, permissions, size, mtime, sha256, symlink target; bytes outside printable ASCII as
\\xHH. lost+found at the top is left out. Nothing here writes to DIR or SOURCE: a tree is only read, on a mount
that is read-only so that not even an access time changes; bcw opens SOURCE read-only. Passphrase options for --bcw go after it:
--passphrase-file FILE.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # nothing left behind in the kit's folder
HERE = os.path.dirname(os.path.abspath(__file__))
# bti's manifest.py (schema v1): in the kit, lib/bti/ is copied beside this file (scripts/real/kit.sh); here it
# is the pinned bcachefs-test-images checkout's (scripts/corpus-fetch.sh)
CHECKOUT = os.environ.get("BCW_CORPUS") or os.path.join(HERE, "..", "..", "..", "bcachefs-test-images")
sys.path[:0] = [HERE if os.path.isdir(os.path.join(HERE, "bti")) else os.path.join(CHECKOUT, "lib")]
from bti import manifest as v1  # noqa: E402

LOST_FOUND = b"lost+found"
BLOCK = 1 << 20
DIFFS_SHOWN = 30


def mount_options(path):
    """The per-mount options of the mount @path is on, from /proc/self/mountinfo."""
    path = os.path.realpath(path)
    best, options = "", None
    with open("/proc/self/mountinfo") as f:
        for line in f:
            fields = line.split()
            point = fields[4].encode().decode("unicode_escape")
            inside = path == point or path.startswith(point.rstrip("/") + "/")
            if inside and len(point) >= len(best):
                best, options = point, fields[5].split(",")
    return options or []


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def entry(kind, perm, size, mtime, sha256="-", target=None):
    return {"kind": kind, "perm": perm, "size": size if kind in "fl" else 0, "mtime": mtime, "sha256": sha256,
            "target": target}


def of_tree(tree):
    """path (bytes) -> entry, of every path under @tree on its own filesystem."""
    out = {}
    root = os.fsencode(tree)
    dev = os.lstat(root).st_dev
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath == root and LOST_FOUND in dirnames:
            dirnames.remove(LOST_FOUND)
        for name in sorted(dirnames):
            if os.lstat(os.path.join(dirpath, name)).st_dev != dev:
                print("manifest: %s: another filesystem, left out" % os.fsdecode(os.path.join(dirpath, name)),
                      file=sys.stderr)
                dirnames.remove(name)
        for name in dirnames + filenames:
            full = os.path.join(dirpath, name)
            st = os.lstat(full)
            k = v1.kind_of(st.st_mode)
            e = entry(k, st.st_mode & 0o7777, st.st_size, "%d.%09d" % divmod(st.st_mtime_ns, 10**9))
            if k == "f":
                e["sha256"] = file_sha(full)
            if k == "l":
                e["target"] = os.readlink(full)
            out[os.path.relpath(full, root)] = e
    return out


def parse_listing(text):
    """`bcw list -R` -> path (bytes) -> entry without a hash."""
    out = {}
    for line in text.decode().splitlines():
        kind, perm, size, mtime, rest = line.split(" ", 4)
        target = None
        if kind == "l":
            rest, t = rest.rsplit(" -> ", 1)
            target = v1.unesc(t)
        out[v1.unesc(rest)] = entry(kind, int(perm, 8), int(size), mtime, target=target)
    return out


def bcw_run(bcw, args, stdout=subprocess.PIPE):
    return subprocess.run([bcw] + args, stdout=stdout, stderr=subprocess.PIPE, check=False)


def bcw_sha(bcw, opts, source, path):
    """The sha256 of what `bcw cat` gives for @path, read as it comes."""
    h = hashlib.sha256()
    with subprocess.Popen([bcw, "cat", "--no-limit"] + opts + [source, path], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as p:
        for block in iter(lambda: p.stdout.read(BLOCK), b""):
            h.update(block)
        err = p.stderr.read()
    if p.returncode:
        raise RuntimeError("bcw cat %s: exit %d\n%s" % (path, p.returncode, err.decode(errors="replace")))
    return h.hexdigest()


def of_bcw(bcw, source, opts):
    r = bcw_run(bcw, ["list", "-R"] + opts + [source])
    if r.returncode:
        raise RuntimeError("bcw list -R: exit %d\n%s" % (r.returncode, r.stderr.decode(errors="replace")))
    out = without_lost_found(parse_listing(r.stdout))
    for p, e in out.items():
        if e["kind"] == "f":
            e["sha256"] = bcw_sha(bcw, opts, source, v1.esc(p))  # bcw takes \xHH for any byte
    return out


def of_answers(bundle, row):
    """@row's manifest as bcw on Linux read it when the corpus bundle @bundle was made: its recorded answers to
    `list -R` and `export` (docs/contracts/test-images.md, the bundle). For a row the generator cannot describe,
    such as an unclean image, whose files are whatever the kill left."""
    with open(os.path.join(bundle, "bundle.json"), encoding="utf-8") as f:
        answers = json.load(f)["answers"]
    image = re.compile(r"%s(-\d+)?\.img\Z" % re.escape(row))
    found = {}
    for q, a in answers.items():
        who, args, imgs, key = json.loads(q)
        if who == "native" and not key and imgs and all(image.match(i) for i in imgs):
            found[tuple(args)] = a
    listing, export = found.get(("list", "-R", "{imgs}")), found.get(("export", "{imgs}", "{out}"))
    if not listing or not export or listing["returncode"] or export["returncode"]:
        raise RuntimeError("%s: no answers of bcw on Linux to list -R and export of %s" % (bundle, row))
    out = without_lost_found(parse_listing(listing["stdout"].encode("latin-1")))
    for p, e in out.items():
        if e["kind"] == "f":
            if v1.esc(p) not in export["files"]:
                raise RuntimeError("%s: %s was listed but not exported" % (row, v1.esc(p)))
            e["sha256"] = export["files"][v1.esc(p)]
    return out


def differences(want, got):
    """What differs, as test-real.ps1 counts it: every path, kind, mode and symlink target; size and mtime
    of files and symlinks; a file's sha256. A directory's size and mtime are the host's, not compared."""
    diffs = ["missing on Windows: %s" % v1.esc(p) for p in sorted(set(want) - set(got))]
    diffs += ["only on Windows: %s" % v1.esc(p) for p in sorted(set(got) - set(want))]
    for p in sorted(set(want) & set(got)):
        w, g = want[p], got[p]
        fields = ["kind", "perm", "target"] + (["size", "mtime"] if w["kind"] in "fl" else []) + \
            (["sha256"] if w["kind"] == "f" else [])
        diffs += ["%s: %s %r, Windows %r" % (v1.esc(p), f, w[f], g[f]) for f in fields if w[f] != g[f]]
    return diffs


def without_lost_found(m):
    return {p: e for p, e in m.items() if p != LOST_FOUND and not p.startswith(LOST_FOUND + b"/")}


def main(argv):
    if len(argv) == 3 and argv[0] == "compare":
        want, got = (without_lost_found(v1.read_manifest(f)) for f in argv[1:])
        diffs = differences(want, got)
        print("compare: %d paths, %d differences" % (len(want), len(diffs)))
        for d in diffs[:DIFFS_SHOWN]:
            print("  " + d)
        return 1 if diffs else 0
    if len(argv) >= 4 and argv[0] == "--bcw":
        bcw, source, out, opts = argv[1], argv[2], argv[-1], argv[3:-1]
        m = of_bcw(bcw, source, opts)
    elif len(argv) == 4 and argv[0] == "--bundle":
        m, out = of_answers(argv[1], argv[2]), argv[3]
    elif len(argv) == 3 and argv[0] == "--tree":
        m, out = of_tree(argv[1]), argv[2]
    elif len(argv) == 2:
        if "ro" not in mount_options(argv[0]):
            print("manifest: %s is not on a read-only mount; mount it with -o ro (reading a read-write mount "
                  "changes access times), or use --bcw" % argv[0], file=sys.stderr)
            return 2
        m, out = of_tree(argv[0]), argv[1]
    else:
        print(__doc__, file=sys.stderr)
        return 2
    v1.write_manifest(m, out)
    files = sum(e["kind"] == "f" for e in m.values())
    print("manifest: %d paths, %d files, %d bytes in files -> %s"
          % (len(m), files, sum(e["size"] for e in m.values() if e["kind"] == "f"), out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, RuntimeError, ValueError) as e:
        print("manifest: %s" % e, file=sys.stderr)
        sys.exit(1)
