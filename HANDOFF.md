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

---

# HANDOFF: session docs-handoff2 (+ docs-handoff2b), generated docs/unsafe.md, HANDOFF guard, decisions header, run-gated.sh (2026-12-19)

## Goal
Brief docs-handoff2 (owner decisions 2 and 5 of 2026-12-19): a) generated `docs/unsafe.md` checked by verify; b) verify
check that guarded files do not name HANDOFF; c) decisions.md header order; d) run-gated.sh pause check and wrap-up
text; e) records. docs-handoff2 was stopped by the usage watchdog after a); docs-handoff2b ran the gates and committed
b) to e).

## Result: done, gates passed, committed
Worktree `/var/tmp/docs-handoff2/wt`, branch `docs-handoff2` (from main 269617f); main and other branches not moved.
- a) `cargo xtask unsafe-report --write|--check`, `xtask/src/unsafe_doc.rs`, verify check (a note "not checked"
  without `bcachefs-tools/`), `docs/unsafe.md` (60 sites, 50 without a comment), SAFE-6 note, development.md.
- b) `hygiene::baton_guarded` / `baton_lines`, checked in `verify::check_tracked`, tests in `xtask/tests/hygiene.rs`
  and `xtask/tests/verify.rs`; the one hit (os-backend.md history row 2026-12-19) reworded; choice in choices.md.
- c) decisions.md header: new entries at the bottom; the entries down to 2026-12-05 keep their newest-first order.
- d) `scripts/run-gated.sh`: pause check reads up to the second `# HANDOFF:` heading; wrap-up text keeps the newest
  three sections; claude-loop.md the same; decisions.md entry "run-gated.sh reads the newest HANDOFF section to the
  next heading" (owner approval 2026-12-19). Hand test of the awk (docs-handoff2): on the three-section file it read
  only the top section; a pause word after a `---` in the top section is found, one in an older section is not.
  shellcheck v0.10.0 `-S warning`: exit 0 (one SC2015 info at line 120, there before the edit).
- e) this section; canary1 dropped (three sections kept); devlog line.

## Verification (box; `bcachefs-tools/` cloned from the main checkout's clone at 66f0d49 + `scripts/apply-patches.sh`)
- Before the commits of b-d: `source /var/tmp/bcw/env.sh && cargo xtask ci && cargo xtask verify`: both exit 0
  (logs `/var/tmp/docs-handoff2/ci-b2.log`, `verify-b2.log`): "docs/unsafe.md: current (60 sites, 50 without a
  comment)", "floors: 19 floor(s) met by 25 recorded result(s)", "kit harness: self-test 33 of 33 ... passed",
  "verify: ok".
- After the records commit: `cargo xtask verify` exit 0 (see the session's final message);
  `grep -c '^# HANDOFF:' HANDOFF.md` = 3; `git status -s` empty.
- Not run: anything on GitHub, the port tests, devices, a live run of `scripts/run-gated.sh`.

## Commits
ea80db1 (a), 2dc5435 (stop records), e3dc942 (b), 0abc8e5 (c), 9956d44 (d), and this records commit. Uncommitted:
nothing.

## For the owner
- The guard does not cover CONTRIBUTING.md (docs-handoff2's choice; the docs-handoff1 next step listed it, the
  2026-12-19 decision says "the public documents"). CONTRIBUTING.md names HANDOFF nowhere today, so adding it to
  `baton_guarded` would pass; say if you want it.

## Exact next step
Thomas reviews and pushes `docs-handoff2`. Then canary3 (after a `workflow_dispatch` run of the canary).
