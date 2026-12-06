# Task: get CI green after the phase 0 push (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices. Prefer CI/workflow-level
fixes. Do not edit upstream logic. Change the port itself only through the existing flow
(commits on the gitignored bcachefs-tools/ clone, branch windows-user, then
scripts/export-patches.sh into patches/) and only if a fix truly needs it.

An interactive session may be using this same folder. If you find uncommitted changes you
did not make, leave them alone and mention them in HANDOFF. Do not kill other processes
or tmux sessions.

## Read first
AGENTS.md (rules, esp. sections 1, 4, 5, 6), HANDOFF.md top section, docs/gaps.md,
docs/development.md, docs/agents/layout.md, log/devlog.md, deny.toml, and the workflows:
.github/workflows/{ci,build,audit}.yml. The four failures are on 76146d0:
  CI:    https://github.com/windwerfer/winbcachefs/actions/runs/47619814212
  Build: https://github.com/windwerfer/winbcachefs/actions/runs/47619814214
You have no web tool; the symptoms are spelled out below. Do not install packages or use
sudo on this box (CI may use sudo on the runner as the workflows already do).

Environment:
  export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target   # never under /workspace
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  export GIT_PAGER=cat GIT_EDITOR=true
If a system package, licence, or other owner decision is needed, do not work around it:
record it and use NEED_MANAGER.

## Goal (definition of done)
Fix these four CI failures on 76146d0 and leave everything else alone. Main must not stay
red for wiring or for known, documented upstream/stub issues. Do not fake green: do not
hide unknown failures, and do not silently disable auditing.

1. **cargo audit** (CI Audit job and Build Audit job). The second step now audits the
   port's upstream Cargo.lock (`cargo audit -f bcachefs-tools/Cargo.lock` in
   .github/workflows/audit.yml). It fails on two vulnerabilities that belong to
   upstream, not to us:
   - ctutils  RUSTSEC-2026-0385 (fixed in ctutils ≥ 0.4.4)
   - rustix   RUSTSEC-2026-0486 (fixed in rustix ≥ 1.1.6)
   It also lists chrono and paste as unmaintained (warnings; do not treat those as
   the failure). Keep auditing our own workspace lockfile strictly (no ignores there
   unless one is actually ours). For the upstream lockfile, use documented ignores,
   each with a reason and a link, in the deny/audit config and a docs/gaps.md entry,
   or make the upstream audit report-only (still run it, still visible). Do not bump
   upstream's lockfile unless it is trivial and fits in the patch flow; ignoring is
   preferred. Do not silently drop the upstream audit step.

2. **Native Linux port tests** (`port-native` in ci.yml). Upstream's
   `backtrace_test::backtrace_current` and `backtrace_other_thread` panic with
   "attempt to subtract with overflow" at os/linux_user/stacktrace.rs:182 in the
   debug build. Confirm that this is upstream, also on a pure 11c35f7 tree (do not
   use the working clone for that check; a throwaway checkout under /var/tmp is
   fine). Then skip those two tests in CI with a documented reason: a docs/gaps.md
   entry and a note that this is an upstream-issue candidate. Do not "fix" the
   overflow in upstream code.

3. **Wine tests job** (`port-wine` in ci.yml; also the Wine smoke in build.yml if it
   has the same problem). The runner reported that `wine64` was "never executed".
   Fix the runner path or command (for example `wine` instead of `wine64`, the right
   package, and/or a WINEPREFIX init) so the job actually reaches the tests. Confirm
   the approach against what this box already uses (wine 10, `wine` as the cargo
   runner; WINEPREFIX=/var/tmp/bcw/wineprefix). Expected result under Wine: the 2
   call_rcu stub failures (`os::bio::iter::tests::{ranges_and_chunks,remapping_ends_with_its_borrow}`)
   and the seqlock stress test `no_torn_reads`, which is already skipped. Those known
   stub failures must not make the job red. Skip them explicitly in the CI command
   (and the skip list must name the tests and point at the gap). Do not hide unknown
   failures: a new failing test must still fail the job.

4. **windows-latest MSVC check** (`port-windows-msvc` in ci.yml). The later step's
   working directory `bcachefs-tools` does not exist. The patch-apply step probably
   needs `shell: bash` (or equivalent) so `scripts/apply-patches.sh` actually runs
   on the Windows runner. Make apply-patches run there. If MSVC then fails on real
   code errors that cannot be fixed in this session, mark that job continue-on-error
   with a docs/gaps.md entry and a TODO; do not fake the compile.

5. **Small cleanup, only if cheap** (same session, not a substitute for the four
   fixes): replace the stale fork/submodule wording in the Cargo.toml comment,
   deny.toml, and docs/agents/glossary.md (the "Port branch" entry still says
   "on a fork of bcachefs-tools"). Update scorecard row TOOL-11: the first gated
   session has now run (phase 0 spike; ~20 min, not blocked by the cap). Fix the
   spike devlog's "~1 h wall-clock" / "actual about 1 h" to ~20 min; the box clock
   was Europe/Berlin then, and the session was 2026-12-06 06:25–06:45 UTC.

## Verify before finishing
  actionlint (if installed; otherwise download the same pinned v1.7.12 release the
  workflows job uses, check the SHA-256, and run it from /tmp — do not commit it)
  cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 0
Update HANDOFF.md (new top section) and log/devlog.md. Keep xtask tests and coverage up;
do not weaken or skip a CI job silently.

## Git
Identity is already configured: Thomas Grok Bot Barth <windwerfer@gmail.com>. No
Co-Authored-By, no "Generated with" line, no mention of Claude or Anthropic in commits
or committed files. Small focused commits, imperative subject. Commit everything in
this repo for this task, leaving the tree clean of your work. Never push, never tag,
never force anything. Non-interactive git.

## Ending
Scope: this one task, then stop. End with HANDOFF.md updated and a green tree. If you
hit a real owner decision, write NEED_MANAGER with question, options and your
recommendation in the new HANDOFF section and end your final message with NEED_MANAGER.
Use NEED_MANAGER only for real owner decisions, not for ordinary CI wiring.
Your final message: short summary, commit SHAs, what was ignored or skipped and why,
and whether each of the four failures is fixed or deferred (with the gaps.md pointer).
