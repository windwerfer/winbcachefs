# Session hang2: fix the Wine exit hang (TerminateProcess and a complete settle())

Goal (owner decision, 2026-12-18 15:44 CET): implement **both** fix options from hang1: option 1 (B, end the process
with `TerminateProcess`) and option 2 (A, complete `settle()`). Done means: the regression test fails before the fix
and passes after it, `scripts/wine-exit/repro.sh` shows 0 faults and 0 skips in 600 runs, the hostile run on main
meets its floor, and all gates pass.

Read first: HANDOFF.md (top, session hang1), docs/agents/wine-exit-hang.md (root cause, fix options, the test that
fails before the fix, costs), docs/agents/wine-exit.md, docs/agents/layout.md (how the patch series is built),
AGENTS.md. The experiment diff of option B is kept at /var/tmp/hang1/experiment-term.diff; use it as a reference,
not as something to apply blindly (it relaxed `unsafe_code` in a throwaway copy).

## Work on main
1. **Option A:** `bcw::engine::settle()` adds upstream's `util::maybe_rcu_alloc::barrier()` before its RCU barrier,
   and keeps the RCU barrier. bcw code only. Do **not** change upstream's shared `linux_user` kthread/workqueue code;
   if closing A's remaining gap seems to need that, leave it and note it under "For the owner".
2. **Option B:** one function in `os/windows_user` that flushes Rust's stdout and stderr, then calls
   `TerminateProcess(GetCurrentProcess(), code)`. Its `unsafe` lives only there (FFI). bcw's `main()` calls it on
   Windows instead of `std::process::exit`, for every exit path, keeping the same exit codes. Keep the patch series
   consistent: changes to `os/windows_user` go into the right patch in patches/ (regenerate it the way layout.md
   describes), so `scripts/apply-patches.sh` on a clean tree reproduces bcachefs-tools/. Record the new unsafe site
   where the unsafe report records them.
3. **Regression test:** a child-process test in the style of `os/windows_user/exit_tests.rs`, under
   `WINEDEBUG=warn+heap`, as described in wine-exit-hang.md. Show that it fails on the code before the fix and
   passes after it, and record both results.
4. **Measure:** `scripts/wine-exit/repro.sh 600` with the settings hang1 used (`warn+heap,warn+sync`), target 0 faults
   and 0 skips (before: 11 and 81). Compare output and exit codes with the old build on one image and on a missing
   image. Then run the hostile corpus through corpus.py's own runner on main.
5. Update docs/agents/wine-exit-hang.md with the fix as implemented and the measurements. Top of HANDOFF: result in
   plain words, measurements next to hang1's baseline, verify results, commits, "For the owner", exact next step.
   Devlog line.

Commit A and B as separate commits (one per change), plus the records commit.

## Verify before each commit
`cargo xtask ci` exit 0 and `cargo xtask verify` ok (kit self-test 33 of 33), recorded in HANDOFF next to hang1's
results. Rebuild the Windows binary before measuring. Any check that could not run is reported as "not run".
If the hostile check still trips, report the numbers; do not rerun until clean.

Stop rule: if a blocking decision comes up (for example a change to upstream code seems needed, or B changes
output or exit codes), stop cleanly and write `NEED_MANAGER` in HANDOFF with the question, the options and a
recommendation.

## Rules
Path-limited commits. git status clean at the end. No push, no force-push, no tag moves. No SD or NVMe writes, no VM,
no sudo. Never edit scripts/run-gated.sh. Do not change .devcontainer/. Do not touch branch upstream-trial or
/workspace/neurofeed. Minimal diff to upstream code.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
