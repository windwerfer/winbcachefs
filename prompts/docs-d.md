# Task: session D, "documents": the docs restructure, a measured sessions table, two small fixes

Work in /workspaces/winbcachefs (the dev container) on branch main, on top of origin/main (9a1af17, session C). Do not push (the
container cannot; the owner Thomas pushes himself). Do not touch /vm. Never sudo, never install system packages. Never rewrite
history. Leave untracked files that are not yours alone. Do NOT edit scripts/run-gated.sh: it is the watchdog that runs you.
Real-device writes are not part of this session: do not run scripts/realdev.sh run. Do not start C3 (Windows CI).

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
Commit after every finished item, in small logical commits; keep the top HANDOFF.md section current as you go (Done, State,
exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Be economical. If you are blocked
(a decision only the manager or the owner can make) or quota ends: stop, write HANDOFF.md, and say it as NEED_MANAGER.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where truly
necessary, notes go to docs/agents. Identity for every commit: author and committer "Thomas Barth <windwerfer@gmail.com>"
(GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). Every commit message ends with a blank line and
exactly these two trailers:
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
No Co-authored-by or "Generated with" lines. Commit path-limited (`git commit -- <paths>`). Never `git commit -a` or
`git add -A`. Do not invent results or numbers: what is not proved is written as not proved. The product is read-only; write
support is "later, not planned"; no document gets a promise, a phase, a gate or a time for it, and none gets a speed or a
Windows-version claim that nothing measured.

## Basis
docs/agents/cleanup-plan.md point 8 (Documents), point 10 (what the documents promise) and the row "D. Documents" of its
"Proposed sessions"; docs/agents/decisions.md, the entry "the cleanup plan, agreed by the manager for the owner" (decision 5 and 6).
Earlier sessions did part of this already (README, ROADMAP and SECURITY wording, hour estimates in the ROADMAP): check every
item against the tree first, do only what is still true, and list in HANDOFF what you found already done.

## D1: the documents (plan point 8), one commit per item where sensible
Decision 5 allows editing `scripts/run-gated.sh`. This session may not, and the watchdog reads HANDOFF.md, log/devlog.md and
prompts/. So **HANDOFF.md, log/devlog.md and prompts/ stay where they are**; moving them (with the script, `xtask/src/hygiene.rs`,
`verify.rs`, `unsafe_scan.rs`, their tests and .gitignore) is a later manager step. Say so in HANDOFF under Open.
Everything else of point 8:
1. `CONTRIBUTING.md` (new, about two pages): what the port is; set-up (dev container, toolchain); build and test (point to
   scripts/port-tests.sh and `cargo xtask ci`); the patch-series workflow (UPSTREAM, patches/, apply/export scripts); the code
   rules (link docs/contracts/code-quality.md); how a change is checked; device safety (the whitelisted test partitions only).
   AGENTS.md shrinks by what CONTRIBUTING.md now says and links to it. Every claim true of the tree today.
2. Delete `docs/agents/prior-art.md` (git keeps it). Fix every link to it.
3. Move `docs/upstream-style-check.md` and `docs/design/` to `docs/agents/` with `git mv`; fix every link; a design note about
   write support (`write-gate.md`) is moved like the rest, with its text saying "not planned".
4. `docs/agents/cleanup-plan.md` and `quality-review.md` stay (C3 is still open); do not archive them.
5. Hour estimates out of `docs/gaps.md` and `AGENTS.md` (the lines the plan lists, found by grep, not by number). History files
   (decisions.md, devlog, HANDOFF, prompts/*.md) keep theirs.
6. References to the owner's other projects: session A removed them from the live documents it touched; grep again, case-insensitively,
   for the names that prompts/cleanup-a.md lists (that brief and prompts/cleanup-review.md carry the list and stay as they are, and so
   does docs/agents/cleanup-plan.md; the files you delete or move are not edited for this). Reword what is left in the live documents so
   the rule stays and its origin goes. In the append-only history files (docs/agents/decisions.md, log/devlog.md, HANDOFF.md, other
   prompts/*.md) replace only the names, and paths that only point at one, by a neutral word; nothing else in an old entry changes.
   Add a decision entry saying that the names were replaced and nothing else, without repeating them. Nothing you write (decision
   entry, HANDOFF, devlog, commit messages) may contain the names. If a hit is not clearly a name, list it in HANDOFF as NEED_MANAGER
   instead of guessing. Remaining hits in the three briefs above are listed in HANDOFF as intended.
7. Point 10 leftovers: grep for what is still stale (phase 5 or "write support" as a coming stage, "experimental when it comes",
   "WinFsp licence call" as pending, "No code in this repository writes to a real block device" in SECURITY.md, "phase 0 has not
   started" in docs/parity.md, architecture.md's "never edited" and its write-feature sentence). Fix what is still there with the plan's
   proposed wording; if a decision entry for "read-only; write support not planned" is missing, add it.
Proof: `cargo xtask verify` (it checks links); the grep for the names returns nothing outside the three files named in item 6, and the grep for "phase 5" nothing outside history; `cargo xtask
scorecard --check` after any `scorecard/*.toml` edit (regenerate with the xtask, never by hand).

## D2: a measured sessions table in the ROADMAP (at most 50 lines added in total, heading and a one-line note included)
Section "Measured sessions" in ROADMAP.md: one row per session: name, date, start-end (UTC), wall-clock minutes, what it did. Wall
clock only, measured; no estimate, no forecast, no "hours to go". The note says what it is for: calibrating future estimates.
The gated logs are /var/tmp/*-gated.out (their times are +01:00; convert to UTC), the older sessions are in log/devlog.md. Known
measurements (checked by the manager; recompute from the logs and keep what matches, drop what does not):
- cleanup-review 2026-12-13, 18:01:23-18:12:21 UTC, 11 min
- g11-passphrase 2026-12-13, 15:45:34-17:38:48 UTC, 113 min
- ci-fixes 2026-12-13, 21:09:41-21:27:19 UTC, 18 min
- cleanup-b 2026-12-13 21:38:55 to 2026-12-14 00:05:10 UTC, 146 min
- nvme-hotplug 2026-12-14, 11:33:12-11:42:50 UTC, 10 min
- cleanup-c part 1 2026-12-14, 12:46:23-12:49:47 UTC, 3 min
- cleanup-c2 2026-12-14, 13:42:36-14:30:00 UTC, 47 min
- the manager's own timing of a CI fix done on the cloud box on 14 December: 5 min (no log; mark the source as the manager's note)
- cleanup-a started 2026-12-13 18:15:06 UTC; its log has no end line: leave it out or mark the end "not recorded".
From log/devlog.md take only sessions whose start and end are both written there (the 2026-12-06 spike, slice 1, slice 2, slice 3b,
slice 3b finish); skip the rest, never fill a gap. If the table would pass 50 lines, drop the oldest rows. `cargo xtask roadmap
--check` must stay green (the generated stage-gate block is not touched).
Add to AGENTS.md or docs/agents/claude-loop.md one sentence: the manager appends a row after each session, from the gated log.

## D3: the canary's Wine job must not show a red check (.github/workflows/canary.yml, job `wine`)
When the patch series does not apply on upstream master (it conflicts now, first at os/linux_user/sched.rs, master 67c75292) the
job "Engine tests on upstream master under Wine" fails its apply step and shows a red check although the run is green. The job
must behave like the main canary: the apply step is `continue-on-error` with an `id`, the steps after it run only when it
succeeded, and a `::warning title=...` with the outcome is printed, so the job ends green with a visible warning. A real test
failure on master (series applied, tests fail) must also be a warning and must not make the job red; say in the summary which of
the two happened. Remove job-level `continue-on-error` from this job only if the steps now do the work (keep it on `reused` unless the
same treatment is done). Keep the canary.txt format and `cargo xtask canary-record` untouched. Check with actionlint (1.7.12 is
installed) and by reading the YAML; only a push proves it on GitHub, say so in HANDOFF.

## D4: .devcontainer/host/test-nvme-testdrive.sh must not depend on the real drive
Its "check without nodes" case (line ~69) expects "WARNING: no usable node" from `.devcontainer/testdrive.sh` and fails whenever the
owner's NVMe drive is plugged in, so `scripts/verify.sh 1` fails. Make the test self-contained: point the code under test at a
temporary directory (NVME_DIR or whatever the script already reads) and a fake sysfs or none, so the real drive neither helps nor
hurts. Do not change the behaviour of testdrive.sh for the real use unless the test cannot be made independent without it (then
the smallest change, and say why). Prove it: the test passes with the drive plugged in (now) and with the node directory empty
(simulate with the variable). Then `scripts/verify.sh 1` as a whole must pass; report the result honestly.

## Not in this session
C3 (plan point 9). Moving HANDOFF.md, log/devlog.md, prompts/ (needs run-gated.sh). A new hostile run. Any real-device write.

## Gates, at the end and before each commit that touches code or generated files
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask
roadmap --check`, `python3 -I scripts/corpus/test_corpus.py`, `scripts/verify.sh 1` (after D4). Corpus, port and bcw code are not
expected to change; if they do, run the full image differential (expect 18 images, 20658 checks) and the tests that scripts/verify.sh
phase 1 runs. Environment: `source /var/tmp/bcw/env.sh`; CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
WINEPREFIX=/var/tmp/bcw/wineprefix. Run actionlint on every workflow you touch.

## Finish
One commit with the new top HANDOFF.md section (one only: Done per item with evidence, Open, Verify with exact commands and
results, Commits, Next step) and one entry in log/devlog.md (it stays there). Leave the tree committed. Do not push. Final message:
what changed per item (lines removed or added), gate results with numbers, what is still open, any question as NEED_MANAGER.
