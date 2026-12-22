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
Two branches, one worktree each under `/var/tmp`, both clean. Their workers were stopped on 2026-12-22 at the usage limit,
shortly before their reports. Brief a fresh worker for the rest of each; at most two workers at once (4 cores).
- `lost-data` (`bcw` reports damage; `export` goes on and ends with a summary). All points of the second review and the summary
  are committed. **Left:** the native corpus check failed at 16:07 in `journal: the newest entry's header wrong` (exit 6, want 0):
  the check built an image whose replay began too late. The last commit corrects the check; its unit tests pass, the
  corpus check has not run on it. Then: all rows natively, the 640 variants, 1000 random ones (scripts of the review in
  `/var/tmp/review-export`), `ci`, `verify`. Read its new entry in G7, "Torn, but exit 6": is it right to leave it open?
- `fuzz-checksums` (repaired fuzz targets, engine patches 0006 to 0012, longer `fuzz.yml`). `ci`, `verify` and the native corpus check
  passed at 16:15 to 16:25; the 15 minutes of `btree_node` were cut off after 9 without a finding. `journal` found one
  timeout (`/var/tmp/fuzz-checksums/findings/journal-timeout`), answered by dab33b5. **Left:** `journal` again on that commit,
  `btree_node` in full, the fuzz crate's tests, the documents (G7, G18, `hardening.md`, devlog: check what is missing).

Then: a short review of what is new in each (0010 to 0012, 0007's change, `export`'s summary; nobody has reviewed these), the
`Assisted-by` line on the older commits, `fuzz-checksums` merged first and `lost-data` rebased on it, `scripts/verify.sh 1` once over
both, floors (`lost_data`, `hostile_wrong`), the statuses in `../bcachefs-test-images/docs/engine-findings.md`, tell the owner to
push. After that the [backlog](docs/agents/backlog.md): `--rescue`, upstream master, new images, the kit. The daily look at
GitHub's jobs (`scripts/ci-findings.py`) needs a timer in the new manager's session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
