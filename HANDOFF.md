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

# HANDOFF: session briefs1, session briefs out of the repository, choices.md added (2026-12-18)

## Goal
Owner decision (Thomas, 2026-12-18 20:52 and 20:57 CET): the briefs under `prompts/` leave the repository and are kept
in `/home/vscode/winbcachefs-manager/prompts/`; new `docs/agents/choices.md` for choices sessions make themselves.

## Result
Done on branch `briefs-out` (worktree `/var/tmp/briefs1/wt`, from main 98217a4); main and other branches not moved.
- Before removal, each of the 37 tracked `prompts/*.md` was compared with `cmp` against the file of the same name in
  `/home/vscode/winbcachefs-manager/prompts/`: 37 identical, none missing. After the commit, rechecked against
  98217a4: 0 mismatches. That folder also holds `briefs1.md` and `targets2.md` (never tracked); not touched.
- `git rm` of exactly the 37 files; `git ls-files prompts` is empty. Gitignored session output in `prompts/` left in
  place; `.gitignore` unchanged; no symlink. `scripts/run-gated.sh` still runs `mkdir -p prompts`, so a fresh clone
  works without the directory.

## Files changed
- `prompts/*.md` (37): removed from git.
- `docs/agents/claude-loop.md`: the principle and both invocation examples name
  `/home/vscode/winbcachefs-manager/prompts/<task>.md` and say briefs are kept outside the repository. The statements on
  `run-gated.sh` output under `prompts/<name>.*` (gitignored) are unchanged, as is the quota text.
- `docs/agents/layout.md`: the `prompts/` line says it holds only gitignored output of `scripts/run-gated.sh` and that
  briefs live in `/home/vscode/winbcachefs-manager/prompts/`; `choices.md` added to the `docs/agents/` line.
- `docs/agents/choices.md` (new): purpose (AGENTS.md section 5 "Everything else"), separate from decisions.md; entries
  dated, naming session, choice, reason; appended. No entries yet.
- Unchanged as records: older HANDOFF sections, decisions.md, cleanup-plan.md, devlog history, AGENTS.md, scripts.

## Verify
- `source /var/tmp/bcw/env.sh; cargo xtask ci`: exit 0 (`/var/tmp/briefs1/logs/ci.log`).
- `scripts/apply-patches.sh` (fresh worktree): "16 patch(es) applied on 66f0d4964a36... (branch windows-user)".
- `cargo xtask verify`: exit 0: "floors: 19 floor(s) met by 25 recorded result(s)", "kit harness: self-test 33 of 33
  ... passed", "16 patch(es) on upstream 66f0d49", "verify: ok" (`/var/tmp/briefs1/logs/verify.log`).
- Not run (documentation and file-removal change only): corpus, hostile, port tests, Wine, fuzz, Windows CI, devices.

## Commits
a1509a6 (briefs removed, claude-loop.md, layout.md, choices.md), and this records commit. Uncommitted: nothing.

## For the owner
- Briefs are now only in `/home/vscode/winbcachefs-manager/prompts/`, which is outside git: there is no backup of
  new briefs unless that folder is backed up separately.

## Exact next step
Manager: check `briefs-out`, then fast-forward main (`git merge --ff-only briefs-out` on main). Thomas: push. Then
`git worktree remove /var/tmp/briefs1/wt`.
