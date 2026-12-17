# Session up1b: continue the upstream trial (build, test, procedure)

Continuation of session up1 (brief 69474d5), which the usage watchdog stopped at 07:55 CET on 2026-12-17 after
item 1. This is a new session: read the top of HANDOFF.md and docs/agents/upstream-trial.md on branch
`upstream-trial` first, then prompts/up1.md (the original brief; its rules still apply).

## Where to work
Worktree `/var/tmp/up1/wt`, branch `upstream-trial`, currently at 294f8b5 (9555ff2 = series rebased on upstream
master 66f0d49, v1.40.2; 294f8b5 = up1 records). It has its own `bcachefs-tools/` clone on branch `windows-user`.
Use `CARGO_TARGET_DIR=/var/tmp/up1/target`. All commits of this session go on `upstream-trial`, path-limited.
Do not change main, do not merge, do not push.

State left by up1: item 1 done (8 patches clean, 0001/0005 merged by 3-way, 0002/0004/0014 fixed by hand, 0003
redesigned for upstream's unbounded percpu slots). Nothing built or tested yet. `UPSTREAM` still names 11c35f7,
so `scripts/apply-patches.sh` on the branch does not match `patches/` until item 3. That is expected.

## Items (commit after each logical step; keep docs/agents/upstream-trial.md current so a stop is resumable)
2. Build and test on the new base, in this order, recording each result:
   - Linux: `cd bcachefs-tools && cargo check -p bcachefs-kernel`.
   - Windows: `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel`. Expect os/windows_user to need
     upstream's new os items (e.g. sched's `memalloc_flags_save/restore`, `ThreadRef`); see
     `cargo xtask reused 11c35f7 66f0d49`. Adapt os/windows_user minimally, same intent, no shortcuts.
   - The Linux oracle, `scripts/port-tests.sh wine`, `cargo xtask ci`, `cargo xtask verify`.
   For every failure record what failed, the fix, and whether "upstream changed behaviour/format" or "our patch
   needed adapting". Regenerate `patches/*.patch` from the fixed tree. Note any on-disk format version change and
   what it means for W1 and the real-Windows kit.
3. Update `UPSTREAM` on the branch to the new base only if everything in item 2 passes. If not, leave it and say
   exactly what fails.
4. Write docs/agents/upstream-update.md: the repeatable update procedure (commands, order, checks) and the
   measured effort (conflicts per patch, time spent, what will likely conflict again). Update the top of HANDOFF.md:
   the result in plain words, what Thomas decides (merge the branch or not), devlog entry, ROADMAP sessions row.

## Rules and gates
Gates pass before each commit where the branch state allows; if the new base cannot pass yet, commit the record
anyway and say exactly what fails. Leave main's checkout and main's bcachefs-tools/ (still at the pin) untouched.
At the end, make sure main's checkout is on main and run `cargo xtask verify` there. Remove the worktree only once
the branch is fully committed; otherwise leave it. git status clean at the end.
No SD or NVMe writes, no VM, no push, no sudo, never edit scripts/run-gated.sh, do not change .devcontainer/.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
