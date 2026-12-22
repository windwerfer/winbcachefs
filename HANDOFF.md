# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  85b09c3 (S1 to S5 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- Pushed on 2026-12-22: `ccaea35` here, `85b09c3` in `bcachefs-test-images`. **The owner waits with the next push here until
  the manager says so.** `backup-lost-data-1222` holds that branch before its commits got their `Assisted-by` line: delete it
  after the merge.
- Merged and reviewed on 2026-12-22, not pushed: `fuzz-checksums` (patches 0006 to 0012, repaired fuzz targets, longer `fuzz.yml`).
  Its findings and corpora are in `/var/tmp/bcw/fuzz-keep`.
- For the reports to upstream: our patches for damaged btree roots (0007, 0010 to 0012) were reviewed on 2026-12-22 and found right
  (E8 in `engine-findings.md`, G7). The queue in `../bcachefs-upstream-reports/README.md` still calls them "not reviewed".
  Only the manager who keeps that folder changes it (owner); the other one reads it and enters new engine bugs in `engine-findings.md`.
- One manager works here since 2026-12-22 (owner); the other account's manager works on androidbcachefs and no longer takes
  the turn here. `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)) still guards it: `take`, `hold`, `release`.
- The nightly canary goes red once this is pushed: on 2026-12-22 the patch series did not apply on upstream master.
  `scripts/ci-findings.py` shows such failures; run it daily.

## Exact next step
Two branches with a worker each since 2026-12-22, 18:25, one worktree each under `/var/tmp`:
- `lost-data` (`bcw` reports damage; `export` goes on and ends with a summary). Reviewed: merge after fixes. The worker fixes the
  findings: unread files come before skipped links in the summary; no "all are listed" after an early stop; the name of the list
  file; `as_elsewhere` in `corpus.py` accepts too much; the state after a torn journal entry is not compared. Reproductions:
  `/var/tmp/review-lost`.
- `btree-loop` (a new engine patch: a damaged child pointer makes a walk run for ever, G7). Reproduction:
  `/var/tmp/review-fuzz/r2/img/hang-child-pointer-dup.img`. It needs a separate review before the merge.

**Right after `btree-loop` is merged:** correct the message of patch 0005. It says that a bit flip in a superblock copy is enough;
that holds only for an image without a superblock checksum, else the checksum must be made again (E2 in `engine-findings.md`, which
is corrected). Amend the commit in `bcachefs-tools/`, then `scripts/export-patches.sh`; the engine tree must stay the same.

Then: rebase and merge both, `scripts/verify.sh 1` once over everything, floors (`lost_data`, `hostile_wrong`), E3 and E9 in
`../bcachefs-test-images/docs/engine-findings.md`, tell the owner to push (`bcachefs-test-images` first).
After that the [backlog](docs/agents/backlog.md): `--rescue`, upstream master, new images, the kit. The daily look at
GitHub's jobs (`scripts/ci-findings.py`) needs a timer in the new manager's session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
