# Test image contract

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** minor (codec fixtures) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04) · **Status:** draft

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
  (`scripts/corpus/`, not yet written: TEST-1). Images do **not** (the hygiene gate refuses `*.img`,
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

`scorecard/floors.toml` (to be created with TEST-3) records, per area, how many corpus images must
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
