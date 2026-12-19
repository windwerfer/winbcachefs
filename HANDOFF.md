# HANDOFF: session docs-handoff2 (stopped by watchdog), generated docs/unsafe.md, HANDOFF guard, decisions header, run-gated.sh (2026-12-19)

## Goal
Brief docs-handoff2 (owner decisions 2 and 5 of 2026-12-19): a) generated `docs/unsafe.md` checked by verify; b) verify
check that guarded files do not name HANDOFF; c) decisions.md header order; d) run-gated.sh wrap-up text and section
read; e) records. Worktree `/var/tmp/docs-handoff2/wt`, branch `docs-handoff2` from main 269617f; nothing else moved.

## State
- **a) committed, ea80db1.** `cargo xtask unsafe-report --write|--check`, `xtask/src/unsafe_doc.rs`, `Site.commented`,
  verify check (note "not checked" without `bcachefs-tools/`), tests, `docs/unsafe.md` (60 sites, 50 without a
  comment), SAFE-6 note, development.md, 3 choices. Gates on that state: `cargo xtask ci` "ci exit 0"; `cargo xtask
  verify` "verify: docs/unsafe.md: current (60 sites, 50 without a comment)", "verify: ok", exit 0.
- **Uncommitted, done but gates not finished** (the verify run was stopped by the watchdog; `cargo xtask ci` on this
  tree: exit 0, log `/var/tmp/docs-handoff2/ci-b.log`):
  - b) `xtask/src/hygiene.rs` (`baton_guarded`, `baton_lines`), `xtask/src/verify.rs` (check in `check_tracked`),
    `xtask/tests/hygiene.rs`, `xtask/tests/verify.rs`, `docs/contracts/os-backend.md` (2026-12-19 history row
    reworded, the only hit), `docs/agents/choices.md` (last entry).
  - c) `docs/agents/decisions.md` header (oldest first at the bottom; the top entries down to 2026-12-05 stay newest
    first). Not reordered.
  - d) `scripts/run-gated.sh` (wrap-up: keep newest three sections; awk stops at the second `# HANDOFF:` heading;
    two comments), `docs/agents/claude-loop.md` (same sentence). Hand test: on HANDOFF.md before this section the new
    awk read 54 lines (canary2 only; the old one read two sections); a section with `---` and NEED_MANAGER after it
    is found (old rule missed it); a clean top section over an old NEED_MANAGER is not. shellcheck v0.10.0
    (`/var/tmp/bcw/tools`): one SC2015 info at line 120, the same before the edit; `-S warning` exit 0.
- Not yet: the decisions.md entry for d (owner approval 2026-12-19), the cut of this file to three sections, the
  status-line bumps.
- `bcachefs-tools/` in the worktree: cloned from the main checkout's clone at 66f0d49 + `scripts/apply-patches.sh`.

## Exact next step
In this worktree: `source /var/tmp/bcw/env.sh && cargo xtask ci && cargo xtask verify`; if green, commit b (files
above), c (decisions.md header only), then add the decisions.md entry for d and commit d (run-gated.sh,
claude-loop.md, decisions.md); then item e: records, keep exactly 3 `# HANDOFF:` sections (drop canary1 and fold
this stopped section into the final docs-handoff2 one), `grep -c '^# HANDOFF:' HANDOFF.md` = 3, `git status -s` clean.

---

# HANDOFF: session canary2 (+ canary2b), hostile job in the nightly upstream canary (2026-12-19)

## Goal
Plan `/home/vscode/winbcachefs-manager/plans/canary-plan.md`, section "Session canary2: hostile job": `corpus.py
hostile --subset` with tests, a non-blocking `hostile` job in `.github/workflows/canary.yml` (ubuntu-26.04), docs.
canary2 was stopped by the usage watchdog before the catch check, the gates and the commit; canary2b finished those.

## Result: done, gates passed, committed
Worktree `/var/tmp/canary2/wt`, branch `canary-hostile` (from main 882d09b); main and other branches not moved.
- `scripts/corpus/corpus.py`: `hostile [--subset]` (flag anywhere, like `--rerun`; `rows=SUBSET`); every row's
  image is looked for before any row runs (before, only the first row's absence stopped it before running
  anything; found by the new test); docstring/usage.
