# Test image contract

> **Last reviewed:** 2026-12-20 · **Last updated:** 2026-12-20 · **Change:** minor (snapshots rows, damaged subvolume rows, bundle; decision 2026-12-20) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** draft

How corpus images are made, stored, pinned and compared. winbcachefs is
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
| `encrypted*` | `--encrypted`, then locked with the test-only passphrase in `corpus.py` (never a real secret) |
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
scripts/corpus/corpus.py check   WORK ORACLE NATIVE_BCW BCW_EXE scorecard/corpus-results.toml [WRITER [FIXTURE]]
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
| `v1.0-empty` … `v1.37-empty` | `--version=` 1.0, 1.1, 1.9, 1.24, 1.33, 1.37, no tree | nothing: upstream's `format` refuses `--version` with `--source` ("populating … upgrades it to the current version"), and no older tools are on the box | opens read-only (root and `lost+found` made in memory, never written); list equal to Linux except `lost+found`'s mtime (the time of each open); show-super equal; image unchanged |
| `unclean` | default, the oracle SIGKILLed 0.4 s into `format --source` of 6000 small files | whatever the kill left: clean bit 0, journal entries | opened as unclean with journal keys overlaid (norecovery), never written; every listed path is one the generator made with its type and mode; list and every exported file equal to bcw on Linux (not to the generator: what was written varies with the kill) |
| `casefold` | `--casefold` | mixed-case and non-ASCII names (`Straße.txt`, `ÉCOLE`, `Ωmega.bin`) | equal; every file also read by its upper- and lower-case name through fs/'s casefolded lookup, Wine and Linux |
| `big-dir` | default | 5000 entries in one directory | equal; the oracle lists them in 2 or more dirent btree nodes (10 at the pin) |
| `multi-2dev` | two 64 MiB member files | the `v1.40-plain` tree | equal; both members given as one argument (`a.img;b.img` under Windows, `a.img:b.img` on Linux); show-super equal member by member; one member alone is refused (exit 4) |
| `encrypted`, `encrypted-zstd`, `encrypted-big-dir` | `--encrypted --no_passphrase`, then the oracle's `set-passphrase` (decision 2026-12-13) | the trees of `v1.40-plain`, `compress-zstd` and `big-dir` | equal, the passphrase on stdin; `chacha20_poly1305` extents present; opens with `--passphrase-file`; typed at a terminal (Wine's console) it is not shown, and a wrong one is asked again; without one, with a wrong one and with a wrong file every command exits 4, and the oracle refuses too; no output holds the passphrase |
| `snapshots`, `snapshots-deep` | default, then `crates/bcw-fixture` (FIXTURE) with the ops of `scripts/corpus/trees.py` | subvolumes, rw and ro snapshots with divergent content, a snapshot of a non-root subvolume; `snapshots-deep`: 72 chained ro snapshots | `list -R`, `cat` and `export` equal to `trees.model()` and to bcw on Linux; `bcw subvolumes` equal to `manifests/ROW.subvolumes`; the oracle's subvolume and snapshot keys present and its `fsck -n` exit 0; image unchanged. Without FIXTURE the rows are BLOCKED, never passes |
| `dangling-subvol`, `subvol-loop`, `drop-subvol` | copies of `snapshots` broken by FIXTURE `--damage` | a subvolume dirent to a missing subvolume; a subvolume reached twice; a dropped snapshot | each command's exit code and message as in `corpus.py`'s `DAMAGED` (a read error, exit 6, naming the directory or the loop; exit 5 for the missing name; the files beside it still read), the same for Wine and Linux; image unchanged; a failed `export` writes nothing |

Refusal rows (SAFE-5) are copies of `v1.40-plain` with the superblock changed in every copy and its
crc32c made again (`scripts/corpus/superblock.py`); `list -R`, `cat` and `export` must each exit as
shown, Wine and Linux alike, and leave the image unchanged:

| Row | Change | Expected |
|---|---|---|
| `future-minor-ok` | version and version_min 1.99 | **read** (exit 0, "Version downgrade required"): a newer minor version is compatible by upstream's rules unless its incompatible version is newer |
| `future-incompat` | version, version_incompat and its allowed value 1.99 | exit 4, "incompatible version" |
| `future-major` | version 2.0 | exit 4, "Unsupported superblock version" |
| `unknown-incompat`, `unknown-incompat-hi` | incompatible feature bit 62, bit 64 | exit 4, "incompatible feature bit 62" / "64" |
| `clean-bit-cleared` | the clean flag cleared on a cleanly written image (its journal is empty, so the btree roots are gone) | exit 6, a read error; before 2026-12-06 this hung (recovery went read-write in memory and the allocator waited forever) |
| `scrypt-huge` | the crypt field's N 2^40, on `encrypted` | exit 4, "scrypt parameters" |

Every row's image files are hashed before and after the reads: any change fails the run (W8,
SAFE-1). Manifests of more than 500 entries are committed as their sha256 (`<row>.sha256`).

`hostile` copies every built image (the first member, for a multi-device row) and truncates it (8 lengths) or flips bits in blocks that hold
data (24 seeded variants of 1, 4 or 32 bits), then runs `list -R` and `export`: each must exit 0
or with one of bcw's error codes, within 120 s.

Results are recorded in `scorecard/corpus-results.toml` and `scorecard/hostile-results.toml`;
their floors are `scorecard/floors.toml`, checked by `cargo xtask verify` (below the floor, or a
floor lowered from the previous commit, fails).

## The bundle

