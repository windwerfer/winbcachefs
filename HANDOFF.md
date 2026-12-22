# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  85b09c3 (S1 to S5 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- Both repositories were pushed on 2026-12-22 (`ccaea35` here, `85b09c3` there). To push now: `bcachefs-test-images`
  (`docs/engine-findings.md`) first, then this one.
- Two manager sessions on two accounts take turns with `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)).
  `hold` runs in a real session since 2026-12-22; ending at a limit, and `wait`, have only run in tests.
- The nightly canary goes red once this is pushed: on 2026-12-22 the patch series did not apply on upstream master.
  `scripts/ci-findings.py` shows such failures; run it daily.

## Exact next step
Running on 2026-12-22, one worktree each under `/var/tmp`:
- `lost-data`: `bcw` must not end with exit 0 when the engine dropped damaged keys (section 2 of the
  [backlog](docs/agents/backlog.md)).
- `fuzz-checksums`: the repaired fuzz targets are finished; now the four engine panics they and the hostile images showed.
  Do not merge before those are fixed: the daily fuzz job would go red.

Then a separate review of both, `scripts/verify.sh 1` once, the status in `engine-findings.md`, longer runs in `fuzz.yml`,
the series on upstream master, the new images (section 1), and B1 of the [kit plan](docs/agents/plan-alpha-kit.md).

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
