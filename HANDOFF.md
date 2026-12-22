# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  85b09c3 (S1 to S5 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- To push (2026-12-22): `bcachefs-test-images` (three commits, S5) first, then this repository. CI on GitHub is green
  at c7eb11e.
- Two manager sessions on two accounts take turns ([decision](docs/agents/decisions.md), 2026-12-22). The script for it is
  not built yet: until then the owner says who works. The first manager stopped on 2026-12-22 at its usage limit, with
  no worker running and no worktree left.

## Exact next step
Item 0 of the [backlog](docs/agents/backlog.md): the script with which two managers take turns. It does not wait for the
owner. Then B1 of the [kit plan](docs/agents/plan-alpha-kit.md), once its open question is answered. Adopting the new
images waits for the push of `bcachefs-test-images`.

## Open questions to the owner
1. Is W7 `yes` when all 640 hostile variants pass on the real PC (recommended, with the limit written into the row)?
2. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
