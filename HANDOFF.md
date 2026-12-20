# HANDOFF: session w6-s3 (+ w6-s3b), hostile subvolume images and bcw subvolumes (2026-12-20)

## Goal
Brief w6-s3 / w6-s3b, plan `w6-snapshots` section S3 (D3 = yes): fixture `--damage` ops, the corpus `DAMAGED`
rows, bcw hardening where they need it, `bcw subvolumes <image>` with a golden, records. w6-s3 was stopped by the
usage watchdog with the work uncommitted; w6-s3b finished it. S4 is left for its own session.

## Result: done, gates passed, committed
Worktree `/var/tmp/w6-s3/wt`, branch `w6-s3` (from main f057037); `bcachefs-tools/` cloned from the main checkout's
clone at 66f0d49 + `scripts/apply-patches.sh` (16 patches). Session env: `source /var/tmp/w6-s3/env.sh`.
- `crates/bcw-fixture`: `--damage` ops `dangling-subvol PATH ID`, `subvol-loop PATH`, `drop-subvol PATH`; a damage
  line without `--damage` exits 2. Parser tests, oracle test `damage_ops_break_the_image_as_named`.
- `scripts/corpus/corpus.py`: `DAMAGED` (three copies of `snapshots`, each command's code, message or stdout, the
  same under Wine and on Linux, image unchanged, a failed export writes nothing), counter `damaged_subvol`; the
  fixture rows also check `bcw subvolumes` against `manifests/ROW.subvolumes`; the hostile pass runs `subvolumes`
  too. Tests in `test_hostile.py` (`Damaged`) and `test_checks.py`.
- bcw fix (the damaged rows failed first, under Wine and on Linux): a directory `fs/` cannot read is named
  (`/keep: reading a directory: ...`); unit test `a_directory_that_cannot_be_read_is_named`.
- `bcw subvolumes <image>` (D3): `ID FLAGS CREATION_PARENT FS_PATH_PARENT PATH`, e.g. `2 ro,snapshot 1 1 /snaps/s1`;
  goldens for `snapshots` (6 lines) and `snapshots-deep` (73) blessed in 9d697ab (reason in the commit message).
- Records: hardening.md (review of 2026-12-20), gaps.md G5 and G7 (the upstream readdir limitation), development.md,
  choices.md, floors raised (`passes` 26403, new `damaged_subvol` 3, hostile 640/640).

## Verification (box)
- `BCW_ORACLE=$ORACLE scripts/port-tests.sh fixture`: 11 unit + 4 oracle tests OK.
- `scripts/port-tests.sh bcw` (13 + 2 tests) and `bcw-wine` (13 + 1): OK; bcw-core 21 tests OK.
- `python3 -I -m unittest discover -s scripts/corpus`: 125 tests OK.
- `scripts/verify.sh 1`: exit 0. Corpus: images 20, checks 26403, passes 26403; `dangling-subvol`, `subvol-loop`,
  `drop-subvol` damaged ok (bcw.exe under Wine and bcw on Linux; codes 6/5/0 and messages as in `DAMAGED`, images
  unchanged); hostile 20 rows, 640 variants, 640 clean, 0 crash, 0 hang (now with `subvolumes`).
- `corpus.py hostile /var/tmp/bcw/images/corpus $EXE scorecard/hostile-results.toml --rerun snapshots --rerun
  snapshots-deep`: exit 0, 20 rows, 640 clean, 0 crash, 0 hang; `snapshots` 32/32 and `snapshots-deep` 32/32 clean.
  verify.sh's own `xtask verify` had rebuilt bcw.exe (same code, new bytes), so this run redid every row with the
  final exe; it was stopped once by the 50-minute background limit at `snapshots-deep` variant 21 (all clean so
  far) and resumed from its state file.
- `cargo xtask ci && cargo xtask verify`: exit 0 before each commit.
- Not run: GitHub CI (the `--subset` run now builds the damaged rows, with the fixture it already gets), real
  Windows, devices.

