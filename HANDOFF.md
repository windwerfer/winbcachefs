# HANDOFF: session corpus-plan, shared test-image repository planned; testing notes split (2026-12-21)

## Goal
Brief corpus-plan: (1) `docs/agents/plan-shared-corpus.md`, the plan to move the test-image generator to
`bcachefs-test-images` for winbcachefs and androidbcachefs (`andi`); (2) split `docs/future_ideas_testing.md`
into `_ro.md` and `_rw.md`. Plan and docs only: no code, script, patch or `bcachefs-test-images` change.

## Result: done, gates passed, committed
- `docs/agents/plan-shared-corpus.md`: the split (what makes an image moves; what judges a reader stays), the
  repository layout, the `bti` CLI (`--bcachefs-bin`, `--writer-bin`, `--fixture-bin`; BLOCKED, not skipped),
  rows and profiles for both users (`smoke` default), `index.json`, manifest schema v1 (= `trees.py` today,
  frozen) and the byte-exact projection to Android's TSV, Android's next kinds (GPT/MBR, `damaged-dirent`,
  `symlinks`), the four-way table, pinning by a `CORPUS` file + `${BCW_CORPUS:-../bcachefs-test-images}`
  (not a submodule), sessions S1-S5 with gates, open questions Q1-Q7 (owner) and A1-A7 (`andi`).
- `docs/future_ideas_testing_ro.md` (raw `\\.\` paths open read-only for W13; reserved names refused by
  `export`, exit 7) and `docs/future_ideas_testing_rw.md` (marked not planned, SAFE-1 / G14);
  `docs/future_ideas_testing.md` removed (nothing linked to it).
- Inspected read-only: androidbcachefs at e3d6809 (`make-test-image.sh`, `tree-manifest.py`,
  `smoke-walk/src/manifest.rs`, its test-images contract). `bcachefs-test-images` is empty (no commit).

## NEED_MANAGER
Before S3 (S1 and S2 work only in `bcachefs-test-images` and could start once the owner opens it for them):
1. Q1: amend the 2026-12-05 decision and `test-images.md` "Storing and pinning": generator + manifests in the
   corpus repository and a `CORPUS` pin, instead of stored images and `xtask/images.sha256`. Recommended: yes.
2. Q2: is `windwerfer/bcachefs-test-images` public (CI checkout without a secret)? Recommended: public, GPL-2.0.
3. Q3: this plan names androidbcachefs (the brief asked for it), against the 2026-12-13 practice of leaving
   other projects unnamed. Recommended: allowed in `docs/agents/` and the testing notes only.
4. May S1 commit in `/workspaces/bcachefs/bcachefs-test-images` (branch, no push)?
Q4-Q7 and A1-A7 (for `andi`): the plan's "Open questions".

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh` (16 patches on 66f0d49), then `cargo clean -p xtask &&
cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && cargo xtask roadmap --check`: all exit 0
(verify: kit harness self-test 33 of 33). Nothing ran on Windows or a device; no image was built.

## Commits
54fab2c (plan, notes split) and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `corpus-plan`, answers the NEED_MANAGER points, and passes A1-A7 to `andi`. Then session S1 of
the plan (bootstrap `bcachefs-test-images`, no engine).

---

# HANDOFF: session docs-readmes, READMEs and dev docs brought up to date (2026-12-21)

## Goal
Brief docs-readmes: (1) the test state in `README.md`, `docs/contracts/README.md`, `scripts/real/README.txt`;
(2) current-state docs that still put `.devcontainer/` in the repo (moved out in 88dd981). Docs only.

## Result: done, gates passed, committed
- `README.md`: status now 20 test images (`scripts/verify.sh 1`) plus the real-PC run of 2026-12-21 at ff671ea
  (self-test 33/33, bundle 9 images 561/561, linked to `docs/real-windows-results.md`); FEAT-5 row added;
  "snapshots and subvolumes" and "`\\.\` paths are refused" dropped from "Not there yet" (W13 linked);
  real-PC hash evidence in "Is it safe"; the `windows-latest` jobs "have no result yet" instead of "nothing has
  passed on Windows"; dev container at `${BCW_DEVCONTAINER:-../.devcontainer}`.
- `docs/contracts/README.md` (index, no contract changed; status line and history row): enforcement column of
  test-images (20 rows, the bundle, floors) and windows-semantics (manifests, `bcw subvolumes` goldens).
- `scripts/real/README.txt`: the self-test's expected `RESULT: PASS (33 checks)`.
- `.devcontainer/` paths: AGENTS.md (§1.1), CONTRIBUTING.md, docs/development.md, docs/real-windows-test.md,
  docs/agents/nvme-testdrive.md, docs/agents/layout.md (tree), docs/agents/choices.md (the w6-s4 line now says
  w6-s5 moved realdev.sh). History records untouched.

## Open
- `docs/contracts/windows-semantics.md` "Tests" still says the `names`, `casefold`, `big-dir` images do not exist
  yet; they do. A contract, so it needs a dated decisions.md entry: left for the owner.

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh`, then `cargo clean -p xtask && cargo xtask ci &&
cargo xtask verify && cargo xtask scorecard --check && cargo xtask roadmap --check`: all exit 0 (verify: kit harness self-test 33 of 33).
Nothing ran on Windows or a device.

## Commits
See `git log docs-readmes`: one docs commit and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `docs-readmes`.

---

# HANDOFF: session w6-s6, the 2026-12-21 real-Windows run recorded; W6 and W8 done (2026-12-21)

## Goal
Brief w6-s6: record the owner's real Windows 11 Pro run of `bcw.exe` at ff671ea (LENOVO 20JTS0CV01, build 26100):
`test-real.ps1 -SelfTest` and `corpus.py check-bundle`; W6 and W8 to `done`; real-PC evidence on W1/W5/W7/W12;
G10. Records only, no code.

## Result: done, gates passed, committed
- `docs/real-windows-results.md`: section "2026-12-21, kit ff671ea" (self-test 33 of 33 per row, 0 manifest
  differences; check-bundle 561 of 561 on 9 images, every counter); "What was not covered" rewritten.
- `scorecard/stage-gates.toml`: W6 `done` (gap G10 dropped; D1 kernel cross-check named as follow-up), W8 `done`;
  W1, W5, W7, W12 stay `partial` with the new evidence (W12: `multi-2dev` has no replicas, so replicas=2 with all
  members is still open). `docs/scorecard.md` and ROADMAP's table regenerated; ROADMAP's stage line, phase rows,
  focus item 2 and progress log updated.
- `docs/gaps.md`: G6's W6 line (open: D1 only), G10 real-PC bullet and its new "Missing" list. G10 stays open.
- The kit SHA-256 (`789bbf08…40f1`) is quoted from the brief; the report file itself does not print it.

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh` (16 patches on 66f0d49, needed by verify's kit harness),
then `cargo clean -p xtask && cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check &&
cargo xtask roadmap --check`: all exit 0. Nothing new ran on Windows or a device in this session; the inputs were
`/home/vscode/rw-results-2026-12-21/{selftest-report,check-bundle}.txt` (owner's run).

## Commits
ea7c857 (results, scorecard, gaps, ROADMAP) and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `w6-s6`. Next real-PC work (G10): the NVMe 4K test with replicas=2 and every member (W12, W13),
lz4/gzip and the older milestones in the kit (W1, W5), the hostile corpus on the real PC (W7). The D1 kernel
cross-check of `snapshots.img` needs a Linux host with kernel bcachefs.
