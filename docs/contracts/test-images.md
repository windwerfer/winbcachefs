# Test image contract

> **Last reviewed:** 2026-12-21 · **Last updated:** 2026-12-24 · **Change:** minor (`hostile` and a torn newest journal entry; before that: a filesystem not shut down after a snapshot; a superblock the open repairs; a link repaired; files without checksums, one of two images, and what is missing past 100 names; the new end of an export and its list; an inode that says something else than its extents; the codec samples made again by a script; damaged files: nothing without a flag, all but the damaged extents with `--rescue`; decision 2026-12-22) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** draft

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
- The generator, the format commands, the fixture and writer builds and the expected-tree manifests live
  in the separate repository **bcachefs-test-images**, pinned by `CORPUS` ([Storing and
  pinning](#storing-and-pinning); in this repository from 2026-12-06 to 2026-12-21). What bcw must make of
  each image (exit codes, messages, goldens) stays here, in `scripts/corpus/`. Images live in no
  repository (the hygiene gate refuses `*.img`, `qcow2` and similar, and any tracked file over 5 MB).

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

## The corpus today (2026-12-21)

**The generator and the recipe are the corpus.** `bti`, the stdlib Python 3 tool of the pinned
bcachefs-test-images checkout, makes each row's tree from a fixed seed, writes its manifest
(`manifest.tsv`, schema v1: path, type, permissions, size, mtime, sha256, symlink target; committed in
that repository as `manifests/<tree>.tsv`, and `check` fails if the seed no longer makes it), and
builds the image with the oracle's `format --source` (`bti build --bcachefs-bin ORACLE`) under a work
directory outside every repository (default `/var/tmp/bcw/images/corpus`), with `WORK/index.json` saying
what it made with which engine. Images are rebuilt on every run and never committed; the seed makes
them reproducible. `scripts/corpus/corpus.py` runs `bti` as a program (of its library it imports only
the manifest reader) and judges bcw. Run it through `scripts/verify.sh 1`, or:

```sh
scripts/corpus/corpus.py check   WORK ORACLE NATIVE_BCW BCW_EXE scorecard/corpus-results.toml [WRITER [FIXTURE]]
scripts/corpus/corpus.py hostile WORK BCW_EXE scorecard/hostile-results.toml
```

`check` builds bti's profile `windi-full` (`--subset`: `windi-subset`) and the damaged rows. A row
bti cannot build for want of an engine is BLOCKED, never a pass.

`check` compares `bcw.exe` under Wine with (a) the generator's manifest (every path, type,
permission, symlink target, file size and mtime, every file's sha256 through `export` and a sample
through `cat`) and (b) the Linux oracles: `bcw` built natively on upstream's unchanged
`os/linux_user` (its `list -R` output must be byte-identical, its `cat` hashes equal) and the pure
upstream `bcachefs show-super` (every line above the member list identical). bti's self-checks of each
image (its `index.json`: a `compress-*` row holds extents of its algorithm in `bcachefs list -b
extents`, `big-dir` its dirent btree nodes, `unclean` its clean bit 0, a fixture row the oracle's
`fsck -n`) count as checks of the row. Any difference fails the run.

| Row | Format | What it holds | Expected |
|---|---|---|---|
| `v1.40-plain` | default (1.40) | 11 files of 0 B to 1.5 MiB around block edges, nested dirs, modes 0444-0755, an empty dir, relative, absolute and dangling symlinks, a FIFO | list, data, show-super equal; export writes every file, skips the symlinks and the FIFO, each said |
| `compress-lz4`, `compress-gzip` | `--compression=lz4` / `gzip`, written by the corpus writer | text, zeros, an incompressible file | equal; lz4 (gzip) and incompressible extents present. The pure oracle's `format` panics with these codecs at 11c35f7 (`fs/data/compress.rs:506`, [G6](../gaps.md#g6-image-corpus-and-the-linux-oracle)), so bcachefs-test-images' `writer/build-writer.sh` builds our pin plus its `writer-fix.patch` and `check` takes it as `WRITER`; without one the rows are BLOCKED, never passes. The pure oracle still reads and checks them |
| `compress-zstd` | `--compression=zstd` | the same | equal; zstd and incompressible extents present |
| `names` | default | non-UTF-8 and truncated UTF-8, `<>:"\|?*`, trailing dot and space, `CON`, `nul.txt`, `com1`, `Readme`/`README`, tab, newline, a control byte, 255 bytes, a 40-level path | list shows every name escaped and equal; `cat` by escaped name equal; `export` refuses with exit 7 and writes nothing |
| `v1.0-empty` … `v1.37-empty` | `--version=` 1.0, 1.1, 1.9, 1.24, 1.33, 1.37, no tree | nothing: upstream's `format` refuses `--version` with `--source` ("populating … upgrades it to the current version"), and no older tools are on the box | opens read-only (root and `lost+found` made in memory, never written); list equal to Linux except `lost+found`'s mtime (the time of each open); show-super equal; image unchanged |
| `unclean` | default, the oracle SIGKILLed 0.4 s into `format --source` of 6000 small files | whatever the kill left: clean bit 0, journal entries | opened as unclean with journal keys overlaid (norecovery), never written; every listed path is one the generator made with its type and mode; list and every exported file equal to bcw on Linux (not to the generator: what was written varies with the kill) |
| `casefold` | `--casefold` | mixed-case and non-ASCII names (`Straße.txt`, `ÉCOLE`, `Ωmega.bin`) | equal; every file also read by its upper- and lower-case name through fs/'s casefolded lookup, Wine and Linux |
| `big-dir` | default | 5000 entries in one directory | equal; the oracle lists them in 2 or more dirent btree nodes (10 at the pin) |
| `multi-2dev` | two 64 MiB member files | the `v1.40-plain` tree | equal; both members given as one argument (`a.img;b.img` under Windows, `a.img:b.img` on Linux); show-super equal member by member; one member alone is refused (exit 4) |
| `encrypted`, `encrypted-zstd`, `encrypted-big-dir` | `--encrypted --no_passphrase`, then the oracle's `set-passphrase` (decision 2026-12-13) | the trees of `v1.40-plain`, `compress-zstd` and `big-dir` | equal, the passphrase on stdin; `chacha20_poly1305` extents present; opens with `--passphrase-file`; typed at a terminal (Wine's console) it is not shown, and a wrong one is asked again; without one, with a wrong one and with a wrong file every command exits 4, and the oracle refuses too; no output holds the passphrase |
| `snapshots`, `snapshots-deep` | default, then `bc-fixture` (FIXTURE, bcachefs-test-images `fixture/`, built against our `bcachefs-tools/`) with the ops of its `lib/bti/trees.py` | subvolumes, rw and ro snapshots with divergent content, a snapshot of a non-root subvolume; `snapshots-deep`: 72 chained ro snapshots | `list -R`, `cat` and `export` equal to `trees.model()` and to bcw on Linux; `bcw subvolumes` equal to `scripts/corpus/expect/ROW.subvolumes`; the oracle's subvolume and snapshot keys present and its `fsck -n` exit 0; image unchanged. Without FIXTURE the rows are BLOCKED, never passes |
| `dangling-subvol`, `subvol-loop`, `drop-subvol` | copies of `snapshots` broken by FIXTURE `--damage` | a subvolume dirent to a missing subvolume; a subvolume reached twice; a dropped snapshot | each command's exit code and message as in `corpus.py`'s `DAMAGED` (a read error, exit 6, naming the directory or the loop; exit 5 for the missing name; the files beside it still read), the same for Wine and Linux; `list -R` and `export` give everything of `snapshots` that is not below that directory, equal to the manifest; image unchanged |