The oracles run on Linux only. `corpus.py bundle WORK ORACLE NATIVE DIR FIXTURE` takes them along: it runs `check`'s
comparisons with bcw on Linux in the place of `bcw.exe`, records every answer it gets, and writes DIR only if
all of them pass. `corpus.py check-bundle DIR EXE RESULTS` runs the same comparisons with `bcw.exe` and the
recorded answers. Rows: the CI subset (with `snapshots`), `unclean`, `snapshots`' damaged copies, every refusal row and the output
limit. Passphrases typed at a
terminal are left out. Not in git: CI hands the bundle from job to job as an artifact.

| File | Holds |
|---|---|
| `<image>.img.gz` | each member image, and each refusal image as changed, gzipped |
| `<row>.tsv` | the row's manifest |
| `bundle.json`, `images` | image file name -> sha256 of the unpacked image |
| `bundle.json`, `answers` | question -> answer. The question is a JSON list: `oracle` or `native`, the arguments (`{imgs}` and `{out}` for paths), the image file names, the passphrase line. The answer: `returncode`, `stdout` and `stderr` (latin-1), `sha` (stdout's sha256), `files` (what `export` wrote: escaped path -> sha256). `stdout` is null for a file that `cat` wrote |

A row fails if an image is not the recorded one, before or after the reads, if its manifest is not the committed one, if a
file is missing, or if a question has no recorded answer. RESULTS says where `bcw.exe` ran. On
`windows-latest` a pass means "reads the test images on GitHub's Windows Server runner": not desktop Windows, not
disks, not a mount.

## Real devices (2026-12-13)

**Safety rule.** Only `scripts/realdev.sh` touches a device. It takes partition *names* (`N`, `nvmeN`), never paths,
resolves them through `testdrive.sh` (in `${BCW_DEVCONTAINER:-../.devcontainer}`, outside the repository), and refuses anything that is not a whitelisted
`/dev/bcachefs-testN` or `/dev/bcw-hot/nvmeN` partition on USB, or a run outside the dev container (`realdev.sh selftest` shows
the refusals). The only writer is the Linux oracle's (for lz4 the corpus writer's) `bcachefs format`,
which **erases** the partition, and for `dev-encrypted` its `set-passphrase`. Never `dd`, `wipefs`, `mkfs` or discard.

The SD card is the correctness drive: every case runs on it, and only its results are recorded. The NVMe
drive (decision 2026-12-14, [how it works](../agents/nvme-testdrive.md)) is for speed and TRIM tests; a case
runs there only with `--on nvme1,...`. Its trimmed blocks need not read as zeros: no test may assume zeros.

`scripts/realdev.sh run` formats each case of `corpus.py`'s `DEVICE_ROWS` on real partitions and then
compares `bcw.exe` under Wine, reading the device, exactly as `check` does for an image. The trees are
`dev-bulk` (the plain shapes plus 44 MiB in larger files) and the corpus' own compression trees.

| Case | Partitions | Proves it is what it says |
|---|---|---|
| `dev-plain` | 4 | |
| `dev-zstd`, `dev-lz4` | 4 | extents of that codec |
| `dev-crc32c`, `dev-crc64`, `dev-xxhash` | 4 | data extents and the metadata option of that type |
| `dev-replicas` (`--replicas=2`) | 2, 3 | btree nodes with durability 2; file data mostly has one copy, as upstream's `format` leaves it on members this big ([G12](../gaps.md#g12-multi-device-tiers-erasure-coding-degraded-reads)) |
| `dev-replicas-small` (and `--fs_size=128M`) | 2, 3 | extents with durability 2 |
| `dev-ec` (`--replicas=2 --erasure_code`) | 2, 3, 4 | extents with a stripe pointer |
| `dev-encrypted-nopass` (`--no_passphrase`: the key is stored in the clear) | 4 | chacha20-poly1305 extents |
| `dev-encrypted` (locked as the `encrypted` rows are) | 4 | chacha20-poly1305 extents; all the checks of the `encrypted` rows, the refusals without a passphrase included |

A multi-device case is also read with each member left out: the listing (which reads symlink
targets) and every file must be right, or refused (exit 6) exactly as bcw on Linux refuses them; with
erasure coding nothing may be refused.

**The device must not change.** After the format, every case records each partition's kernel write
counter (`/sys/dev/block/MAJ:MIN/stat`, sectors written) and the sha256 of its first and last GiB (the
last holds the backup superblock), and both must be the same after every reader is done. The
device is fsynced first, so a write still in the page cache would count, and its cached pages are
dropped, so the reads come from the device (`read_sectors` proves it). `--full-hash` adds the sha256 of
the whole partition. Results: `scorecard/realdev-results.toml`, one table per case. They say nothing
about real Windows (W13).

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

- Images and manifests live in a **separate corpus repository** (name to be chosen by the
  owner), never in this one. This repository pins it by commit in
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
| 2026-12-06 | minor | Old-version, unclean, casefold, big-dir, multi-device and refusal rows; snapshots blocked; images hashed around the reads |
| 2026-12-13 | minor | Real devices: the safety rule, the cases, the unchanged-device evidence (decision 2026-12-13) |
| 2026-12-13 | minor | Passphrase-locked rows, `scrypt-huge`, and `dev-encrypted` with content (decision 2026-12-13) |
| 2026-12-13 | minor | Wording: other projects are no longer named (decision 2026-12-13, the cleanup plan) |
| 2026-12-14 | minor | Real devices: the NVMe test drive, only when named, never recorded (decision 2026-12-14) |
| 2026-12-14 | minor | The bundle: the images with the Linux programs' recorded answers, for a run on Windows (decision 2026-12-14) |
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-20 | minor | `snapshots` and `snapshots-deep` through the fixture writer, the damaged subvolume rows, FIXTURE in `check` and `bundle`, `testdrive.sh` outside the repository (decision 2026-12-20) |
