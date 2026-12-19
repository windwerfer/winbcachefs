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
