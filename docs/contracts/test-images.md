# Test image contract

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** minor (lz4/gzip rows through the corpus writer; manifests committed) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04) · **Status:** draft

How corpus images are made, stored, pinned and compared. PhotoCraft's PSD work is judged against
real Photoshop files and a CPU compositor that acts as the oracle for the GPU path; winbcachefs is
judged against real bcachefs images and the **Linux build of the same engine as the oracle for the
Windows build**.

## Two oracles

1. **Generator truth.** Images are populated from a directory tree produced by a seeded generator,
   so the expected content of every file is known independently of any bcachefs code:
   path, size, sha256, mode, symlink target, xattrs. This catches a bug that the Linux and Windows
   builds share.
2. **Linux oracle.** The same image read by the upstream Linux userspace build (native `bcachefs`
   on the box). The Windows build, run under Wine, must produce identical listings and file
   hashes. This catches port bugs (sync, I/O, endianness of a stub, a compression library) even for
   data the generator cannot describe, such as an unclean image.

A test passes only when the Windows output equals **both**.

## Making images

- Populate with `bcachefs format --source=<dir> …` (verified in `src/commands/format.rs`: "Initialize
  the bcachefs filesystem from this root directory"), so no mount is needed on the box.
- One image per row of the matrix below; sparse files of at most 64 MiB, compressed with zstd for
  storage. Block size and bucket size follow `bcachefs format` defaults unless the row says otherwise.
- Old versions use `bcachefs format --version=<major.minor>` (verified in the help text), for the
  milestones in [on-disk-format](on-disk-format.md).
- The generator, the format commands and the expected-tree manifests live in this repository
  (`scripts/corpus/corpus.py`, since 2026-12-06). Images do **not** (the hygiene gate refuses `*.img`,
  `qcow2` and similar, and any tracked file over 5 MB).

| Row | Variation |
|---|---|
| `v<ver>-plain` | one per milestone version, default options |
| `compress-<lz4\|gzip\|zstd>` | files compressible and not, per algorithm, plus an `incompressible` extent |
| `csum-<crc32c\|crc64\|xxhash>` | checksum options |
| `encrypted` | `--encrypted`, passphrase recorded in the manifest (test-only, never a real secret) |
| `multi-2dev`, `multi-tiers` | two or more member images; targets set |
| `snapshots` | subvolumes and snapshots with divergent content |
| `casefold` | casefolded directory with names that collide on Windows |
| `names` | non-UTF-8 names, reserved Windows names, trailing dots, long names, deep paths |
| `big-dir` | one directory with 100,000 entries |
| `unclean` | image captured mid-write (a copy taken while a writer runs under fault injection) |
| `hostile-*` | truncated, bit-flipped, oversized-count and future-version variants of the rows above |

## The corpus today (2026-12-06)

The corpus repository is still the owner's decision, so for now **the generator and the recipe are
the corpus**: `scripts/corpus/corpus.py` (stdlib Python 3) makes each row's tree from a fixed seed,
writes its manifest (`manifest.tsv`: path, type, permissions, size, mtime, sha256, symlink target;
committed as `scripts/corpus/manifests/<row>.tsv`, and `check` fails if the seed no longer makes it),
and builds the image with the oracle's `format --source` under a work directory outside the
repository (default `/var/tmp/bcw/images/corpus`). Images are rebuilt on every run and never
committed; the seed makes them reproducible. Run it through `scripts/verify.sh 1`, or:

```sh
scripts/corpus/corpus.py check   WORK ORACLE NATIVE_BCW BCW_EXE scorecard/corpus-results.toml [WRITER]
scripts/corpus/corpus.py hostile WORK BCW_EXE scorecard/hostile-results.toml
```

`check` compares `bcw.exe` under Wine with (a) the generator's manifest (every path, type,
permission, symlink target, file size and mtime, every file's sha256 through `export` and a sample
through `cat`) and (b) the Linux oracles: `bcw` built natively on upstream's unchanged
`os/linux_user` (its `list -R` output must be byte-identical, its `cat` hashes equal) and the pure
upstream `bcachefs show-super` (every line above the member list identical). A `compress-*` row
also proves the image holds extents of its algorithm (`bcachefs list -b extents`). Any difference
fails the run.

