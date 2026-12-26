# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on a real Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on 2026-12-24 at f50c205: 26681 of 26681 checks, hostile 640 of 640 clean, 0 wrong. The run before it, at ac15b3a, failed on one
  variant that our own rule allows; `corpus.py hostile` knows the rule now (log/devlog.md).
- `main` is pushed; at 54c1c52 (2026-12-25) GitHub's CI is green, on Windows too; the two Windows jobs gate now.
- GitHub: the manager pushes itself since 2026-12-24 (AGENTS.md section 4); compare with `git ls-remote origin main`. `bcachefs-test-images` is up to date there (9b1699b).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- Kept outside this repository, in `../bcachefs-shared` if it is there: the owner's set-up and how the manager works here
  (`windows-setup/`), and the rules the three ports share (damaged files, the rescue design). Only the owner changes rules there.
- What we find in the shared engine is noted outside this repository until it is reported upstream (decision 2026-12-24). The first report, issue 1312 of bcachefs-tools, is fixed
  upstream (645484195b44 in `testing`, 2026-12-26) and closed; our patch 0005 stays until the pin holds the fix. The next report needs a script that shows it on upstream's newest code.

## In work
Since 2026-12-26, 06:30:

- Branch `join` (`/var/tmp/join/wt`), a worker: `kit` (but for its last commit, documents) and `bcw check`; fixes what the second review found (`/var/tmp/join/review2.md`) and the
  owner's decision of 2026-12-26 on a file's recorded space.
- Branch `torn-write` (`/var/tmp/torn-write/wt`, 7e903f1): the note "This disk was not removed safely", finished, gates passed. A reviewer examines it in `/var/tmp/review-torn` with the list
  `/var/tmp/torn-write/review-points.md`; known open: journals of more than 32 buckets, read errors in the search for the journal's head.
- Branch `kit` (`/var/tmp/kit/wt`): finished until the merge.
- The cloud computer is idle. Its report on the superblock: E21 to E24 in `../bcachefs-shared/engine-findings.md`, draft fixes to be tried here.
- The branches `advice` and `check` are contained in the others; delete them after the merge, with the worktree `/var/tmp/review-check/wt`.

## Exact next step
1. Fix what the review of `torn-write` finds. A short review of the fixes on `join`.
2. Both on one branch (they conflict in `engine.rs`, `lib.rs`, `report.rs`, `tests/read_only.rs`, `corpus.py`), then the review points of backlog section 2, one `scripts/verify.sh 1`, merge, push, look at the CI.
3. **The alpha kit** ([plan](docs/agents/plan-alpha-kit.md)) built from the merged commit, passed in the VM; then tell the owner, who runs it once on the real Windows PC.
4. The cloud's next job: what the patch series needs on upstream's newest code (backlog, section 0). Then `--rescue --ignore-checksums` and a progress display (section 2).

## Open questions to the owner
1. Not urgent: which drive replaces the retired first test drive as the correctness drive?

## Uncommitted work
None.
