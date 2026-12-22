# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  aa73c5c (S1 to S4 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- Both repositories are pushed (2026-12-22), and the CI of 3d89994, red until then, passed on a rerun.
- The workflow is new since 2026-12-22 ([decision](docs/agents/decisions.md)); no manager session has used it yet.

## Exact next step
Backlog item 1, S5 of the shared test images, in a worktree of `../bcachefs-test-images`
([backlog](docs/agents/backlog.md)). It does not wait for the owner. Also check that CI is
green for the newest commit on GitHub.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
