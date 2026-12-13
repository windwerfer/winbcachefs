# Task: CI fixes (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner Thomas pushes himself). Do not touch /vm. Never sudo, never install system packages (cargo install into the user's
dir is fine). Never rewrite history. Do not touch the series beyond item 1 below. Do NOT edit scripts/run-gated.sh this
session: it is the watchdog that runs you (it now runs from a copy, but leave it alone anyway).

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
So: commit after every finished step, in small logical commits; keep the top HANDOFF.md section current as you go (Done,
State, exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not manage usage
yourself. The weekly cap is 0.30 today: be economical.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. **Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>"** (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). **Every commit
message ends with a blank line and exactly these two trailers:**
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
This replaces the old "no AI attribution" rule (owner decision, 13 Dec 2026). Do not add Co-authored-by or "Generated
with" lines. Commit path-limited (git commit -- <paths>). Never `git commit -a` or `git add -A`. Do not invent results:
what is not proved is written as not proved. Contacting upstream is out of scope.

## Scope, in this order, one commit per finished item

**1. cargo audit is red (the job "Audit / cargo audit (bcachefs-tools lockfile)" in .github/workflows/audit.yml).**
Upstream's bcachefs-tools Cargo.lock, carried in patch 0010 (0010-Cargo-Windows-dependencies-and-the-lockfile.patch),
has serde_json 1.0.150, which has RUSTSEC-2026-0649, -0650 and -0659, fixed in serde_json >= 1.0.157. Our own code does
not use that crate (only upstream's command-line tool does). Bump serde_json (>= 1.0.157, the newest that fits upstream's
requirement) the same way the earlier lockfile bumps were done: see commit f8b9511 (ctutils 0.4.4 and rustix 1.1.6),
scripts/regen-lock-patch.sh and scripts/export-patches.sh. Re-export the series so that patch 0010 carries the new
lockfile; use the existing tooling, do not hand-edit patch files. Run `cargo audit` against that lockfile locally (cargo
install cargo-audit --locked into the user's dir if it is not there) and record the result. Because os/patches/crates
change, run the native engine test suite at least, and the image differential (the corpus check below).

**2. The corpus script hangs on GitHub's runner.** scripts/corpus/corpus.py (around line 292, `given = {"input": secret}
if secret else {"stdin": subprocess.DEVNULL}`, and around line 444, `stdin=stdio`) runs the tools with stdin=/dev/null when
no passphrase is given. On GitHub's ubuntu-26.04 runner upstream's Linux passphrase path treats /dev/null as "ask
systemd-ask-password" and hung: `bcw show-super .../encrypted/encrypted.img timed out after 600 seconds`. Use an empty
pipe instead (input=b"" for subprocess.run, or a Popen with stdin=PIPE closed at once), so the tools see EOF and refuse
("end of file on stdin"). Check every place in scripts/corpus/*.py (and scripts/*.sh that calls the tools on a possibly
locked image) that uses /dev/null for stdin. Keep the passphrase rows working. Add or extend a unit test in
scripts/corpus/test_corpus.py for the stdin choice if it can be done without a device.

**3. The canary workflow must not show red.** .github/workflows/canary.yml with scripts/canary.sh is meant to be
non-blocking. Upstream is far ahead of the series, so the patch apply fails by design until phase 4, and the run is red.
Make it not fail the workflow (continue-on-error on the step or job, or the equivalent) while still recording the result:
the artifact and the job summary must still say that it failed and why. Do NOT rebase the series. The same for any other
doc that claims the canary is non-blocking: it must now be true.

**4. Docs only: the Assisted-by rule.** Replace the "no AI attribution" rule with the Assisted-by trailer rule in AGENTS.md
(around line 149), docs/agents/claude-loop.md (around lines 24 and 91) and docs/agents/layout.md (around line 52). Add an
entry to docs/agents/decisions.md, dated 2026-12-13, that supersedes the 2026-12-05 entry (around lines 184-187 and 350):
"13 Dec 2026, owner: all commits authored Thomas Barth; AI work marked only by the two Assisted-by trailers; history
rewritten to match". xtask/src/hygiene.rs currently rejects AI Co-authored-by and "generated with" lines: leave that
rejection as it is. Drop the now-unused old-name identity table entry only if it is trivial and all tests stay green.
Requiring the trailers in the gate is NOT in scope. Append-only history files (old HANDOFF sections, old prompts) stay.

## Gates, at the end and before each commit that touches code
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
`cargo xtask roadmap --check`, `python3 -I scripts/corpus/test_corpus.py`, the native engine tests (item 1 changes the
lockfile patch), and the full image differential (the corpus script and the lockfile changed; expect 18 images,
20658 checks):
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
python3 -I scripts/corpus/corpus.py check /var/tmp/bcw/images/corpus /var/tmp/bcw/oracle-target/release/bcachefs \
  $CARGO_TARGET_DIR/debug/bcw $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe \
  scorecard/corpus-results.toml /var/tmp/bcw/writer-target/release/bcachefs
```
No device is needed anywhere: do not run scripts/realdev.sh run.

## Finish
New top HANDOFF.md section (one only): Done per item with the evidence, Open, Verify (exact commands and results; include
the cargo audit output summary), Commits, Next step (cleanup session B, which the manager starts separately). One devlog
entry. Leave the tree committed. Do not push. Final message: what changed per item, gate results with numbers, what is
still open, any question as NEED_MANAGER.