- `scripts/corpus/test_hostile.py`: subset runs exactly SUBSET rows; subset needs only its images (full run still
  needs all); a missing `v1.37-empty` stops the subset before anything runs; `main` parses `--subset`; usage cases.
- `.github/workflows/canary.yml`: job `hostile` (26.04, 120 min; `defaults.run.shell: bash`; env
  `CARGO_TARGET_DIR=${{ github.workspace }}/../target`, crt-static per target, `WINEDEBUG`; steps apply, setup-port,
  locks (bcachefs-tools, crates/bcw), oracle 30 min, corpus `--subset` 45 min, hostile `--subset` 60 min (fails as
  "not run: no bcw.exe" if the front end did not build), Summary `if: always()`, artifact `canary-hostile` 30 days,
  no images); header comment.
- `docs/development.md` (canary paragraph, "The corpus subset in CI"), `docs/gaps.md` (G17 26.04 and crt-static
  bullets, status line bumped), `docs/agents/upstream-update.md` (last bullet, with the catch result),
  `docs/agents/choices.md` (4 entries, the last one the catch result).

## Decisions
- Catch check passed: the subset catches a build without patch 0005, so plan decision 2 option b (more empty rows
  in the subset) is not needed. Recorded in `docs/agents/choices.md` and `docs/agents/upstream-update.md`.

## Verification (box, 4 vCPU; scripts in `/var/tmp/canary2/scripts/`, logs `/var/tmp/canary2/*.log`)
- `python3 -I scripts/corpus/test_hostile.py`: OK (17 tests). `python3 -I scripts/pycover.py /var/tmp/canary2/cov.xml`:
  exit 0, 125 tests OK, corpus.py 92.4%.
- actionlint v1.7.12 + shellcheck v0.10.0 (`/var/tmp/canary1/tools`) over all workflows: exit 0.
- Summary step extracted and run with 5 simulated outcomes (crash+hang, apply failed, oracle failed, no bcw.exe,
  green): renders right, warning only when due.
- Replay (`replay.sh`, log `replay.log`): `APPLY_UPSTREAM_REF=master` = 66f0d49, still the pin, so it proves the
  wiring only. locks: no drift. Oracle 373 s. `port-tests.sh corpus --subset` 625 s: "images 7, checks 447, passes
  447". `time corpus.py hostile --subset`: "hostile: 7 rows, 224 variants, 224 clean, 0 crash, 0 hang", real 12m40s.
- Catch check (`/var/tmp/canary2/scripts/catch.sh`, log `/var/tmp/canary2/catch.log`; clone `/var/tmp/canary2/catch`
  at 882d09b with patch 0005 removed, 15 patches on 66f0d49): exit 1, `== hostile: 1 (2026-12-19T09:33:35+01:00)`,
  "hostile: 7 rows, 224 variants, 223 clean, 1 crash, 0 hang", log line 356:
  `CRASH: v1.37-empty/flip-15-block16128 list: exit 9: ' (36) panicked at /var/tmp/canary2/catch/bcachefs-tools/fs/sb/io.rs:351:66:`
