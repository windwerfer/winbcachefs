# Task: make the Fuzz workflow green (one session, on the box)

Work in /workspace/bcachefs-windows (the cloud box) on branch main, at 80f7cc8 = origin/main. Do NOT push: the manager
pushes after review. Never force-push, never rewrite history, never move tags. Never touch /workspace/neurofeed.
Do NOT edit scripts/run-gated.sh: it is the watchdog that runs you. Build output goes under /var/tmp
(for example CARGO_TARGET_DIR=/var/tmp/boxci/tools). No sudo.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
Commit after every finished step; keep the top HANDOFF.md section current; leave half-done work uncommitted and listed
in HANDOFF; never `git stash`. Be economical.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>" (set in the repo-local git config). Every commit message ends with a blank line and exactly:
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
No Co-authored-by or "Generated with" lines. Commit path-limited (git commit -- <paths>). Never `git commit -a` or `git add -A`.
Do not invent results: what is not proved is written as not proved.

## The problem
The Fuzz workflow (.github/workflows/fuzz.yml, runs-on ubuntu-24.04) fails on GitHub every night since at least 8 Dec,
and again on a manual run on 80f7cc8 today (run 49225825464). It fails in the step "Seed images":
```
python3 -I fuzz/seed.py bcachefs-tools/target/release/bcachefs "$RUNNER_TEMP/seeds"
subprocess.CalledProcessError: Command '['bcachefs-tools/target/release/bcachefs', 'format', '--compression=zstd',
  '--source=/home/runner/work/_temp/seeds/trees/small', '/home/runner/work/_temp/seeds/clean.img']' returned non-zero exit status 1.
```
fuzz/seed.py format_image (around line 78) calls subprocess.run(cmd, check=True, capture_output=True), so the tool's
stderr never reaches the log. On this box the same seed.py run succeeds and writes all five seeds, so the failure is
specific to the GitHub runner. The oracle is the patched bcachefs-tools built by the workflow after scripts/apply-patches.sh.

## Steps
1. Make seed.py surface the failure: when format (or any tool call) fails, print the command, exit code, stdout and
   stderr to the log before failing. Keep it small and clean. Commit this alone, so the manager can push it and read
   the runner's error from the next Fuzz run. Gates: `cargo xtask ci`, `cargo xtask verify`, run seed.py locally.
2. Then look for the runner-specific cause without guessing wildly: read fuzz/seed.py and scripts/corpus/trees.py,
   compare with how scripts/corpus builds its images (the corpus job passes on the runner), and think about what differs
   on the runner (paths under RUNNER_TEMP, file ownership, the environment, image size 32 MiB, permissions). If the cause
   can be established with evidence, fix it properly. If it cannot be established before the log of step 1 is known,
   stop after step 1 and say so in HANDOFF and in your final message (NEED_MANAGER is fine): the manager will push,
   re-run Fuzz and resume you with the log.
3. If you fix it, prove it locally (seed.py writes all seeds, the fuzz targets build if feasible) and run the gates.

## Gates
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`,
and `python3 -I fuzz/seed.py <oracle> <dir>` with a release build of the patched bcachefs (built under /var/tmp).

## Finish
New top HANDOFF.md section: Done, Open, Verify, Commits, Next step. One devlog line. Tree committed. Do not push.
Final message: what changed, gate results, what is open.
