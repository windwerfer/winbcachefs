# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  85b09c3 (S1 to S5 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- Pushed on 2026-12-22: `ccaea35` here, `85b09c3` in `bcachefs-test-images`. **The owner waits with the next push here until
  the manager says so.** Every commit that is not pushed has its `Assisted-by` line now, on `main` and on both branches;
  the branches `backup-*-1222` hold the state before that: delete them after the merge.
- Two manager sessions on two accounts take turns with `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)).
  `hold` runs in a real session since 2026-12-22; ending at a limit, and `wait`, have only run in tests.
- The nightly canary goes red once this is pushed: on 2026-12-22 the patch series did not apply on upstream master.
  `scripts/ci-findings.py` shows such failures; run it daily.

## Exact next step
Two branches, one worktree each under `/var/tmp`, both clean, finished and proved natively on 2026-12-22 (their last devlog
lines say what ran): `lost-data` at 9100efe and `fuzz-checksums` at a6fe68e. Each is with a review worker since 17:45,
scratch in `/var/tmp/review-lost` and `/var/tmp/review-fuzz`. If no review result is recorded here, start the reviews again.

Reviewed is what nobody had looked at: patches 0007 and 0010 to 0012, `export`'s summary, the changed corpus checks. Then: fix
the findings, `fuzz-checksums` merged first and `lost-data` rebased on it, `scripts/verify.sh 1` once over
both, floors (`lost_data`, `hostile_wrong`), the statuses in `../bcachefs-test-images/docs/engine-findings.md`, tell the owner to
push. After that the [backlog](docs/agents/backlog.md): `--rescue`, upstream master, new images, the kit. The daily look at
GitHub's jobs (`scripts/ci-findings.py`) needs a timer in the new manager's session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
