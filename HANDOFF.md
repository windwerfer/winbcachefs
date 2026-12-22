# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  85b09c3 (S1 to S5 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- Pushed on 2026-12-22: `ccaea35` here, `85b09c3` in `bcachefs-test-images`. **The owner waits with the next push here until
  the manager says so:** the commits after `ccaea35` up to `1848185`, and the older ones on both branches below, still lack
  the `Assisted-by` line; add it while they are not pushed (`git rebase --exec`), then merge.
- Two manager sessions on two accounts take turns with `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)).
  `hold` runs in a real session since 2026-12-22; ending at a limit, and `wait`, have only run in tests.
- The nightly canary goes red once this is pushed: on 2026-12-22 the patch series did not apply on upstream master.
  `scripts/ci-findings.py` shows such failures; run it daily.

## Exact next step
Two branches, one worktree each under `/var/tmp`. Look at `git log` and `git status` there first:
- `lost-data`: `bcw` reports damage, `export` goes on and ends with a summary. Reviewed twice; a worker closes the seven
  findings of the second review (`.incomplete` while writing, absurd sizes, missing device, gap in the journal, sigma, raw
  control characters, test gaps) and adds the summary the owner wants.
- `fuzz-checksums`: repaired fuzz targets, engine patches 0006 to 0009 (reviewed: 0006, 0008, 0009 are fine). A worker fixes two
  more panics in btree root entries (`cache/state.rs:166`, `btree/read.rs:1005`), finishes 0007, and makes `fuzz.yml` longer and its
  findings replayable. Not to be merged before that. Images: `/var/tmp/review-fuzz/findings/`.

Then: a short review of what is new in each, `fuzz-checksums` merged first and `lost-data` rebased on it, `scripts/verify.sh 1` once
over both, floors (`lost_data`, `hostile_wrong`), the statuses in `../bcachefs-test-images/docs/engine-findings.md`, tell the
owner to push. After that the [backlog](docs/agents/backlog.md): `--rescue`, upstream master, new images, the kit.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