- Gates, run by the manager on the uncommitted tree: `cargo clean -p xtask && cargo xtask ci && cargo xtask verify`,
  both exit 0; `git status --short scorecard/` empty. After the commits: `source /var/tmp/bcw/env.sh && cargo xtask
  verify` (see the session's final message).
- Not run: the job on GitHub.

## Commits
Path-limited on `canary-hostile`: corpus code and tests; canary.yml; docs; records (this file, devlog).

## Exact next step
canary3 after Thomas pushes and runs `workflow_dispatch` on the canary.

## For the owner
- Upstream master is still 66f0d49 (the pin); the first run should be green on every stage.

# HANDOFF: session docs-handoff1, HANDOFF.md is a baton, durable facts moved to docs/ (2026-12-19)

## Goal
Owner-approved (Thomas, 2026-12-19): the cleanup of `/home/vscode/winbcachefs-manager/plans/docs-handoff-audit.md`,
groups A-E, and this file cut to its newest three sections.

## Result
Done on branch `docs-handoff1` (worktree `/var/tmp/docs-handoff1/wt`, from main 882d09b); main and other branches not
moved.
- Decisions: the 2026-12-19 entry in `docs/agents/decisions.md` (five points; supersedes the append-only label for
  HANDOFF.md); the rule in AGENTS.md section 2 and claude-loop.md "Principles".
- A: SECURITY.md, AGENTS.md 1.9, ci.yml, `xtask/src/unsafe_scan.rs` (+ test), wine-exit-hang.md point at the safety
  comment and the CI report. SAFE-6 target changed and re-measured on the applied series: 60 sites, 50 with no
  comment next to them, so `partial`.
- B: AGENTS.md sections 4, 5, 6; layout.md; upstream-update.md; glossary.md; os-backend contract rule 2 (history
  row). B9 (decisions.md:4) left as the audit says.
- D: D1 dependencies.md; D2, D6 wine-exit-hang.md; D4 shortcut-audit.md E8; D5 real-windows-test.md; D3 already fixed.
- E: `docs/agents/sessions.md` (verbatim, one relative link path changed); ROADMAP link line, status lines of ROADMAP
  and gaps bumped; G1 without the devlog pointer.
- C: this file keeps this section, canary1 and briefs1; older ones are in git history (before this commit).
- Nine choices in `docs/agents/choices.md`.

## Verification (box; `bcachefs-tools/` made from the main checkout's clone at 66f0d49 + `patches/`)
- `cargo xtask ci`: exit 0 (14 test binaries, all `test result: ok`).
- `cargo xtask verify`: exit 0: "scorecard: 86 rows in 9 areas", "floors: 19 floor(s) met by 25 recorded
  result(s)", "kit harness: self-test 33 of 33 ... passed (PowerShell 7.4.22)", "phase 0: port present = true (16
  patch(es) on upstream 66f0d49 ...)", "verify: ok".
- `grep -c '^# HANDOFF:' HANDOFF.md`: 3.
- Not run: anything on GitHub, the port tests, devices.

## Commits
1e34f29 (decisions, rule), 8ec0766 (unsafe, SAFE-6), b31f2e9 (rules, contract), 74c2603 (stranded facts), d2cdb4a
(sessions), and this records commit. Uncommitted: nothing.

## For the owner
- `scripts/run-gated.sh` (not edited, as briefed) still says "Older sections stay" in its wrap-up text (line 332),
  and reads the newest section only up to the first `---` line. After the cut this file has no `---` line except
  the one under this section, so a section without one is read together with the older two. Suggest: the wrap-up
  text says "keep the newest three", and the pause check stops at the second `# HANDOFF:` heading.
- decisions.md's header says "newest first", but entries since 2026-12-13 are appended at the bottom (choices.md).

## Exact next step
Session `docs-handoff2`: a generated `docs/unsafe.md` (every site, with or without its safety comment) checked for
staleness by `cargo xtask verify`, then SAFE-6's evidence; and the verify check that fails when README.md,
SECURITY.md, ROADMAP.md, CONTRIBUTING.md, `docs/*.md` outside `docs/agents/`, `docs/contracts/*`, `scorecard/*.toml`
or `xtask/src/unsafe_scan.rs` name `HANDOFF`, with tests.

---

# HANDOFF: session canary1, front-end job in the nightly upstream canary (2026-12-19)

## Goal
Owner-approved plan (Thomas, 2026-12-17; `/home/vscode/winbcachefs-manager/plans/canary-plan.md`, section "Session
canary1"): a non-blocking `frontend` job in `.github/workflows/canary.yml` that builds and checks `crates/bcw` and
`fuzz` against upstream master.

## Result
Done on branch `canary-frontend` (worktree `/var/tmp/canary1/wt`, from main a6bdefc); main and other branches not
moved. The job, on `ubuntu-24.04`, `timeout-minutes: 60`: apply on master (`continue-on-error`), `setup-port`
(linux, windows, wine, no cache), then the stages `locks` (`cargo metadata` in bcachefs-tools, crates/bcw, fuzz),
`manifest`, `bcw_linux` (`port-tests.sh bcw`), `bcw_windows` (clippy windows-gnu), `bcw_wine`
(`port-tests.sh bcw-wine`), `fuzz` (clippy), each `continue-on-error` and run when apply succeeded; a Summary step
(stage table ok / fail / not run and why, the `[patch]` diff if any, the lock drift stat, `::warning` if a stage
failed) and the artifact `canary-frontend` (30 days). Env: `CARGO_TARGET_DIR` outside the checkout,
`CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS=+crt-static`, `WINEDEBUG=-all`. No change to `canary.sh`,
`canary.txt`, `xtask/src/canary.rs`, `scorecard/` or other workflows.

One deviation from the plan, recorded in `docs/agents/choices.md`: the plan's plain `[patch.crates-io]` table diff
differs every night, because bcw and fuzz carry only `funty` (they link neither `fuser` nor `walkdir`). The step
compares upstream's entries for crates in the workspace's refreshed `Cargo.lock` against the workspace's whole
table.

## Files
- `.github/workflows/canary.yml`: job `frontend`, header comment.
- `docs/development.md`: "Upstream canary": three more jobs, a sentence on `frontend`.
- `docs/agents/upstream-update.md`: step 3's canary sentence; last bullet of "What will conflict again".
- `docs/agents/choices.md`: three entries (filtered `[patch]` comparison; job env; stage gating on apply only).

## Verification (box, 4 vCPU container; logs in `/var/tmp/canary1/logs/`)
- Upstream master today **is the pin**: `APPLY_UPSTREAM_REF=master scripts/apply-patches.sh` -> "APPLY_UPSTREAM_REF=master
  is 66f0d4964a36... (not the pin)", "16 patch(es) applied on 66f0d4964a36...". So the replay proves the wiring,
  says nothing new about master. (The "(not the pin)" text is printed whenever the variable is set; cosmetic.)
- actionlint v1.7.12 (release binary, SHA-256 as `ci.yml` checks it, `/var/tmp/canary1/tools`), with shellcheck
  v0.10.0 (official release, on PATH, as on the 24.04 runner): `actionlint -color .github/workflows/canary.yml` and
  over all workflows: exit 0, no findings.
- `for d in bcachefs-tools crates/bcw fuzz; do (cd $d && cargo metadata ...); done`: exit 0, no lock drift.
- Manifest step, extracted verbatim from the workflow and run: exit 0 (no difference). Scratch checks, each
  reverted: a `bitvec = { git = ... }` line in bcachefs-tools' `[patch.crates-io]`: "-bitvec = ..." for crates/bcw
  and fuzz, exit 1; a patch for a crate neither links: exit 0; `funty` removed upstream: "+funty = ..." for both,
  exit 1. bcachefs-tools/Cargo.toml restored (`git -C bcachefs-tools status` clean).
- Summary step, extracted and run with simulated outcomes: all green (no warning, table all ok, drift "none");
  failures (warning "failed: manifest bcw_linux bcw_wine", diff shown); apply failed (every stage "not run: the
  series does not apply on upstream master").
- `scripts/port-tests.sh bcw`: exit 0 (clippy clean, 12 tests passed).
- `(cd crates/bcw && cargo clippy --locked --target x86_64-pc-windows-gnu --all-targets -- -D warnings)`: exit 0,
  with and without the crt-static target flag.
- `scripts/port-tests.sh bcw-wine` (box Wine, crt-static): exit 0, 12 tests passed.
- `(cd fuzz && cargo clippy --locked --all-targets -- -D warnings)`: exit 0.
- `git checkout -- crates/bcw/Cargo.lock fuzz/Cargo.lock`: nothing had changed.
- `cargo xtask ci`: exit 0. `cargo xtask verify`: exit 0 ("floors: 19 floor(s) met by 25 recorded result(s)",
  "kit harness: self-test 33 of 33 ... passed", "16 patch(es) on upstream 66f0d49", "verify: ok").
- Not run: the job on GitHub (only GitHub proves the hosted 24.04 image with Wine and MinGW, the run time, the
  summary/warning rendering, the artifact); corpus, hostile, devices.

## Commits
4ae15c9 (workflow, docs, choices), and this records commit. Uncommitted: nothing.

## For the owner
- Upstream master has not moved past the pin (66f0d49), so the first nightly run should be green on all stages.
- The `[patch]` comparison deviates from the plan's plain diff (reason above, choices.md); say if you want the plain
  diff instead (it would warn every night today).

## Exact next step
Session canary2 (plan section "Session canary2: hostile job"): `corpus.py hostile --subset` with tests, the
`hostile` job on `ubuntu-26.04`, docs as the plan lists.