| Row | Format | What it holds | Expected |
|---|---|---|---|
| `v1.40-plain` | default (1.40) | 11 files of 0 B to 1.5 MiB around block edges, nested dirs, modes 0444-0755, an empty dir, relative, absolute and dangling symlinks, a FIFO | list, data, show-super equal; export writes every file, skips the symlinks and the FIFO, each said |
| `compress-lz4`, `compress-gzip` | `--compression=lz4` / `gzip`, written by the corpus writer | text, zeros, an incompressible file | equal; lz4 (gzip) and incompressible extents present. The pure oracle's `format` panics with these codecs at 11c35f7 (`fs/data/compress.rs:506`, [G6](../gaps.md#g6-image-corpus-and-the-linux-oracle)), so `scripts/corpus/build-writer.sh` builds the pin plus `writer-fix.patch` and `check` takes it as `WRITER`; without one the rows are BLOCKED, never passes. The pure oracle still reads and checks them |
| `compress-zstd` | `--compression=zstd` | the same | equal; zstd and incompressible extents present |
| `names` | default | non-UTF-8 and truncated UTF-8, `<>:"\|?*`, trailing dot and space, `CON`, `nul.txt`, `com1`, `Readme`/`README`, tab, newline, a control byte, 255 bytes, a 40-level path | list shows every name escaped and equal; `cat` by escaped name equal; `export` refuses with exit 7 and writes nothing |

`hostile` copies every built image and truncates it (8 lengths) or flips bits in blocks that hold
data (24 seeded variants of 1, 4 or 32 bits), then runs `list -R` and `export`: each must exit 0
or with one of bcw's error codes, within 120 s.

Results are recorded in `scorecard/corpus-results.toml` and `scorecard/hostile-results.toml`;
their floors are `scorecard/floors.toml`, checked by `cargo xtask verify` (below the floor, or a
floor lowered from the previous commit, fails).

## Codec fixtures

`os/windows_user/testdata/seeded.{lz4,deflate,zst}` (3.3 KiB together, in the patch series) are the
4 KiB seeded input of `os/windows_user/compress_tests.rs` (text, every fourth 256 bytes from a
64-bit LCG, seed `0x5EED`), compressed on Linux by the system's own libraries: an lz4 *block* from
`LZ4_compress_default()` (liblz4 1.10), raw deflate from Python's `zlib.compressobj(6, DEFLATED,
-15)` (zlib 1.3.1), a zstd frame from `ZSTD_compress(level 3)` (libzstd), called through `ctypes`
from a throwaway script (2026-12-06). The test regenerates the input from the seed, so only the
compressed bytes are committed. To remake them, reimplement the generator from the test and call
the same three functions.

## Storing and pinning

- Images and manifests live in a **separate corpus repository** (name to be chosen by the owner;
  PhotoCraft uses `photocraft-corpus`), never in this one. This repository pins it by commit in
  `xtask/src/corpus_pins.rs` (to be written) and verifies every file against a committed
  `xtask/images.sha256`.
- `cargo xtask corpus` fetches into `images/` (gitignored). Tests that need images are behind a
  cargo feature, and with the feature on a missing corpus **fails** with the fetch command; it does
  not skip silently.
- Moving a pin: change the commit, regenerate the manifest, review its diff, re-run, raise floors.

## Floors

`scorecard/floors.toml` (since 2026-12-06) records, per area, how many corpus images must
pass: *list matches*, *every file hash matches*, *refused correctly*. **A floor only goes up.**
CI fails when a floor is not met, and when a floor is lower than on the base branch.

## Reporting

A report states what ran: image names, build (Linux native, Windows under Wine, Windows VM), machine,
upstream SHA, our SHA. Wine results never count toward the WinFsp or device rows (AGENTS.md §1.5).

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: two oracles, image matrix, pinning and floors |
| 2026-12-06 | minor | Codec fixtures: what they are and how they were made |
| 2026-12-06 | minor | The corpus today: generator and manifests in scripts/corpus/, images rebuilt locally, rows, blocked rows, floors |
| 2026-12-06 | minor | lz4/gzip rows through the corpus writer; manifests committed |
