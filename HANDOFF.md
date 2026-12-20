# HANDOFF: session w6-s3, hostile subvolume images (stopped by the usage watchdog) (2026-12-20)

## Goal
Brief w6-s3, plan `w6-snapshots` section S3 (D3 = yes): fixture `--damage` ops, `DAMAGED` table in corpus.py,
bcw hardening where needed, `bcw subvolumes <image>`, records.

## State: stopped mid-step; code uncommitted, untested by the gates
Worktree `/var/tmp/w6-s3/wt`, branch `w6-s3` (from main f057037); `bcachefs-tools/` cloned from the main checkout's
clone at 66f0d49 + `scripts/apply-patches.sh` (16 patches). Session env: `source /var/tmp/w6-s3/env.sh` (own
`CARGO_TARGET_DIR=/var/tmp/w6-s3/target`; `$NATIVE`, `$EXE`, `$FIXTURE` built there: bcw debug, bcw.exe release,
bcw-fixture release).

Uncommitted files (not stashed; continue from them):
- `crates/bcw-fixture/src/ops.rs`: damage ops `dangling-subvol PATH ID`, `subvol-loop PATH`, `drop-subvol PATH`,
  `Op::is_damage()`, `parse(text, damage)`; unit tests added. Not yet run.
- `crates/bcw-fixture/src/main.rs`: `bcw-fixture [--damage] IMAGE OPS`; a damage line without `--damage` exits 2.
  Test lines added, not yet run.
- `crates/bcw-fixture/src/apply.rs`: `subvol_exists`, `subvol_dirent` (dirent::create with DirentTarget::Subvol),
  `dangling_subvol`, `subvol_loop`, `drop_subvol` (delete of the subvolumes key). The release build is OK.
- `crates/bcw-core/src/listing.rs`: `SubvolState`, `Subvol::line()` (format `ID FLAGS CREATION_PARENT FS_PARENT
  PATH`, e.g. `4 ro,snapshot 1 1 /snaps/s1`) and test `subvolume_lines`, for `bcw subvolumes`. Not yet compiled
  or tested; check the escaped-string literals in the test.

## What ran (Linux box, native bcw on copies in /var/tmp/w6-s3/spike, made from the corpus snapshots.img)
All three damage ops apply (fixture exit 0); without `--damage` the fixture exits 2. Native bcw, image unchanged
in every case, no hang:
- dangling (`/keep/ghost` -> subvol 999): `list /keep` 6, `list -R` 6, `cat /keep/k` 0, `cat /keep/ghost` 5,
  `list -R /base` 0. fs/ logs `missing subvolume 999`; bcw prints `reading a directory: ENOENT_bkey_type_mismatch
  ...`, which does **not** name the directory.
- loop (`/vol/x/back` -> subvol 1): `list -R` 6 `vol/x/back: a directory reached twice`; `cat
  /vol/x/back/keep/k` 0.
- drop (`/snaps/s2`, subvol 3): `list /snaps` 6, `list -R` 6, `cat /snaps/s1/keep/k` 0, `cat /snaps/s2/keep/k` 5.
Not run: Wine (bcw.exe is built but was not tried on these images), any gate, the corpus, hostile.

## Exact next step
1. `scripts/port-tests.sh fixture` (with BCW_ORACLE) and `cd crates/bcw-core && cargo test`; fix, then commit the
   fixture damage ops (one commit) after `cargo xtask ci && cargo xtask verify`.
2. corpus.py `DAMAGED` table (base `snapshots`, copy + `bcw-fixture --damage`; commands, codes and regexes as
   above, each regex also naming the directory, e.g. `/keep`), checked natively and under Wine, image unchanged.
   New counter `damaged_subvol`. Run it once before the bcw fix to show the failure, then fix: errors from
   `children()` in `crates/bcw/src/lib.rs` `walk()` say which directory. test_hostile.py tests.
3. `bcw subvolumes`: cli.rs (USAGE, parse, tests), engine.rs (iterate Btree::subvolumes, `subvolume::val`,
   `namei::inum_to_path` into a Printbuf, `as_bytes`), lib.rs; golden = expected output for the snapshots row,
   compared under Wine and natively, blessed with a written reason.
4. Records: hardening.md, gaps.md G7 (readdir limitation), floors (hostile 640, damaged), devlog, HANDOFF.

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