Refusal rows (SAFE-5) are copies of `v1.40-plain` with the superblock changed in every copy and its
crc32c made again (bcachefs-test-images' `lib/bti/superblock.py`); `list -R`, `cat` and `export` must each exit as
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
data (24 seeded variants of 1, 4 or 32 bits, listed by `bti mutate --list`), then runs `list -R`, `export`, `export --rescue --all` and `subvolumes`:
each must exit 0 or with one of bcw's error codes, within 120 s, and an exit 0 must come with the answer the undamaged
image gives (stdout but for `lost+found`'s time, every exported file's sha256). Another answer is a wrong one, counted as
`hostile_wrong`, and fails the run like a crash or a hang. The undamaged image itself must exit 0 (7 for the
exports of `names`), else its row fails and none of its variants run. An error's answer is not compared.
On `unclean` a second answer to exit 0 is right, as `check` wants it of a damaged newest journal entry (below): the one that `bcw` gives of a copy whose newest
flushed entry has a wrong checksum, and only with the note that the last changes were incomplete. It counts as clean and is printed as `clean (torn write)`. If that copy
is not read with exit 0 and the note, there is no second answer.

`check` also makes copies in which `fs/` loses data and reads on, and wants exit 6 and the message whenever
that can change an answer, from `bcw.exe` and bcw on Linux alike (`lost_data` counts the twelve parts):

| Made from | Change | Expected |
|---|---|---|
| `snapshots` | one btree's node checksums, a key in each node (one whose loss changes the answer), its root, or the superblock's mark of lost data (`corpus.py`'s `LOST`) | exit 6 and the btree named; exit 0 and the same answer for `accounting`, which no answer comes from. `export` gives under its own name only what the undamaged image has there, and names the rest (not with the mark: then nothing is missing); with a node checksum wrong no file at all, as each btree is one node here. With a lost key every entry given is one of the undamaged image, or has the same kind, size, time (a file: data) and path in another of its subvolumes or snapshots, whose paths are `expect/snapshots.subvolumes`' |
| `snapshots` | the data of one file; the inode of one; the row's 24 bit flips | exit 6; every file exported is the undamaged image's or named as `not read`, and none is missing without a word; the export names what is missing as it goes and in `bcw-skipped.txt`, and ends with how many files it copied and skipped. A part of a file only with `--rescue` |
| `v1.40-plain`, `compress-zstd` | one file's extents: the first, a middle one, the last, all three; a 1.5 MB file, uncompressed, and one of 600 kB with every extent compressed. Where they are is read from the oracle's `list -b extents` | exit 6, every other file right. `export`: nothing of the file, and `--rescue` named. `export --rescue --all`: `NAME.incomplete`, equal to the undamaged file byte for byte but for zeroes in exactly those extents, and their size said |
| `v1.40-plain` | the superblock's `journal_v2` section ends with a partial entry, in every copy | exit 0 and the message that it was dropped; `show-super`, `list -R` and `export` give what they give of the undamaged image: nothing is lost |
| `big-dir` | the nodes above the leaves of `extents`, `inodes` and `dirents`: their checksum, or a key's size; the checksum, or the magic, so that they cannot be read, of the leaves with names of its large directory, but for the first of them | exit 6, no crash; no file under its own name, none missing without a word: past the 100 that stderr names, `bcw-skipped.txt` must name it |
| `v1.40-plain` | the 1.5 MB file's inode counts 8 sectors too many; the same with its flag that the count is unsure; its size made 1,000,000; checksums made again; each marked as having lost data, the first also not | not marked: exit 0, every file. Marked: exit 6; the file is damaged, `--rescue` gives all of it (up to its size) as `NAME.incomplete`; with the flag it is there under its own name. Every other file right |
| `unclean`, built again if the kill left too few journal entries | made to replay several journal entries, from where the last flush but one says; then one entry with a wrong checksum, or with an invalid key of a btree that no answer comes from | all right: exit 0, the same answer; one replayed, or the invalid key, which the open leaves out: exit 6, and `export` gives no file under its own name; one not replayed: exit 0, the same answer; the newest, or its header alone: exit 0 and a note, as after a power cut, and the state before it: `list -R` lacks exactly the entries whose dirents are in the journal entries left out, and at most as many others differ as those entries have inodes of. `corpus.py` reads both from the bytes of the image and asks no reader; what the files hold is not compared |
| a filesystem formatted here with `--data_checksum=none`, one with `--nocow`, one with neither | one bit in a file's data | exit 0 and every file, the changed one too, as nothing can notice it: the end says "2 files have no checksums", not counting the empty file and the hole; with checksums it says nothing of that |
| a filesystem of two images formatted here, its metadata on both, its data on one each | one image left out | exit 6; no file is called damaged and `--rescue` is not named; the end says that a disk is missing (1 of 2 given) and asks for all image files; every file under its own name is right, none missing without a word |
| nothing | `format` killed while a btree every filesystem has is in the journal alone | exit 0, no message: undamaged |
| a filesystem formatted here, with FIXTURE | not shut down: files, directories and subvolumes made, renamed and deleted, then two snapshots, then FIXTURE is killed. If it had written the inodes' btree node since, `corpus.py` takes the root's count of written sectors back to what it was before, so that these changes are in the journal alone | exit 0; `list -R` (dates too), `export` and `subvolumes` give what bcw on Linux gives of a copy that the oracle's `fsck -y` recovered. Without FIXTURE it is not run |

Results are recorded in `scorecard/corpus-results.toml` and `scorecard/hostile-results.toml`;
their floors are `scorecard/floors.toml`, checked by `cargo xtask verify` (below the floor, or a
floor lowered from the previous commit, fails).

## The bundle

The oracles run on Linux only. `corpus.py bundle WORK ORACLE NATIVE DIR FIXTURE` takes them along: it runs `check`'s
comparisons with bcw on Linux in the place of `bcw.exe`, records every answer it gets, and writes DIR only if
all of them pass. `corpus.py check-bundle DIR EXE RESULTS` runs the same comparisons with `bcw.exe` and the
recorded answers. Rows: bti's profile `windi-bundle` (the CI subset with `snapshots`, `unclean`, `snapshots`' damaged
copies, every refusal row) and the output limit. The image half of DIR is `bti pack`'s; `bundle.json` is ours. Passphrases typed at a
terminal are left out. Not in git: CI hands the bundle from job to job as an artifact.

| File | Holds |
|---|---|
| `<image>.img.gz` | each member image, and each refusal and damaged image as changed, gzipped |
| `<row>.tsv` | the row's manifest |
| `index.json` | `bti pack`'s index: each row's images, flags, base row and self-checks |
| `bundle.json`, `images` | image file name -> sha256 of the unpacked image |
| `bundle.json`, `order` | the rows in bti's list order |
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
drive (decision 2026-12-14, [how it works](../development.md#real-device-tests)) is for speed and TRIM tests; a case
runs there only with `--on nvme1,...`. Its trimmed blocks need not read as zeros: no test may assume zeros.

`scripts/realdev.sh run` formats each case of `realdev.py`'s `DEVICE_ROWS` on real partitions and then
compares `bcw.exe` under Wine, reading the device, exactly as `check` does for an image. The trees are
`dev-bulk` (the plain shapes plus 44 MiB in larger files) and the corpus' own compression trees, made by
`bti gen` (bcachefs-test-images' device rows: trees only, bti never touches a device).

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
-15)` (zlib 1.3.1), a zstd frame from `ZSTD_compress(level 3)` (libzstd), called through `ctypes`.
They are encoded because the tests need what the real libraries made (AGENTS.md 1.8). `scripts/codec-samples.py show`
prints them as plain text, `check` makes them again and compares: the same bytes on 2026-12-22.

## Storing and pinning

Decision 2026-12-21 (amends 2026-12-05):

- The **generator** (trees, rows, image makers, hostile variants, the fixture, the writer's build) and the
  **committed manifests** live in the separate public repository **bcachefs-test-images**
  (`GPL-2.0-only`), which another consumer shares. Images live in no repository: each run builds them.
- `CORPUS` at the root pins it by commit (`sha`, `short`, `date`, `url`, the shape of `UPSTREAM`); `cargo
  xtask verify` fails on a missing or malformed pin. The checkout is `${BCW_CORPUS:-../bcachefs-test-images}`.
  `scripts/corpus-fetch.sh` clones it at the pin where it is missing (CI) and **fails** on a checkout at
  another commit or with changes (`BCW_CORPUS_UNPINNED=1` takes it anyway and says so); nothing skips
  silently.
- The committed manifest (or its sha256) takes the place of an image sha256: an image is right when its
  tree's manifest is the committed one and its reads are right. Image bytes are not reproducible
  (times, UUIDs), so no image hash is pinned.
- What bcw must make of an image stays here: `corpus.py`'s exit codes, messages and reader
  expectations, and the goldens in `scripts/corpus/expect/`.
- Moving a pin: change `CORPUS`, run `scripts/verify.sh 1`, review the manifests' diff in that
  repository, raise floors if counts grew.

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
| 2026-12-21 | major | Generator, manifests, fixture and writer build move to bcachefs-test-images, pinned by `CORPUS`; goldens to `scripts/corpus/expect/`; manifest in place of an image hash (decision 2026-12-21) |
| 2026-12-22 | minor | `hostile` compares every exit 0 with the undamaged image's answer, and that image must be readable; `check`'s copies with lost data (decisions 2026-12-22: "W7 is `yes` when all 640 hostile variants pass on the real PC", point 3, and "W7 also asks that damage never looks like success") |
| 2026-12-22 | minor | The damaged subvolume rows and `check`'s copies with damaged files: `list -R` and `export` give all that can be read, equal to the undamaged image, and name the rest; a journal entry without a header; the summary at the end of an export (decision "2026-12-22: export saves what can be read", and part of the work on W7, decisions 2026-12-22 as above, point 3) |
| 2026-12-22 | minor | `check`'s damaged copies no longer depend on the build: without the newest journal entry the replay is that of the flush before it, a state a power cut leaves; the lost key is one no other set of its node has (same decisions) |
| 2026-12-22 | minor | After a torn journal entry the state is compared, with what the entries left out say themselves; with a lost key an entry in a wrong directory is no longer taken for one of another snapshot, and exported files are looked at too; an export must name what is missing as it goes and in its summary (decisions 2026-12-22 as above) |
| 2026-12-22 | minor | Codec fixtures: `scripts/codec-samples.py` prints them as text and makes the same bytes again (decision 2026-12-22, nothing encoded) |
| 2026-12-22 | minor | Damaged files: `check` wants nothing of them without a flag, and with `--rescue` all but the damaged extents, byte for byte; `hostile` asks `export --rescue` too (decision "2026-12-22: damaged files are copied only on request, in two steps") |
| 2026-12-22 | minor | `lost data` damages keys of `extents` too: no exported file may have other data under its own name (same decision) |
| 2026-12-23 | minor | How an export ends and where its list is (owner, 2026-12-23, `reader-behaviour.md` in bcachefs-shared; it replaces the summary with names of 2026-12-22); `check` compares both, and has a seventh part, `counts` |
| 2026-12-23 | minor | A file under its own name must be the undamaged image's, whatever else is said (owner, 2026-12-23); what the damaged index leaves in doubt is `not verified` and `photo.unverified.jpg`: `lost data`, `check`'s bit flips and `hostile` compare the files of exit 6 too |
| 2026-12-23 | minor | `--rescue` alone gives only what a normal export skips (owner, 2026-12-23): `parts` asks both forms, the other checks `--rescue --all` |
| 2026-12-23 | minor | Same rules (`reader-behaviour.md`), after a second review: files without checksums are said (`unchecked`), without one of two images no file is called damaged (`one-disk`), and past 100 names the list is asked, so that `big-dir` misses no file silently |
| 2026-12-24 | minor | Only a link: how the NVMe drive is plugged in is said in `docs/development.md` now; no promise changed |
| 2026-12-24 | minor | `check` has an eleventh part, `repaired-super`: a superblock that the open repairs is read, exit 0, and the repair is said (AGENTS.md 1.4; no promise changed) |
| 2026-12-24 | minor | `check` has a twelfth part, `unplugged`: a filesystem that was not shut down after snapshots were taken reads as Linux recovers it (AGENTS.md 1.4; no promise changed) |
| 2026-12-24 | minor | `hostile` judges a damaged newest journal entry of `unclean` as `check` does: the state before it, with the note, is right (`docs/gaps.md`, G7; no promise changed) |
