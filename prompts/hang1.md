# Session hang1: diagnose the Wine exit hang in the hostile corpus (diagnosis only, no fix yet)

Goal (owner, 2026-12-17): main's hostile gate (`hostile_clean`, floor 576) can fail today because bcw.exe sometimes
hangs at Wine process exit after its work is done. This session finds the root cause and proposes a fix. It does
**not** change product code; a separate session implements the fix the owner approves.

Read first: HANDOFF.md (top), docs/agents/wine-exit.md (the earlier -9 exit case and how it was traced),
docs/agents/upstream-trial.md and the up1b section of HANDOFF on branch `upstream-trial`
(`git show upstream-trial:HANDOFF.md`), which measured this hang: a page fault inside Wine at bcw.exe exit on some
zstd hostile variants; new build 3 in 75 runs, main's bcw.exe 4 in 74 runs, on the same images. up1b's logs and
crash images are under /var/tmp/up1/.

## Work on main's checkout, read-only for product code
1. Reproduce on main with main's own bcw.exe: the smallest loop that shows the hang (one variant, fresh Wine
   session per run, as wine-exit.md does). Record the rate.
2. Find the root cause: which threads exist at exit, what each is doing, where the page fault happens. Use the
   tracing approach from wine-exit.md (LD_PRELOAD shim, register and stack dumps, addr2line); no ptrace. Say
   whether it is the same lock cycle as wine-exit.md, a gap in `bcw::engine::settle()`, a zstd/decompression
   thread or buffer still alive at exit, or Wine itself. Mark guesses as guesses.
3. Write docs/agents/wine-exit-hang.md (or a new section in wine-exit.md): symptom, reproduction command, rate,
   root cause with evidence, and 1-3 fix options with their trade-offs and your recommendation. A fix must be real
   (no retry, no longer timeout, no rerunning until clean, no lowered floor).
4. Top of HANDOFF: result in plain words, the options, "For the owner: which fix", exact next step.
   Devlog line.

Stop rule: if the cause cannot be found within reason, stop and write `NEED_MANAGER` in HANDOFF with what you
tried, what you saw, and the options for going on.

## Rules
Commit only docs, HANDOFF, devlog, and any tracing helpers under scripts/ that the docs reference (path-limited).
No change to crates/, patches/ or bcachefs-tools/. Main's gates must still pass (`cargo xtask verify` before the
last commit; if the hostile check trips on this very hang, say so with the numbers, do not rerun until clean).
git status clean at the end. No SD or NVMe writes, no VM, no push, no sudo, never edit scripts/run-gated.sh,
do not change .devcontainer/, do not touch branch upstream-trial.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
