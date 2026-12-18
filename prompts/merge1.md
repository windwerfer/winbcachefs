# Session merge1: merge upstream-trial into main, carry the hang fix, bump UPSTREAM

Goal (owner approved, 2026-12-17: "fix the Wine exit hang first", then merge and bump): bring branch
`upstream-trial` (tip b1cbfad, upstream 66f0d49, v1.40.2) onto main (32d092f), together with the hang fix that
landed on main after the trial branched. Done means: UPSTREAM is 66f0d4964a367d006e91e6a592eef4785eec3de5, the
patch series applies cleanly, both the trial's superblock fix and main's hang fix are present, and all gates pass,
including the hostile corpus at 576 of 576.

Read first: HANDOFF.md (top, session hang2), docs/agents/upstream-update.md and the up1b section of HANDOFF on
`upstream-trial` (`git show upstream-trial:HANDOFF.md`), docs/agents/layout.md, AGENTS.md.

## Where to work
Work on a new branch `upstream-merge` created from main in a separate worktree (`git worktree add
/var/tmp/merge1/wt -b upstream-merge main`). Do not move main or `upstream-trial`. The manager checks the result,
then fast-forwards main.

## Steps
1. Merge `upstream-trial` into `upstream-merge`. A dry run (`git merge-tree --write-tree main upstream-trial`)
   shows conflicts in HANDOFF.md, docs/agents/layout.md, log/devlog.md and
   patches/0015-Cargo-Windows-dependencies-and-the-lockfile.patch. Resolve them by keeping both sides' content.
2. Patch numbering: the trial has 15 patches (its new 0005 is the superblock fix, its 0014 is raw disks, its 0015
   is Cargo). Main's hang2 added `0014-windows_user-end-the-process-with-TerminateProcess.patch` and renumbered
   Cargo to 0015. After the merge the series must be one consistent sequence with unique numbers: keep the
   trial's numbering, put the TerminateProcess patch after raw disks (0015), and Cargo last (0016). Update every
   doc that names patch numbers (layout.md, dependencies.md, others found by grep).
3. Port the TerminateProcess patch onto the trial's `os/windows_user` at 66f0d49 if it does not apply as is.
   Check that `settle()`'s `maybe_rcu_alloc::barrier()` (79527f8) survived the merge in crates/bcw/src/engine.rs
   and still compiles against upstream's API.
4. Bump UPSTREAM to 66f0d4964a367d006e91e6a592eef4785eec3de5. Rebuild bcachefs-tools from a clean pin with
   `scripts/apply-patches.sh` and confirm the tree matches what the build uses.
5. Verify: `cargo xtask ci` exit 0, `cargo xtask verify` ok (kit 33 of 33), the native and Wine test sets, bcw and
   bcw-wine, RCU, the corpus, and the hostile corpus through corpus.py's runner (576 of 576). Also the hang2
   regression test `os::exit_tests::exit_while_threads_free_never_faults` and `scripts/wine-exit/repro.sh 600`
   with `warn+heap,warn+sync` at 0 faults and 0 skips. Record each result next to hang2's and up1b's numbers.
   Rebuild the Windows binary before measuring. Any check that could not run is reported as "not run".
6. Top of HANDOFF on `upstream-merge`: result in plain words, conflict resolutions, the final patch list with
   numbers, verify results, commits, "For the owner", exact next step. Devlog line.

Stop rule: if a conflict needs a design choice, or the hostile run is not 576 of 576, stop cleanly and write
`NEED_MANAGER` in HANDOFF with the question, the options and a recommendation. Do not rerun until clean.

## Rules
Path-limited commits. git status clean at the end. No push, no force-push, no tag moves, no moving main or
upstream-trial. No SD or NVMe writes, no VM, no sudo. Never edit scripts/run-gated.sh. Do not change
.devcontainer/. Do not touch /workspace/neurofeed. Minimal diff to upstream code.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
