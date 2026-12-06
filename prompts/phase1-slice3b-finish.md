# Task: phase 1, slice 3b, finish: shortcut audit, quality review, hostile rerun (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool. Do not start or touch the WinFsp licence document
(docs/winfsp-licence.md): the manager checks it online himself.

An interactive `claude rc` session may use this same folder. Leave uncommitted changes you did not
make alone and mention them in HANDOFF. Do not kill other processes or tmux sessions.

**This session runs under a usage watchdog and may be stopped at any moment.** Commit after every
finished step, in small logical commits; keep the newest HANDOFF.md section current; leave
half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not manage usage yourself
and do not touch scripts/run-gated.sh. Doc bookkeeping is capped: one HANDOFF section (edit the
top one, do not add new ones) and one devlog entry, no revision tables.

## Read first
HANDOFF.md: ONLY its top note ("Update after the stop") is current. The "Uncommitted" section below
it is out of date: everything it lists was committed (9b033a3, 3ede293, 96b8b55 and the CI fixes up
to 5bbf767, all green on GitHub). The tree is clean at 0d0d0a1. Then prompts/phase1-slice3b.md (the
full brief; its steps D and E, rules, environment, local gates and the owner's quality direction
apply unchanged), docs/contracts/code-quality.md, AGENTS.md, docs/agents/{claude-loop,decisions,layout}.md,
log/devlog.md.

Do only what is still open, in this order:

1. **D: shortcut audit and comment cleanup** exactly as step D of prompts/phase1-slice3b.md says
   (whole port: crates/, xtask/, fuzz/, os/windows_user, scripts/, workflows, the patch series;
   copy-paste, hacks without a recorded reason, TODO-papering, overly broad `unsafe`, ignored
   errors, magic numbers, duplicated logic; the comment rule of docs/contracts/code-quality.md on
   our own code only). Fix the clear ones (one commit per fix or small group; gates run; behaviour
   unchanged), and list the rest with file, line, why, proposed fix and size in
   `docs/agents/shortcut-audit.md`. Known items: os/windows_user/prompt.rs trailing blank line
   (`git diff --check`, also "new blank line at EOF" when the patches apply: fix in the clone,
   re-export the patches, re-verify that the series applies on a fresh clone at the pin); futex.rs
   and sys.rs both wrap WaitOnAddress; the CI port-corpus job's Wine path hack; anything you find.
   If the series changes, state the new fresh-apply tree hash in the commit message.
2. **Hostile rerun on the final bcw.exe**, in the background (it costs no tokens): build the
   final bcw.exe, copy it to /var/tmp/bcw/hostile4/bcw.exe, then
   `WINEPREFIX=/var/tmp/bcw/hostile4/wineprefix WINEDEBUG=-all python3 -I -u scripts/corpus/corpus.py
   hostile /var/tmp/bcw/images/corpus-verify /var/tmp/bcw/hostile4/bcw.exe
   /var/tmp/bcw/hostile4/hostile-results.toml /var/tmp/bcw/hostile4/state.jsonl > /var/tmp/bcw/hostile4.log 2>&1 &`
   (about 50 min; start it BEFORE the long writing steps and make sure no code change after the
   copy invalidates it: if bcw changes later, say so). The manager collects the result if the
   session stops first; put the exact command and where the results are in HANDOFF. Do not start a
   second run if /var/tmp/bcw/hostile4/state.jsonl already has rows (a rerun resumes).
3. **E: quality review**: read-only, no code changes in this step. As in step E of
   prompts/phase1-slice3b.md: style, maintainability and elegance by the standard of what Kent
   Overstreet would accept upstream; concrete findings (file:line, what, why, suggested fix)
   ranked high, medium, low, with a short verdict; the upstream-facing series (patches/0001 and
   the windows_user parts touching upstream) most carefully. Save as `docs/agents/quality-review.md`
   and commit.

## Finish
HANDOFF.md top section updated (Done, Open, Verify, Commits, Next step), one devlog entry, docs/gaps.md
and scorecard if rows changed. Do not push. Final message: which steps are done, partial or open,
the shortcuts found and fixed, the top open quality-review points, any real question as
NEED_MANAGER (only for a real new question; the exact token only then).
