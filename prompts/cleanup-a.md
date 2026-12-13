# Task: cleanup session A, "true and green" (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner Thomas pushes himself). Do not touch /vm. Never sudo, never install system packages. Never rewrite history.
Do NOT start session B or touch the port's code (os/, patches/, crates/) in this session.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short
wrap-up resume). So: commit after every finished step, in small logical commits; keep the top HANDOFF.md section
current as you go (Done, State, exact next step); leave half-done work uncommitted and listed in HANDOFF; never
`git stash`. Do not manage usage yourself and do not touch the limits in scripts/run-gated.sh. The weekly cap is 0.30
today: be economical.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. **Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>"** (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). Commit
path-limited (git commit -- <paths>). Never `git commit -a` or `git add -A`. Do not invent results: what is not proved is
written as not proved. Contacting upstream is out of scope.

## Basis and decisions (the manager agrees the plan)
The analysis is docs/agents/cleanup-plan.md (read it; it has the file:line evidence for every point). The manager agreed
it. Decisions on the plan's owner-decision list:
1. Percpu destructor without a lock: yes (session B).
2. loom as a test-only dependency of our own crate: yes (session B).
3. Split patch 0001 in three: yes (session B).
4. D2 stays, watched by the "followed files" list: yes.
5. Document move (point 8): yes to all: delete prior-art.md; scripts/run-gated.sh may be edited; hour estimates come out
   of docs/gaps.md too; in append-only history files replace only the other-project names, and record that in a decision
   entry. (Point 8 itself is session D, not this one; but see the manager's instruction on the names below.)
6. Read-only; write support "not planned"; a new decision entry supersedes "read-only first; write support later" (2026-12-05): yes.
7. AI section of the README: sentence A, "reviews the results and plans, not every line".
8. The "manager" in the glossary is the owner's assistant (Proto), which writes briefs and verifies; Thomas is the owner
   and pushes. The identity gate accepts author "Thomas Barth <windwerfer@gmail.com>" for agent commits and
   "windwerfer <windwerfer@gmail.com>" for the owner's own hand commits; the old "Thomas Grok Bot Barth
   <windwerfer@gmail.com>" stays valid for existing history.
9. Thomas won't push before A1 lands.
Also: /var/tmp/bcw/env.sh (outside the repo) now exports the new name; check it once and do not put the old one back.

**Step 0, first commit:** record decisions 1-9 in docs/agents/decisions.md as one dated entry of 2026-12-13 ("cleanup
plan agreed by the manager for the owner"), and include the history-file rule of decision 5.

## Scope, in this order, one commit per finished step
**A1: identity gate, who pushes, D7 (plan points 11 and 13).**
- xtask identity gate (`xtask/src/hygiene.rs` and its tests): the rule of decision 8, with one constant or table, tested
  (new name accepted, owner's hand-commit name accepted, old name accepted only in history as the tests require, a
  wrong name refused). Then `cargo xtask verify --range origin/main..HEAD` must pass (it fails today).
- Identity text: AGENTS.md and scripts/apply-patches.sh, scripts/regen-lock-patch.sh, scripts/run-gated.sh name the new
  identity. Old prompts/*.md and the patch headers are left alone (prompts are historical records; the headers change
  when the series is next exported in session B). docs/agents/decisions.md entries stay; a new entry supersedes.
- Who pushes (point 13): AGENTS.md, README.md, docs/agents/claude-loop.md, docs/agents/glossary.md say that the owner
  (Thomas) pushes, and the glossary describes the manager as in decision 8. Old HANDOFF sections and old prompts stay.
- D7: `scripts/lib.sh` with `upstream_field` and the identity, used by the scripts that repeat them, if the plan's D7 is
  still as described.
- Proof: `cargo xtask verify --range origin/main..HEAD` green, `cargo xtask ci` green.

**A2: the flaky `unclean` row (plan point 12).**
- scripts/corpus/corpus.py compare_generator: `bool(got) and got <= want`.
- build: for the unclean row, after the kill, if the oracle sees no dirent besides lost+found, build again with twice the
  delay, at most 5 times, then raise the existing RuntimeError. A retry only repeats the set-up; an image that holds
  files but lists empty through bcw must fail. If D5 (one `make_image()` in trees.py) is trivially part of the same
  change and the plan says so, it may go here; otherwise leave D5 for session C.
- A new `scripts/corpus/test_corpus.py` (stdlib unittest, no device, no format) as the plan lists, run in CI's tooling job
  and in scripts/verify.sh.
- Proof: the unit tests; a full corpus `check` at the end (below).

**A3: honest README, ROADMAP, SECURITY and docs (plan point 10 and the README's AI section, point 11).**
- winbcachefs is READ-ONLY. Remove write support from the README entirely; the ROADMAP gets at most one line
  "Later, not planned: write support." with no timeline, no phase, no gate. Update the other places the plan's point 10
  table names (SECURITY.md, docs/parity.md, docs/architecture.md, AGENTS.md, docs/gaps.md, docs/agents/layout.md,
  docs/contracts/os-backend.md, docs/design/*) to "not planned"; docs/design/write-gate.md moves to docs/agents or is
  deleted, as the plan proposes.
- Work through the plan's point 10 table (file:line, claim, proposed rewording) and adopt the rewordings, adjusting them
  where the current text differs. Promise only what the tests show: tested under Wine on Linux against the Linux tools
  (18 images, the SD card partitions), not tested on real Windows; the reader opens everything read-only; the evidence is
  SAFE-1, image hashes and the unchanged counters and hashes on the SD card. Add the warning that real Windows itself may
  offer to format a partition it does not know, which nothing of ours has tested. Say that scripts/realdev.sh formats the
  dedicated test partitions (SECURITY.md:45-46 is false today). Remove the stale "WinFsp licence call" wording. Remove
  agent-hour estimates from the ROADMAP (and from docs/gaps.md, decision 5).
- README: the "How AI is used" section with the plan's proposed text and sentence A.
- Every claim of "works" links to the scorecard. Regenerate generated files (docs/scorecard.md) with the xtask.
- Other-project names (manager's instruction, scope for this session): remove references to the owner's other projects
  from the LIVE documents you touch here and from the docs and contracts generally: case-insensitive, the names
  photocraft, artcraft, filmcraft, mirrorwire, beamcraft, and the two more Claude found (neurofeed, neurofeed-egui).
  In append-only history files (docs/agents/decisions.md, log/devlog.md, HANDOFF.md, prompts/*.md) replace only the
  names with a neutral word and change nothing else (decision 5). Do not edit the gitignored stream/json session logs.
  Paths like /workspace/... or /home/box/... that only point at a project go the same way. docs/agents/prior-art.md is
  deleted in session D with the document move: leave it, and list its hits in HANDOFF as still open. Also note in HANDOFF
  that prompts/cleanup-review.md names them because it is the brief asking for the grep (leave it).

## Gates, at the end and before each commit that touches code
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`,
the new Python tests, and the full image differential (expect 18 images, 20658 checks; the build-step retry and the
compare change must not change the counts):
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
python3 -I scripts/corpus/corpus.py check /var/tmp/bcw/images/corpus /var/tmp/bcw/oracle-target/release/bcachefs \
  $CARGO_TARGET_DIR/debug/bcw $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe \
  scorecard/corpus-results.toml /var/tmp/bcw/writer-target/release/bcachefs
```
Engine tests are not needed if no Rust of the port changed (say so); if xtask changed, its tests run inside ci. No device is
needed anywhere: do not run scripts/realdev.sh run.

## Finish
New top HANDOFF.md section (one only): Done per step with the evidence, Open, Verify (exact commands and results),
Commits, Next step (session B, which the manager starts separately). One devlog entry. Leave the tree committed. Do not push.
Final message: what changed per step, gate results with numbers, what is still open, any question as NEED_MANAGER.

