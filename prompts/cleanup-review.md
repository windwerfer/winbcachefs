# Task: cleanup review, step 1 of the cleanup: analyse and propose, change no code (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner pushes). Do not touch /vm. Never sudo, never install system packages. Never rewrite history.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short
wrap-up resume). So: commit after every finished step; keep the top HANDOFF.md section current as you go;
leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not manage usage yourself and do not
touch scripts/run-gated.sh. The weekly usage cap is 0.40: be economical, read what each point needs and no more.

## What this session is, and is not
An outside review (by the owner's own Claude, on state a167371 from 2026-12-07) found the 14 points below. The
code has moved on since (phase 3, G11, real-device results). **This session only analyses and proposes.**
- **No code changes. No doc changes except the three files named under Output.** Do not edit os/, patches/,
  crates/, scripts/, README, ROADMAP, AGENTS.md, contracts or the scorecard. Do not "fix the small ones on the
  way". Do not run anything that erases a device (no scripts/realdev.sh run); reading code, grep, git, and
  cargo check/test where it helps judge a point are fine. A clone of the upstream tree for experiments goes under
  /var/tmp only, never into the repository's patches/ or bcachefs-tools/'s branch.
- The session ends by stopping for the manager's agreement. Do not start the implementation.

## Rules
Read docs/contracts/code-quality.md first; every proposal must satisfy it (good code, no shortcuts, minimal upstream
diff, comments only where truly necessary, notes go to docs/agents). **Identity for every commit: author and committer
"Thomas Barth <windwerfer@gmail.com>"** (set GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME,
GIT_COMMITTER_EMAIL; this is the owner's decision of today and replaces "Thomas Grok Bot Barth"; no AI attribution in
commit messages). Local commits only, path-limited (git commit -- <paths>). The working tree has one uncommitted line
in .gitignore (.Trash-1000/) that is the owner's: leave it alone, never add it. Do not invent results: a point you
could not check is reported as unchecked, with what was missing. Contacting upstream (Kent) is out of scope until
phase 4: never propose it.

## Method, per point
Check the point against the **current** code and docs (the review's line numbers and file names may be stale):
verdict **valid / partly / stale / already fixed**, with the evidence (file:line, a command and what it printed).
For every point that is valid or partly valid, propose a concrete fix:
- the design (what changes and why this way; alternatives rejected in one line each),
- the files touched, and the **upstream-diff impact** (lines added/changed outside os/windows_user, in how many
  upstream files; nothing outside os/windows_user and the series' hooks is the goal),
- the test or check that proves it (what fails before, passes after),
- effort (agent session size: S under 30 min, M a session, L several) and risk,
- dependencies on other points and a suggested order.
Where a point needs an owner decision (policy, wording, a promise), say so and give your recommendation; do not decide it.

## The points
1. `os/windows_user/process.rs` ends the process with TerminateProcess(), which treats the symptom. Root cause: thread-local
   destructors (percpu, RCU) take locks that a killed or exiting thread may hold. Fix at the root. (Find out what the
   exit path really does now and why; patch 0008 "an exit that cannot hang on a dead thread's lock" is the history.)
2. The custom RCU in os/windows_user/urcu.rs needs more than unit tests (loom or long stress tests). A try_lock in Drop can
   leave dead readers in the list; it is documented but still a hack. (Is loom usable on the code as it is? What would a
   stress test look like and how long must it run to mean something?)
3. `fs/util/os_str.rs`: Windows uses the no_std path as a stand-in. Semantically wrong; makes upstream skeptical.
4. The `.CRT$XCU` constructor has panic! in an extern "C" function. A failed init aborts with no understandable message.
5. Patch 0001 restructures os/linux_user (new sys module, percpu reserve/commit) and touches ~18 upstream files (~150 lines
   outside windows_user). Assess whether it can be made smaller. Count the real numbers at the current series.
6. windows_user/mod.rs pulls in ~35 Linux files via #[path]. An upstream change there can silently break Windows. Propose
   a guard, e.g. a pin-bump check that lists the changed #[path] files (and where it runs: the canary, xtask, CI).
7. The shortcut audit (docs/agents/shortcut-audit.md) lists open duplicates D3-D13. D2 stays as it is per an earlier
   decision, but it grew by about 25 lines in G11 (read_passphrase now follows upstream's loop): re-assess D2 once.
   For D3-D13 give a table: id, still open?, fix in one line, effort. Most are under 30 minutes each.
8. Docs vs code: about 7,000 lines of process docs next to about 7,400 lines of code. Propose a split: a short human
   CONTRIBUTING.md (about 2 pages); the agent process (HANDOFF, prompts, scorecard, agent-hour estimates) under docs/agents
   or similar. Remove every reference to the owner's other projects (case-insensitive grep over the whole repo for
   photocraft, artcraft, filmcraft, mirrorwire, beamcraft: list every hit with file:line) and the agent-hour estimates from
   the ROADMAP. Give current line counts (code vs docs, measured by a command you show), a move list (file to new place),
   and what xtask checks (verify, roadmap, scorecard, floors) would break and need updating.
9. Windows CI: add a GitHub windows-latest job (port cargo test, plus a bcw corpus run, not only a build). Check what is
   feasible: the corpus oracle needs Linux, so perhaps precomputed manifests or images built on Linux and passed as an
   artifact. Look at .github/workflows/ci.yml as it is; say what runs on Windows today, what could, what cannot, and why.
   Note the msvc target vs windows-gnu: the series is tested under Wine on windows-gnu.
10. README/ROADMAP honesty (owner decision): winbcachefs is READ-ONLY. Remove write support from the README entirely; the
   ROADMAP gets at most one line under "later, not planned", with no timeline. Audit README, ROADMAP and all of docs/ for
   any other unrealistic promise: timelines, platform claims (Windows versions, "works on"), safety or performance claims
   without evidence in the scorecard. List each with file:line, the claim and a proposed rewording. Owner principle: users
   must trust it will not damage their data, so promise only what tests show; wording is the owner's call, give a
   recommendation.
11. README: an open section on AI use (the code is written by AI agents under the owner's direction and review). Propose the
   text. Also list every place that names the commit identity "Thomas Grok Bot Barth" (AGENTS.md, contracts, prompts, docs;
   grep, file:line) and how each should change to "Thomas Barth <windwerfer@gmail.com>"; old prompts/*.md are historical
   records: recommend whether to leave them.
12. Known flaky: scripts/corpus/corpus.py compare_generator (about line 294) crashes (`ok &= t.check(got and got <= want, ...)`,
   `bool &= set`) on the unclean row when the 0.4 s kill leaves an empty listing (seen twice in the owner's container
   today; passed on the third run). Proposed fix: `bool(got) and got <= want`. Confirm by reading the code, say whether an empty
   listing should be a pass, a retry or a failure for that row, and what test proves it (a unit test of compare_generator
   with an empty listing, no device and no format needed).
13. HANDOFF.md says "The manager pushes", which is stale: Thomas (the owner) pushes. Find every such wording (HANDOFF, AGENTS.md,
   prompts, docs) and propose the fix.
14. Plan one hostile-image rerun after the implementation session (the hostile run is the corpus.py hostile mode, see the
   HANDOFF history; it was last run before phase 3 and G11). Say when it must run (after which points), the exact command,
   its cost, and what result is needed.
Stale in the review, noted and not acted on: the WinFsp licence is decided (FLOSS exception, own bindings); real-device
results exist (scorecard/realdev-results.toml).

## Output
1. **docs/agents/cleanup-plan.md**: a short summary table first (point, verdict, fix in one line, effort, upstream-diff
   impact, order), then one section per point with the method's fields, then a proposed implementation order grouped into
   sessions (each session: its points, the gates, the cost), the owner decisions needed (numbered, each with your
   recommendation), and what you could not check. Plain, specific, no padding.
2. A new top **HANDOFF.md** section (one section only, dated 2026-12-13) with Done, Open, the decisions needed, Next step,
   ending with the line **NEED_MANAGER: agree the cleanup plan**, and the same sentence as the last line of your final message.
3. One devlog entry in log/devlog.md.
The brief is committed by the manager. You commit only those three files, nothing else, path-limited, as
"Thomas Barth <windwerfer@gmail.com>". Do not push. Final message: the verdicts in one table, the owner decisions needed, and
NEED_MANAGER: agree the cleanup plan.