## Commits
f89b240 (fixture damage ops), 0db0cae (bcw names the unreadable directory), 8b15078 (DAMAGED rows), 1dc21b8
(rustfmt only), 0022255 (`bcw subvolumes`), 9d697ab (goldens, hostile `subvolumes`), a2141ba (results, floors,
hardening, gaps, development, choices), and this records commit.
Uncommitted: nothing.

## For the owner
- S4 (plan section S4) is open: stage gate W6, FEAT-5, parity, the `snapshots` contract row (needs the D5
  decisions.md entry). When S4 adds `snapshots` to `BUNDLE_ROWS`, `Bundle` needs a `damaged()` (or the damaged
  rows must be skipped for a bundle): `check_images` runs them wherever `snapshots` is checked.

## Exact next step
Thomas reviews and pushes `w6-s3`. Then W6 S4 (plan section S4), after the D5 entry in decisions.md.

---

# HANDOFF: session w6-s2 (+ w6-s2b), corpus rows snapshots and snapshots-deep (2026-12-20)

## Goal
Brief w6-s2 / w6-s2b, plan `w6-snapshots` section S2 (D2-D8): corpus rows `snapshots` and `snapshots-deep`
(fixture ops, Python visibility model, `fixture=`/`btree_keys=` spec keys, `FIXTURE` argument, `fsck -n` check),
confirm bcw traversal. w6-s2 was stopped by the usage watchdog with the work uncommitted; w6-s2b finished it.

## Result: done, gates passed, committed
Worktree `/var/tmp/w6-s2/wt`, branch `w6-s2` (from main 862b1e5); `bcachefs-tools/` cloned from the main checkout's
clone at 66f0d49 + `scripts/apply-patches.sh` (16 patches).
- `scripts/corpus/trees.py`: `gen_snapshots`, `gen_snapshots_deep` (72 chained ro snapshots), `OPS`, `ops_text`,
  `Model`/`model()`; `corpus.py`: rows, `fixture=`/`btree_keys=`, `check_fsck`, `blocked_rows`, `FIXTURE`,
  `snapshots` in `SUBSET` (D7), `BUNDLE_ROWS` without it (S4 adds it); manifests `snapshots.tsv` (52 paths),
  `snapshots-deep.sha256` (2991 paths); model tests in `test_corpus.py`, ops-file tests in `test_tools.py`.
- `verify.sh 1` builds `crates/bcw-fixture` and passes it; ci.yml `port-corpus` builds it and passes `"" FIXTURE`;
  development.md. The canary passes none (its `snapshots` row is BLOCKED; choices.md).
- bcw: no change needed; `list -R` crosses subvolumes as the model says (`snaps/s2/snaps` empty: s1 hidden).
- Floors raised (images/list/hash/super/unchanged 20, passes 26385, new `snapshot_rows = 2`); gaps.md G6.

## Verification (box)
- `python3 -I -m unittest discover -s scripts/corpus`: 116 tests OK.
- `scripts/port-tests.sh corpus /var/tmp/bcw/images/corpus "$ORACLE" scorecard/corpus-results.toml "$WRITER"
  "$T/release/bcw-fixture"` (bcw.exe under Wine, native bcw, generator, oracle): images 20, checks 26385, passes
  26385, both new rows list/data/show-super/unchanged ok, btree_keys and `fsck -n` included; blocked 0.
- `scripts/verify.sh 1`: exit 0 (same corpus counts; hostile 20 rows, 640 variants, 640 clean, 0 crash, 0 hang).
- By hand on the built images: oracle `fsck -n` exit 0 on both; 6 subvolume keys; deep leaf depth 72.
- shellcheck v0.10.0 `-S warning` on port-tests.sh and verify.sh: exit 0; actionlint ci.yml: exit 0.
- `cargo xtask ci && cargo xtask verify`: exit 0 before each commit.
- Not run: anything on GitHub (the CI port-corpus change is untested there), real Windows, devices.

## Commits
91ff73d (corpus rows, model, tests, manifests), f0b0e04 (verify.sh, port-tests.sh, ci.yml, development.md),
0d6a608 (results, floors, gaps.md G6, choices), and this records commit. Uncommitted: nothing.

