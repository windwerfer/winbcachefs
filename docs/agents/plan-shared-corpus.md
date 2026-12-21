# Plan: a shared test-image repository (proposal, 2026-12-21)

**Nothing here is implemented or decided.** This plan extracts winbcachefs's test-image generator into
`windwerfer/bcachefs-test-images` (local checkout `/workspaces/bcachefs/bcachefs-test-images`, empty
today). Its two users are this repository and androidbcachefs (`andi`). Before S3 can start, the owner
signs off the points under [Open questions](#open-questions), and `andi` confirms the Android points.

The two sides are inspected as of: winbcachefs `corpus-plan` at 4c227fa, `scripts/corpus/` and
`crates/bcw-fixture/`; androidbcachefs at e3d6809, `scripts/make-test-image.sh`,
`scripts/tree-manifest.py`, `tools/smoke-walk/src/manifest.rs` and `docs/contracts/test-images.md`
(read-only).

## 1. What exists today

| Piece | Where | What it does | Couples to |
|---|---|---|---|
| `trees.py` (391 lines) | winbcachefs | seeded trees (10 kinds), the snapshot ops and their `Model`, the manifest TSV (write, read, `esc`/`unesc`) | nothing (stdlib) |
| `superblock.py` (137) | winbcachefs | the superblock fields the refusal rows change, crc32c made again | nothing (stdlib) |
| `corpus.py` (1148) | winbcachefs | **two jobs in one file.** (a) Generator: row specs `ROWS`/`DEVICE_ROWS`, `format_cmd`, `lock`, `format_killed`, `build`, the `REFUSALS` image changes, the `DAMAGED` ops lines, hostile `variants`/`mutate`, the image packing of `write_bundle`. (b) Checks: `bcw.exe` under Wine, native `bcw` and the oracle compared, the `Recorder`/`Recorded` answers, the hostile runner, the results TOML | `bcw` exit codes, Wine, `scorecard/` |
| `manifests/` | winbcachefs | 16 `ROW.tsv`, 3 `ROW.sha256` (more than 500 entries), 2 `ROW.subvolumes` (golden output of `bcw subvolumes`) | the generator's seed |
| `build-writer.sh`, `writer-fix.patch` | winbcachefs | the pin plus a two-line fix, used only to *write* lz4/gzip rows ([G6](../gaps.md#g6-image-corpus-and-the-linux-oracle)) | reads `UPSTREAM` |
| `crates/bcw-fixture` (Rust, about 930 lines) | winbcachefs | opens an image file read-write through fs/ and applies an ops file: subvolumes, snapshots, renames, unlinks; `--damage` ops | `path = "../../bcachefs-tools/fs"`, i.e. the *patched* tree after `scripts/apply-patches.sh`; its own `Cargo.lock` |
| `test_*.py` (4 files, 127 tests) | winbcachefs | mixed: generator, checks, hostile runner, and also `realdev.py`, `prepare_nvme.py`, `console.py`, `scripts/real/manifest.py`, `qmp.py`, `pty.py`, `fuzz/seed.py` | both halves |
| `make-test-image.sh` (107) | androidbcachefs | 5 kinds (`smoke`, `compressed`, `encrypted` + `clear-key.img`, `many`, `usb-stick`); SHAKE-256 seeded data; fixed `--uuid` and label; builds its own pinned `bcachefs` | its `apply-patches.sh` |
| `tree-manifest.py` (39), `smoke-walk/src/manifest.rs` | androidbcachefs | the Android manifest (below), written by Python on a host tree and by Rust on the device; `host-smoke.sh` compares them byte for byte | `sha2` crate |

The callers of `scripts/corpus` in this repository, all of which change in S3: `scripts/verify.sh`,
`scripts/port-tests.sh`, `scripts/realdev.sh`, `scripts/real/kit.sh` (copies `trees.py`),
`scripts/winvm/corpus.sh` (copies `corpus.py`, `superblock.py`, `trees.py`, `manifests/`),
`.github/workflows/ci.yml` (jobs `port-corpus` and the fixture job), `canary.yml` (hostile subset), and
comments in `fuzz/fuzz_targets/common.rs`, `crates/bcw/tests/read_only.rs`, `scripts/real/harness/pty.py`.

## 2. The split

The test for each piece: **does it make or describe an image** (it moves), or **does it judge a reader**
(it stays)? An expectation of *bcw* (exit codes, messages, `bcw subvolumes` output, export refusals)
stays here, even when it is about a shared image.

### Moves to `bcachefs-test-images`

- **Tree specs and generators:** all of `trees.py` (kinds, `OPS`, `Model`, `esc`/`unesc`, manifest
  read and write), unchanged byte for byte in S1.
- **Row specs:** the image half of `R()`: `kind`, `fmt`, `fmt_dev`, `devices`, `empty`, `unclean`,
  `locked`, `fixture`, `tree`, plus the *image self-checks* that prove a row is what it says. These are
  `extents`, `btree_keys`, `dirents_min` and the oracle's `fsck -n` on fixture rows, run by `bti build`
  with the caller's `--bcachefs-bin`. Android's `compressed` row gets the zstd-extent check this way.
- **Image makers:** `format_cmd`, `blank`, `lock`, `holds_files`, `format_killed`, `make_image`,
  `build`; the refusal images (`REFUSALS`' base row and change, with `superblock.py`); the damaged
  images (`DAMAGED`'s ops lines); the hostile variants (`variants`, `mutate`) as a deterministic
  `bti mutate`; the image half of the bundle (`.img.gz` files, manifests, image sha256 index) as
  `bti pack`.
- **`crates/bcw-fixture`** → `fixture/` (crate and binary name unchanged in S2; renaming is an open
  question). Also `build-writer.sh` and `writer-fix.patch` → `writer/`, with the pin passed as
  arguments instead of read from `UPSTREAM`.
- **Committed manifests:** `ROW.tsv` and `ROW.sha256`.
- **Unit tests** of everything above. They are carved out of the four `test_*.py`; each test moves
  with the code it tests.
- `LICENSE` (GPL-2.0 text), `README.md`, a short `AGENTS.md` (files only, no devices, no privileges,
  no images in git).

### Stays in winbcachefs

- `corpus.py`'s check half: the Wine and Windows runners, the comparisons with native `bcw` and the
  oracle, `Recorder`/`Recorded` and `bundle.json`'s `answers`, `check-bundle`, the hostile *runner*
  (sharding, state file, crash/hang classes), `Exit`, `DAMAGED`'s expected codes and messages,
  `REFUSALS`' expected codes and messages, the output-limit check, the results TOML.
- Reader expectations per row, now a table keyed by row name: `export` (must it succeed), `aliases`
  (casefold lookups), the `ROW.subvolumes` goldens (moved to `scripts/corpus/expect/`).
- `realdev.py`, `realdev.sh`, `prepare_nvme.py` and `DEVICE_ROWS`' device-only fields (members,
  partitions). Their *trees* (`dev-bulk` etc.) are generator kinds and move.
- `scripts/real/` (kit, PowerShell, harness), `scripts/winvm/`, `scorecard/`, floors, xtask.

## 3. The repository layout

```
bcachefs-test-images/
  LICENSE                      GPL-2.0 (SPDX GPL-2.0-only in each file, as both users)
  README.md                    what it is, the rules, `bti list`, a two-line example per user
  AGENTS.md                    the rules: files only, no device, no sudo, no image in git, stdlib only
  bti                          #!/usr/bin/env python3 entry point (puts lib/ on sys.path; works under `python3 -I`)
  lib/bti/
    cli.py                     argument parsing, subcommands
    rows.py                    ROWS, PROFILES (Python data: no tomllib, so any Python 3.9+)
    trees.py                   from winbcachefs, then the Android kinds (S4) and new kinds (S5)
    manifest.py                schema v1 read/write, the `abfs` projection, `diff`
    superblock.py              from winbcachefs
    build.py                   format, lock, unclean kill, fixture, damage, self-checks
    hostile.py                 variants and mutate (deterministic by seed)
    partition.py               (S5) GPT and MBR disk images, stdlib only
    pack.py                    bundle image half: .img.gz, manifests, index
    matrix.py                  (S4) the four-way table
  manifests/                   ROW.tsv | ROW.sha256 (committed; `bti check-manifests` remakes them)
  fixture/                     the bcw-fixture crate (Cargo.toml, src/, tests/), no Cargo.lock (see S2)
  fixture/build.sh             --tools DIR --target-dir DIR: builds against the caller's bcachefs-tools
  writer/build-writer.sh       --url URL --sha SHA --src DIR --target-dir DIR
  writer/writer-fix.patch
  tests/                       test_trees.py test_manifest.py test_superblock.py test_build.py
                               test_hostile.py test_cli.py (stand-in engines: no format, no device)
  docs/format.md               manifest schema v1, abfs projection, index.json schema
  docs/rows.md                 every row and profile (generated by `bti list --markdown`; a test checks it)
  .github/workflows/ci.yml     unit tests, ruff/pyflakes if wanted, a hygiene check (no *.img, no file > 1 MB)
  .gitignore                   *.img, *.img.gz, out/, target/, fixture/bcachefs-tools
```

Images are never in git. Output goes to a caller-supplied directory only (`--out`, e.g.
`/var/tmp/bcw/images/corpus` or `/var/tmp/abfs/images`); `bti` refuses an `--out` inside its own
checkout and any path under `/dev`, `/host-dev`, `/proc`, `/sys`.

## 4. The CLI

Runtime: bash (only `fixture/build.sh`, `writer/build-writer.sh`) and `python3` stdlib. A Rust toolchain
is needed only for `fixture/build.sh`, i.e. only when a fixture row is requested.

```
bti list [--profile P] [--markdown]          rows and profiles, what each needs (writer, fixture)
bti gen ROW DIR                              tree in DIR/tree, DIR/manifest.tsv (and DIR/ops.txt): no engine
bti check-manifests                          every row's generated manifest equals the committed one: no engine
bti build --out DIR --bcachefs-bin BIN       images of the selected rows, their manifests, DIR/index.json
          [--writer-bin BIN] [--fixture-bin BIN]
          [--profile P]... [--row R]...      default: --profile smoke
          [--reuse] [--no-self-check] [--keep-tree]
bti mutate IMG OUTDIR [--seed S] [--count N] hostile variants of a built image (truncations, bit flips)
bti manifest --format {v1,abfs} FILE         a manifest, or its projection, on stdout
bti diff [--fields LIST] A B                 two manifests compared on their shared (or named) fields
bti pack --out DIR --from DIR [--row R]...   .img.gz, manifests and the image index, for a run elsewhere
bti matrix --truth DIR --reader NAME=DIR...  the four-way table (section 7)
```

- **The engine is passed in, never built or pinned by `bti`.** `--bcachefs-bin` formats and runs the
  self-checks. `--writer-bin` writes rows marked `writer` (lz4, gzip). `--fixture-bin` applies the ops
  of fixture rows and the damage of damaged rows. A requested row whose binary is missing is
  **BLOCKED** (exit 3, the row named, with the build command), never silently skipped or passed. This
  matches `corpus.py`'s behaviour today.
- `--profile` and `--row` add up; refusal, damaged and hostile rows build their base row first.
- Exit codes: 0 done, 1 a row failed to build or its self-check failed, 2 usage, 3 blocked.

### Rows and profiles

Row names are global and unique. The winbcachefs names stay as they are, because scorecard notes,
goldens and the kit cite them. The Android rows get names that do not clash (`encrypted` exists here
with another tree and passphrase). `make-test-image.sh --kind K` maps its kind to the row in its own
wrapper, so `andi` sees no rename.

| Profile | Rows | For |
|---|---|---|
| `smoke` (**default**) | `smoke` | Android's default; one 64 MiB image, no writer, no fixture, seconds to build |
| `android` | `smoke`, `smoke-zstd` (Android `compressed`), `smoke-encrypted` (+ `smoke-encrypted-clear-key.img`, the passphrase file), `smoke-many` (10,000 files), `usb-stick` (256 MiB) | Android today |
| `android-next` | `partition-gpt`, `partition-mbr`, `damaged-dirent`, `symlinks`, plus `snapshots`, `v1.37-empty`, `multi-2dev` | Android's upcoming kinds (S5) |
| `windi-subset` | `SUBSET` of corpus.py (8 rows) + refusal rows | CI `port-corpus` |
| `windi-bundle` | `BUNDLE_ROWS` (9) + refusal rows + damaged rows | `corpus.py bundle` |
| `windi-full` | every `ROWS` row (20) + 7 refusal + 3 damaged | `scripts/verify.sh 1` |
| `old-versions` | `v1.0-empty` … `v1.37-empty` | W1 |
| `compression` | `compress-lz4`, `compress-gzip`, `compress-zstd` (lz4/gzip need `--writer-bin`) | W5 |
| `snapshots` | `snapshots`, `snapshots-deep`, `dangling-subvol`, `subvol-loop`, `drop-subvol` (need `--fixture-bin`) | W6 |
| `refusals` | `future-minor-ok`, `future-incompat`, `future-major`, `unknown-incompat`, `unknown-incompat-hi`, `clean-bit-cleared`, `scrypt-huge` | SAFE-5 |
| `device-trees` | the trees of `DEVICE_ROWS` (`dev-bulk` …), `gen` only | `realdev.py` |

Hostile variants are not a profile: each consumer runs `bti mutate` on what it built, because the
variants are many and each consumer runs them under its own runner. Locked rows write their test-only
passphrase to `OUT/ROW/passphrase`, each row its own: `test-only passphrase` here, `androidbcachefs test
passphrase` for Android. That keeps both sides' harnesses unchanged. With `clear_key=True`, a row also
keeps its image as it was before `set-passphrase`.

### The output

```
OUT/index.json
OUT/ROW/ROW.img | ROW-0.img ROW-1.img     (multi-device: one file per member, as today)
OUT/ROW/manifest.tsv                       schema v1 (equal to manifests/ROW.tsv, or to its sha256)
OUT/ROW/ROW.abfs.manifest                  the abfs projection, for rows it can represent (section 5)
OUT/ROW/ops.txt, OUT/ROW/passphrase, OUT/ROW/ROW-clear-key.img, OUT/ROW/damaged.tsv   where they apply
OUT/ROW/tree/                              only with --keep-tree (Android's usb-stick needs it)
```

The per-row directories are those of `corpus.py` today (`WORK/ROW/ROW.img`, `WORK/ROW/manifest.tsv`),
so the check half of `corpus.py` keeps its paths.

`index.json` (sorted keys, so its bytes are stable):
`{"schema": 1, "bti": {"commit": SHA, "dirty": bool}, "engines": {"bcachefs": {"sha256", "version"},
"writer": …, "fixture": …}, "rows": {ROW: {"profile", "kind", "tree", "format_args", "devices",
"flags": [...], "images": [{"name", "sha256", "bytes"}], "manifest", "manifest_sha256", "base"
(refusal/damaged), "self_checks": {...}}}}`. `version` is the output of `BIN version`. A consumer uses
`images[].sha256` for its "image unchanged by the reads" check (W8) and for the transfer check (Android's
`.img.sha256`). **Image bytes are not reproducible** across builds (format writes times and a random
UUID unless `--uuid` is given): only manifests are, and only manifests are committed.

## 5. The manifest schema

### v1, the canonical form (= `trees.py` today, byte for byte)

One header line, then one line per entry, tab-separated:

```
# path\tkind\tperm\tsize\tmtime\tsha256\ttarget (bytes as \xHH)
```

| Field | Rule |
|---|---|
| `path` | relative to the root, no leading `/`; raw bytes escaped by `esc()`: bytes 0x21–0x7e stay, except `\` (0x5c); every other byte, the space included, is `\xHH` |
| order | sorted by the **raw path bytes** (memcmp order), not by the escaped text |
| `kind` | `d`, `f`, `l`, `p` (FIFO), `c`, `b`, `s` |
| `perm` | `mode & 0o7777`, 4 octal digits |
| `size` | file: bytes; symlink: target length; directory and special: `0` |
| `mtime` | `SECONDS.NNNNNNNNN` as the generator set it, or `-` where no reader can know it (rows judged against a reader, not the generator) |
| `sha256` | files only, lowercase hex; else `-` |
| `target` | symlinks only, escaped as `path`; else `-` |
| left out | the root itself; the root's `lost+found` (every image has one, made by `format`) |

Normalization rules, all already true of the committed manifests:

1. A tree is generated with every mode and mtime set from the seed, and directories are touched last,
   deepest first, so host and umask do not change a manifest.
2. A directory's size is never recorded (it is the host filesystem's).
3. A fixture row's manifest is `trees.model()` after its ops: what a reader sees from the root, with a
   snapshot hiding the subvolumes nested in its source.
4. More than 500 entries: committed as `ROW.sha256` (the manifest's sha256 and a newline); `bti gen`
   writes the full manifest.
5. A reader-side manifest made from what a program printed (`bcw list -R`, an export) uses the same
   writer, so two manifests are compared with `bti diff`, not by eye.

v1 is frozen as it is. Changing even the header line would change every committed manifest and
`.sha256`, and the kit's PowerShell parser. A v2, if ever needed, gets a new header and `bti manifest
--format v1` keeps writing v1.

### The `abfs` projection (Android's format, unchanged)

`bti manifest --format abfs` writes exactly what `scripts/tree-manifest.py` and
`smoke-walk/src/manifest.rs` write. Android needs no new dependency, and `smoke-walk` stays the reader
side:

```
type \t size \t sha256 \t relpath \t symlink_target \n        sorted by raw relpath bytes
d    -       -                    path   -
f    <bytes> <sha256 of content>  path   -
l    <len>   <sha256 of target>   path   <target>
```

Mapping from v1: `kind` → `type`; directory `size` and `sha256` → `-`; symlink `sha256` =
sha256(target bytes), computed by the projection (v1 has `-` there); `path` and `target` written as raw
bytes (unescaped); `perm` and `mtime` dropped. The projection **adds `d - - lost+found -`** in its
sorted place, because Android's tree has `lost+found` in it and `smoke-walk` lists the image's
`lost+found`.

What the projection cannot carry, and what it does then:
- A path or target holding `\t` or `\n` (the `names` row has `tab\tname` and `nl\nname`): the line
  would be ambiguous. `bti manifest --format abfs` exits 1 naming the row, and `bti build` writes no
  `ROW.abfs.manifest` for it (`index.json` says why). Unusual names that are not `\t`/`\n` (non-UTF-8,
  `\`, control bytes, 255 bytes) are carried as raw bytes, as Android wants.
- Kinds other than `d`, `f`, `l` (the FIFO of `v1.40-plain`): `tree-manifest.py` refuses them today.
  Proposal: the projection writes `p - - path -` and `smoke-walk` does the same (open question A2).

Compatibility check (S4 gate): for every Android kind, `bti manifest --format abfs` of the generated
manifest is **byte-identical** to `tree-manifest.py` run on the tree that `make-test-image.sh`'s embedded
Python writes. The Android kinds' file bytes stay SHAKE-256 of the same seeds. The shared generator
only *adds* modes and mtimes, which the projection drops.

`bti diff --fields type,size,sha256,path,target A B` compares a v1 and an abfs manifest on their
shared fields, so an Android reader's output can be checked against v1 truth and the reverse.

## 6. The image kinds Android needs next (S5)

| Row | How it is made (files only, stdlib, no root) | What it describes |
|---|---|---|
| `partition-gpt`, `partition-mbr` | `partition.py` writes a protective MBR + GPT header, entries and backup (CRC32 via `zlib.crc32`), or a classic MBR. Partition 1 is a stub with a valid NTFS boot sector signature (`NTFS    ` OEM ID; exFAT `EXFAT   ` for the MBR image); partition 2 is a `smoke` image copied in at a 1 MiB-aligned offset. No `mkntfs`/`mkfs.exfat`: a signature is enough for detection, and nothing reads that partition | `partitions.json`: index, type GUID/ID, start, length, what is in it. The bcachefs partition's manifest is `smoke`'s |
| `damaged-dirent` | the `smoke` tree plus a directory `mixed/` of healthy files; `bcw-fixture --damage` with a new op `dangling-dirent /mixed/ghost 999999`: a dirent to an inode that does not exist | `damaged.tsv`: the damaged path(s) and the healthy paths in the same directory. Whether a reader shows the healthy entries or refuses the directory is the *consumer's* expectation (bcw refuses the whole directory today, [G7](../gaps.md#g7-hostile-images)) |
| `symlinks` | tree kind: link to a directory; relative in-root (`a/b -> ../c`); escaping the root (`../../../etc/passwd`); absolute; dangling; a self-loop; a two-link loop; a chain of 41 links (over Linux's 40); a 4095-byte target | v1 and abfs manifests with every target. `format --source` copies links without following them (already true of `links/` in `v1.40-plain`) |
| older versions, snapshots, multi-device | already rows (`v1.0-empty` … `v1.37-empty`, `snapshots*`, `multi-2dev`) | as today. Populated old-version images are a separate question (Q5) |

## 7. The four-way differential hook

The four builds are old upstream × new upstream, each on Linux and on the platform (Windows, Android),
for a read-only rebase. The shared corpus supplies the parts that are the same everywhere: the images,
generator truth, the manifest writer, the diff and the table.

1. **Two image sets.** `bti build --bcachefs-bin OLD --out A` and `--bcachefs-bin NEW --out B` (the
   writer and fixture built from each pin as well). `index.json` records which engine made what, so the
   sets cannot be mixed up.
2. **Four readers** read both sets: Linux-old, Linux-new (here: native `bcw` at each pin), platform-old,
   platform-new (`bcw.exe` under Wine or on Windows; `smoke-walk` on host or tablet). Each consumer
   writes, per row, a v1 manifest of what it read (or an abfs manifest) and an `outcome.json`:
   `{"class": "ok"|"refused"|"crash"|"hang", "code": N}`.
3. **`bti matrix --truth A --truth B --reader linux-old=DIR …`** prints one table per image set, row ×
   reader. A cell is `=` (equal to generator truth), `≠ N` (paths differing) or the outcome class.
   **Required** cells fail the run (exit 1): every reader equal to truth on the set its own pin or an
   older one built; a new reader equal to the old one on old images (backward compatibility); no
   `crash`/`hang` anywhere. **Informative** cells only print: an old reader on a newer pin's images may
   refuse cleanly (a newer on-disk version). For refusal and hostile rows the classes are compared, old
   against new: a new `crash`, or a healthy row now refused, fails; a refusal row now read is flagged
   for review.
4. Byte-identical images are **not** expected (times, UUIDs, allocation). Only the manifests are
   compared.

This is RO only. The write-side four-way of [future_ideas_testing_rw.md](../future_ideas_testing_rw.md)
is not planned. Doing it for winbcachefs is the upstream-rebase session's work (`upstream-update.md`), not
part of S1–S5.

## 8. Pinning and consumption

**Recommendation: a pin file plus a sibling checkout, not a submodule.**

- `CORPUS` at the repository root, the same shape as `UPSTREAM`:
  `sha=…`, `short=…`, `date=…`, `url=https://github.com/windwerfer/bcachefs-test-images.git`.
  `scripts/lib.sh` reads it as it reads `UPSTREAM` (a `corpus_field`).
- The checkout: `${BCW_CORPUS:-../bcachefs-test-images}`. A new `scripts/corpus-fetch.sh` clones it if
  missing and checks out the pinned SHA, in the style of `build-writer.sh`. It refuses a checkout that is
  dirty or at another commit, unless `BCW_CORPUS_UNPINNED=1`. Pinned is the default; the unpinned mode
  is for a session that works on both repositories at once. `scripts/verify.sh 1` prints the corpus SHA
  in its report, as it prints the upstream SHA (test-images, Reporting).
- CI: `actions/checkout` of `windwerfer/bcachefs-test-images` at the SHA from `CORPUS` into
  `bcachefs-test-images/`, with `BCW_CORPUS` set to it. This needs a public repository, or a token
  secret: NEED_MANAGER Q2.
- `cargo xtask verify` checks that `CORPUS` exists and is well-formed (a 40-hex sha, a url).
- Moving the pin: change `CORPUS`, run `scripts/verify.sh 1`, review the manifests' diff, raise floors
  if counts grew. The same steps as test-images "Moving a pin".
- androidbcachefs does the same with its own pin file and `${ABFS_CORPUS:-../bcachefs-test-images}` (its
  choice).

Why not a submodule: every git worktree would need its own `git submodule update` (sessions here work in
worktrees under `/var/tmp`); the hygiene and identity gates would see a gitlink; a submodule bump is a
less readable diff than a pin file; and `UPSTREAM` already sets the pattern. Why not vendoring: then two
copies drift, which is the problem this plan exists to remove.

The **bundle** stays this repository's format. `bti pack` writes the image half, and `corpus.py bundle`
adds `answers`. The kit and `winvm/corpus.sh` copy `trees.py` (and with it `manifest.py`) from the pinned
checkout instead of `scripts/corpus/`.

## 9. Sessions

Each session is one brief and one commit series, with gates green at the end. S1 and S2 commit only in
`bcachefs-test-images` (on a branch; the owner pushes). S3 commits only here. S4 and S5 mostly there,
with S4's Android-side switch left to `andi`.

### S1: bootstrap, no engine
- Copy `trees.py`, `superblock.py`, `manifests/*.tsv|*.sha256`, `variants`/`mutate`; write `rows.py`
  (the image half of `ROWS`, `REFUSALS`' changes, `DAMAGED`'s ops lines, the profiles that need no
  engine), `manifest.py` (v1 moved from `trees.py`, `diff`), the CLI's `list`, `gen`,
  `check-manifests`, `mutate`, `manifest --format v1`; carve the matching unit tests; `LICENSE`,
  `README.md`, `AGENTS.md`, `docs/format.md`, CI (unit tests and hygiene).
- Record the source as a commit message line, not as history: "from winbcachefs 4c227fa
  scripts/corpus/ and crates/bcw-fixture/". The history stays in winbcachefs.
- **Gate:** `python3 -I -m unittest discover tests` passes; `bti check-manifests` exit 0; for every row,
  `diff -r` of `corpus.py gen ROW` (here) and `bti gen ROW` trees and manifests is empty;
  `bti mutate` yields the same variant list as `corpus.py`'s `variants` for one image and seed.

### S2: build, fixture, writer, profiles
- `build.py` (format, lock, unclean kill with retries, fixture ops, damage, self-checks with
  `--bcachefs-bin`), `bti build` with `--writer-bin`/`--fixture-bin` and BLOCKED, `index.json`,
  `bti pack`; `fixture/` with `fixture/build.sh --tools DIR` (symlinks `fixture/bcachefs-tools` →
  DIR, seeds the lock from `DIR/Cargo.lock`, builds `--locked`); `writer/` with the pin as arguments.
- **Gate (box):** `fixture/build.sh --tools …/winbcachefs/bcachefs-tools` builds and its oracle test
  passes (`BCW_ORACLE`); `bti build --profile windi-full --bcachefs-bin ORACLE --writer-bin WRITER
  --fixture-bin FIXTURE --out /var/tmp/bti/full` exits 0 with 20 + 7 + 3 rows; then this repository's
  unchanged `corpus.py bundle WORK …` with WORK = that output (bundle reuses the images it finds) passes
  every check, as it does on images it builds itself (proves the images are equivalent). Also: the fixture builds against
  androidbcachefs's `bcachefs-tools` (read-only on that tree: `CARGO_TARGET_DIR` under `/var/tmp`).

### S3: winbcachefs switches over (needs Q1–Q3 answered)
- `CORPUS`, `scripts/corpus-fetch.sh`, `corpus_field`; `corpus.py` keeps only the check half and calls
  `bti build`/`bti pack` (subprocess, through the CLI and `index.json`, no Python import of `bti`
  internals except `manifest.py` for reading manifests); reader expectations as a table here; goldens
  to `scripts/corpus/expect/`; delete the moved files (`trees.py`, `superblock.py`, `manifests/*.tsv|
  *.sha256`, `build-writer.sh`, `writer-fix.patch`, `crates/bcw-fixture/`); update `verify.sh`,
  `port-tests.sh`, `realdev.sh`, `kit.sh`, `winvm/corpus.sh`, `ci.yml`, `canary.yml`, the comments in
  `fuzz/`, `crates/bcw/tests/`, `scripts/real/harness/`; `xtask verify` checks `CORPUS`.
- Docs: `docs/contracts/test-images.md` ("Making images", "The corpus today", "Storing and pinning"),
  `docs/development.md`, `docs/gaps.md` G6, `scorecard/read.toml` notes. A contract change needs a
  dated `decisions.md` entry from the owner first.
- **Gate:** `cargo xtask ci`, `cargo xtask verify`, `scorecard --check`, `roadmap --check`;
  `scripts/verify.sh 1` with **every count in `corpus-results.toml` and `hostile-results.toml` equal to
  before** (floors only go up); `corpus.py bundle` + `check-bundle` under Wine 561 of 561; the kit
  self-test 33 of 33 (Wine). Real Windows is not needed: nothing in `bcw.exe` changes.

### S4: Android rows, the abfs projection, the four-way table
- Android kinds in `trees.py` (SHAKE-256 data as today), rows `smoke` … `usb-stick`, profiles `smoke`
  (default) and `android`, `clear_key`, per-row passphrase, `--keep-tree`; `manifest --format abfs`;
  `bti diff`, `bti matrix` with stand-in reader directories in its tests.
- **Gate:** the byte-identical abfs check of section 5 for all five kinds; `bti build` (default
  profile) under 30 s on the box, measured and recorded; unit tests. Then `andi` switches
  `make-test-image.sh` to a wrapper in its own session; `host-smoke.sh` passes there.

### S5: the new kinds
- `symlinks`, `damaged-dirent` (new fixture op `dangling-dirent`, with a fixture unit test),
  `partition-gpt`, `partition-mbr` (`partition.py`, its tables checked by a stdlib parser in the tests,
  and on the box by `sfdisk --dump FILE` / `sgdisk -v FILE` on the image file, which only read a file);
  profile `android-next`.
- **Gate:** unit tests; `bti build --profile android-next` exit 0; native `bcw` on Linux reads
  `symlinks` equal to its manifest. winbcachefs adopts any of these rows in a session of its own (each
  new row raises a floor).

## Open questions

Owner (`NEED_MANAGER` before S3; S1 and S2 can run before them):

- **Q1. Contract change.** `test-images.md` "Storing and pinning" foresees images in a corpus
  repository, pinned through `xtask/src/corpus_pins.rs` and `xtask/images.sha256`, fetched into
  `images/`. This plan stores the *generator* there and rebuilds images; it pins through `CORPUS` and
  checks manifests, not image hashes. That needs a dated `decisions.md` entry that amends the
  2026-12-05 decision ("images live in a separate corpus repository pinned by commit with a sha256
  manifest"). Recommendation: adopt it; the manifest sha256 takes the place of the image sha256.
- **Q2. CI access.** Is `windwerfer/bcachefs-test-images` public? If not, CI needs a read token as a
  repository secret (AGENTS.md §5). Recommendation: public, GPL-2.0.
- **Q3. Naming the other project.** Since the 2026-12-13 cleanup, this repository's documents leave the
  owner's other projects unnamed. This brief names androidbcachefs, so this plan and the two testing
  notes do. Options: keep it in `docs/agents/` and `docs/future_ideas_testing_*.md` only (recommended),
  or replace it with "the Android port". The contracts would say "another consumer".
- **Q4. Licence and ownership** of the new repository: GPL-2.0-only (both users are). Who reviews a
  change there that only one user needs?
- **Q5. Populated old-version images.** `format --version` refuses `--source`, so W1's rows are empty.
  Could `bcw-fixture` fill an old-version image without upgrading it? This needs research in fs/ first;
  it is not part of S1–S5.
- **Q6. Fixture against pure upstream.** `bcw-fixture` builds against the *patched* tree today (patches
  0001–0005 touch `linux_user`, percpu, journal read, sb-io). Building against androidbcachefs's
  patched tree or pure upstream is unproven (S2 gate). If it fails, each consumer builds the fixture from
  its own tree, and the shared repo only documents the requirement.
- **Q7. Names.** Keep `bcw-fixture` as the crate name (no churn), or rename it `bti-fixture` in S2?

androidbcachefs (`andi`) to confirm:

- **A1.** Row names `smoke`, `smoke-zstd`, `smoke-encrypted`, `smoke-many`, `usb-stick`, with
  `make-test-image.sh --kind` mapping its kinds to them; output `OUT/ROW/ROW.img` plus
  `ROW.abfs.manifest` (or keep `KIND.manifest`, `KIND.img.sha256`, `passphrase`, `clear-key.img` names
  through the wrapper).
- **A2.** FIFOs and other special files: should `smoke-walk` emit `p - - path -`, or should rows with
  them stay out of Android's profiles?
- **A3.** Names with `\t`/`\n`: the abfs projection refuses such rows (only `names` today). Acceptable,
  or would Android rather escape those two bytes in its format?
- **A4.** `lost+found` added by the projection: matches what `smoke-walk` lists today?
- **A5.** The fixed `--uuid` and `--fs_label` of Android's images: does anything depend on them
  (`bti build` can pass a row's own)?
- **A6.** The Python floor: `bti` needs Python 3.9+ (no `tomllib`). Fine for the Android box and its CI?
- **A7.** Partition stubs: is an NTFS/exFAT *boot-sector signature* (no real filesystem) enough for
  Android's detection and error-reporting tests, or does a test read files from that partition?
