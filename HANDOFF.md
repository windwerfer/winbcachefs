# HANDOFF: session w6-s4, W6 proof and records, the bundle with snapshots (2026-12-20)

## NEED_MANAGER
1. **D5 contract text (blocks the `snapshots` row of `docs/contracts/test-images.md`).** Decision 2026-12-19 says
   "one later dated entry here will carry the contract text"; there is none yet, and AGENTS.md §5 keeps
   decisions.md for the owner, so both contracts are unchanged. A draft for the entry:
   (a) `test-images.md`: the blocked `snapshots` row becomes `snapshots`, `snapshots-deep` | default format, then
   `crates/bcw-fixture` with `scripts/corpus/trees.py`'s ops | subvolumes, rw and ro snapshots, a snapshot of a
   non-root subvolume; 72 chained ro snapshots | `list -R`, `cat`, `export` equal to `trees.model()` and to bcw on
   Linux; `bcw subvolumes` equal to `manifests/ROW.subvolumes`; the oracle's subvolume and snapshot keys and
   `fsck -n` exit 0; image unchanged; plus the damaged rows `dangling-subvol`, `subvol-loop`, `drop-subvol` with
   the codes and messages of `corpus.py`'s `DAMAGED`. The command lines become `check … [WRITER [FIXTURE]]` and
   `bundle WORK ORACLE NATIVE DIR FIXTURE` (this session), and the bundle's rows include the damaged copies.
   (b) `windows-semantics.md`, row "subvolumes and snapshots": "a subvolume or snapshot appears as a directory at
   its dirent; a snapshot hides the subvolumes nested in its source" (replaces "open question").
   Options: add the entry (then a short session updates both contracts) / leave them. Recommendation: add it.
2. **W6's bar.** D6 says W6 is `done` "on Wine plus Linux evidence, as the other W rows"; the stage-gate rule of
   2026-12-16 (`scorecard/stage-gates.toml`, ROADMAP) says a W row is `done` only on a real Windows PC, and the
   other W rows with Wine evidence (W1, W5, W7, W8) are `partial`. This session set W6 to **`partial`** (gap G10).
   Options: keep `partial` until the real-PC bundle run / flip to `done` now per D6's first words.
   Recommendation: keep `partial`.
3. **`scripts/realdev.sh`** still takes `$ROOT/.devcontainer/testdrive.sh`, gone since 88dd981, so it refuses
   every device (fails closed). It is the device whitelist, so it was not touched: say where it should look
   (e.g. `../.devcontainer`, as `verify.sh` now does). Many docs still name `.devcontainer/…` paths (AGENTS.md,
   decisions.md, test-images.md, real-windows-test.md): reworded only where they were links.

## Goal
Brief w6-s4, plan `w6-snapshots` section S4: fix the three links into `.devcontainer/`, then W6's records:
stage gate W6, FEAT-5, PORT-1-8/TEST-2 notes, scorecard and ROADMAP regenerated, parity, the contract row (if D5
allows), `snapshots` in `BUNDLE_ROWS`, records.

## Result: done but for the contract row (NEED_MANAGER 1); gates passed; committed
Worktree `/var/tmp/w6-s4/wt`, branch `w6-s4` (from main ceed582); `bcachefs-tools/` by `scripts/apply-patches.sh`
(16 patches on 66f0d49).
- The links in CONTRIBUTING.md, README.md, nvme-testdrive.md name `.devcontainer/` in plain text.
- `BUNDLE_ROWS` has `snapshots`; the bundle also packs its three damaged copies (`Bundle.damaged()`);
  `corpus.py bundle` takes FIXTURE, which `port-tests.sh bundle` builds and passes (CI, kit.sh unchanged).
  Bug found by the first check-bundle (558 of 561): `damaged_wanted` compared stdout, which a recorded `cat` does
  not keep; it compares the sha now (regression test `test_a_recorded_cat_keeps_only_its_sha`).
- `verify.sh` ran `.devcontainer/host/test-nvme-testdrive.sh`, gone since 88dd981, so it failed at once: it now
  looks in `$BCW_DEVCONTAINER` (default `../.devcontainer`) and skips them, saying so, when absent (choices.md).
- Scorecard: W6 `missing` → `partial` (G10), FEAT-5 `missing` → `done` (reading; mount: G9), PORT-1-8 and TEST-2
  notes; `docs/scorecard.md`, ROADMAP gate table regenerated; ROADMAP phase 1 line and focus 2, parity FEAT-5,
  gaps G6.

## Verification (box)
- `python3 -I -m unittest discover -s scripts/corpus`: 127 tests OK.
- `scripts/port-tests.sh bundle /var/tmp/w6-s4/corpus "$ORACLE" /var/tmp/w6-s4/bundle`: images 9, checks 561,
  passes 561. `scripts/port-tests.sh check-bundle /var/tmp/w6-s4/bundle RESULTS` (bcw.exe under Wine): 561 of 561,
  `snapshot_rows = 1`, `damaged_subvol = 3`.
- `BCW_DEVCONTAINER=/workspaces/winbcachefs/.devcontainer scripts/verify.sh 1`: exit 0; images 20,
  checks 26403, passes 26403 (damaged rows ok); hostile 20 rows, 640 variants, 640 clean, 0 crash, 0 hang (all redone:
  bcw.exe was rebuilt).
- `source /var/tmp/bcw/env.sh && cargo xtask ci && cargo xtask verify`: exit 0 before each commit.
- Not run: GitHub CI, real Windows, devices, kernel bcachefs.

## Commits
2e5a75c (links), 3393eba (bundle with snapshots), cd9096c (verify.sh and .devcontainer), a34ec98 (W6, FEAT-5
records), and this records commit. Uncommitted: nothing.

## For the owner
- Run the bundle on the real PC (G10): `scripts/port-tests.sh bundle WORK ORACLE DIR` here, then on Windows
  `scripts/port-tests.sh check-bundle DIR RESULTS` in Git Bash (or `scripts/winvm/corpus.sh` for the VM).
  That run is what moves W6 to `done`.
- Once a box with kernel bcachefs exists: one cross-check of the fixture's images against it (decision
  2026-12-19, D1): mount `snapshots.img` read-only and compare its tree with `scripts/corpus/manifests/snapshots.tsv`.

## Exact next step
Thomas answers NEED_MANAGER 1–3 and pushes `w6-s4`. Then, with a D5 entry, a short session writes the two
contract rows; then the real-PC bundle run.

---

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