## For the owner
- Hostile floors (`hostile_variants`/`hostile_clean` = 576) were left as they are; the run now gives 640. Raising
  them is open for S3.

## Exact next step
Thomas reviews and pushes `w6-s2`. Then W6 S3 (plan section S3): hostile subvolume images, bcw hardening, and the
`subvolumes` listing (D3).

---

# HANDOFF: session w6-s1, crates/bcw-fixture writes subvolume and snapshot images (2026-12-19)

## Goal
Brief w6-s1, plan `w6-snapshots` section S1 (D1 option a approved by the owner 2026-12-19): spike, then the fixture
writer `crates/bcw-fixture`, its tests and CI line, a read-only guard in `crates/bcw`, records.

## Result: done, gates passed, committed
Worktree `/var/tmp/w6-s1/wt`, branch `w6-s1` (from main c3f54d1); `bcachefs-tools/` cloned from the main checkout's
clone at 66f0d49 + `scripts/apply-patches.sh` (16 patches).
- Spike: `create_trans` with SUBVOL|SNAPSHOT[|SNAPSHOT_RO], `rename_trans`, `unlink_trans`, `inode::init_early`,
  `inode::rm`, `inode::peek`/`write` are all `pub` and work in userspace; no `NEED_MANAGER`, no upstream patch.
- `crates/bcw-fixture` (ops: subvol, snapshot [ro], mkdir, touch, rename, unlink; refusals; no unsafe; no new crate);
  `crates/bcw/tests/read_only.rs` (guard; shown to fail on an added `rename_trans` mention); `port-tests.sh fixture`;
  ci.yml `port-native` step with `BCW_ORACLE`; development.md; choices.md (3 lines); decisions.md entry for D1-D8.

## Verification (box)
- `source /var/tmp/bcw/env.sh && cargo xtask ci && cargo xtask verify`: both exit 0 (before each commit).
- `BCW_ORACLE=$ORACLE scripts/port-tests.sh fixture`: clippy clean, 9 unit + 3 image tests pass; again with the
  series' own debug `bcachefs` as oracle (as CI will run it): 3 of 3. `scripts/port-tests.sh bcw`: pass (incl. guard).
- `/var/tmp/bcw/tools/actionlint .github/workflows/ci.yml`: exit 0; shellcheck v0.10.0 on port-tests.sh: exit 0.
- Manual (`/var/tmp/w6-s1/spike/`, tree `T`, `ops.txt` = the plan's `snapshots` row, `mkdir /snaps` first): format
  `--source=T f.img`, `bcw-fixture f.img ops.txt` exit 0, `$ORACLE fsck -n f.img` exit 0, `list -b subvolumes`: 5
  subvolumes, 2 `ro snapshot`; this branch's `bcw list -R f.img` exit 0, 42 entries, into `snaps/s1`, `snaps/s2` and
  `vol/x/nested-snap`; `snaps/s2/snaps` is empty (s1 hidden in s2), as plan section 1.3 predicts. Refusals exit 2:
  `/dev/null`, a directory, a missing file.
- Not run: `cargo deny` (not installed on the box; `crates/bcw-fixture/deny.toml` is bcw's with its comment changed),
  anything on GitHub, Wine (the fixture is Linux only), devices.

## Commits
3e5593b (crate), dbabb45 (guard), 640e9e5 (port-tests.sh, ci.yml), 88a9eef (development.md, choices), a7528d7
(decisions), and this records commit. Uncommitted: nothing.

## For the owner
- `audit.yml` runs `cargo audit`/`cargo deny` for `crates/bcw` only; adding `crates/bcw-fixture` there is open
  (`cargo audit -f crates/bcw-fixture/Cargo.lock` on the box: 1 allowed warning, RUSTSEC-2024-0436, as bcw's lock).

## Exact next step
Thomas reviews and pushes `w6-s1`. Then W6 S2 (plan section S2): `snapshots` and `snapshots-deep` rows in
`scripts/corpus/`, with `FIXTURE` as the new corpus argument.
