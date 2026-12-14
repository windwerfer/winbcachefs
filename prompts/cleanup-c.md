# Task: cleanup session C, "checks" (C1 and C2; one or two sessions)

Work in /workspaces/winbcachefs (the dev container) on branch main, on top of the local commits (the NVMe test drive
work, up to 09c818c). Do not push (the container cannot; the owner Thomas pushes himself). Do not touch /vm. Never sudo,
never install system packages (cargo install into the user's dir is fine). Never rewrite history. Leave untracked files
that are not yours alone. Do NOT edit scripts/run-gated.sh: it is the watchdog that runs you. Real-device writes are not
part of this session: do not run scripts/realdev.sh run. Do not start C3 or session D.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
Commit after every finished item, in small logical commits; keep the top HANDOFF.md section current as you go (Done,
State, exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Be economical.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>" (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). Every commit
message ends with a blank line and exactly these two trailers:
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
No Co-authored-by or "Generated with" lines. Commit path-limited (git commit -- <paths>). Never `git commit -a` or
`git add -A`. Do not invent results: what is not proved is written as not proved.

## Basis
docs/agents/cleanup-plan.md: point 7 (duplicates D2-D13), point 6 (reused Linux files), point 9 (Windows CI) and the
"Proposed sessions" row C. Also docs/agents/shortcut-audit.md for the D and E items. No CI fix is pending: all GitHub
workflows are green on ad5489c (Fuzz included).

## C1: remove the duplicates (plan point 7), one commit per item where sensible
Work through D3, D4, D5, D6, D8, D9, D11, D12, D13 as the table proposes. Check each first: some may already be done by
earlier sessions (D7 in session A, D10 and E7 in session B). D2 stays as it is (decision 4), watched by C2's "followed"
list. If an item turns out not to be worth doing or not as described, leave it and say why in HANDOFF. D4
(`scripts/port-tests.sh native|wine|bcw|corpus`, called by CI and verify.sh) and D11 (composite action `setup-port`, the
toolchain version from rust-toolchain.toml) change workflows: keep behaviour identical, and say in HANDOFF that only a
push proves them on GitHub. Keep the corpus results and the recorded counts unchanged.

## C2: `cargo xtask reused OLD NEW` (plan point 6)
Implement it as designed: *reused* files read from the `.d` file of the windows-gnu build (nested modules included, no
hand-kept list); *followed* files from a short table in xtask, each with our counterpart (including the D2 files
`linux_user/{blkdev,compress,keyring,stacktrace,module}.rs`, `futex/user.rs`, `fs/util/prompt/userspace.rs`); output in
Markdown: every such file changed between OLD and NEW, with commit count, lines and subjects. Run on the clone. Add it to
the canary (pin to master, in the job summary, informational, must not make the canary red) and document its use in a
pin bump (docs/agents/layout.md). The plan also says the canary runs the Wine engine tests on master: do that only if
it stays within this session's budget and cannot turn the canary red; otherwise list it as open. Unit tests on a sample
`.d` file and a two-commit git fixture: a changed nested file is listed, an unrelated one is not. Upstream diff: none.

## Not in this session
C3 (plan point 9: Windows CI `port-windows` for gnu and msvc with a corpus bundle) needs pushes by the owner to be
verified on real Windows runners. It is the next session.

## Gates, at the end and before each commit that touches code
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
`cargo xtask roadmap --check`, `python3 -I scripts/corpus/test_corpus.py`. If scripts/corpus, scripts/verify.sh, the port or
bcw changed: the full image differential (expect 18 images, 20658 checks) and the tests that scripts/verify.sh phase 1
runs (native and Wine engine tests, console test, bcw tests and builds, the windows-gnu check). If crates/rcu-model is
affected, `(cd crates/rcu-model && cargo test --locked)`. The corpus check:
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
python3 -I scripts/corpus/corpus.py check /var/tmp/bcw/images/corpus /var/tmp/bcw/oracle-target/release/bcachefs \
  $CARGO_TARGET_DIR/debug/bcw $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe \
  scorecard/corpus-results.toml /var/tmp/bcw/writer-target/release/bcachefs
```

## Finish
New top HANDOFF.md section (one only): Done per item with evidence, Open, Verify (exact commands and results), Commits,
Next step (C3). One devlog entry. Leave the tree committed. Do not push. Final message: what changed per item (lines
removed or added), gate results with numbers, what is still open, any question as NEED_MANAGER.
