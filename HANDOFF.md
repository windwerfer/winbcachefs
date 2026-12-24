# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-23 at ae7ec54: 26488 of 26488 checks, hostile 640 of 640 clean, 0 wrong.
- **Pushed by the owner on 2026-12-23:** `main` 6ba3432 and `bcachefs-test-images` a219516. That one has newer local commits
  (engine findings): they go with the next push. The nightly canary is red until the series applies on upstream master (backlog, section 0).
- 2026-12-23, evening: the SSD behind `/var/tmp` dropped out and the container was restarted. It is back; read in full, no error counted. Builds, the corpus
  and scratch folders are on it, commits are in this clone. If it drops out again: stop, and tell the owner.
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- The three ports share rules and knowledge in `../bcachefs-shared` (local, no remote): damaged files, the rescue design, cloud computers,
  file exchange, questions, the Linux test VM. Only the owner changes rules there.
- The managers' names (owner): Windy here, Andy for androidbcachefs, BigMac for macosbcachefs (paused).
- `../bcachefs-upstream-reports` is kept by Andy: read only here. New engine bugs go into `engine-findings.md` in `../bcachefs-test-images`.
- `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)) guards the turn: `take`, `hold`, `release`.

## In work
- **`export --rescue` is merged** (2026-12-24, reviewed twice, all findings fixed). Native: corpus 26653 of 26653, hostile 640 clean, 1200 damaged copies
  without a wrong file under its own name. **Waiting for `scripts/verify.sh 1`** (log `/var/tmp/bcw/full.log`); not pushed.
- Once, with a worker's own environment instead of `scripts/env.sh`, `bcw.exe` under Wine ended with "free(): invalid pointer" in 16 of 16 kit checks. Not explained.
- The owner's idea, `proposed` in `../bcachefs-shared/reader-behaviour.md`: a mode "Like Linux", perhaps `--trust-index`. After the push of `--rescue`.
- Notes for a later question to upstream: `../bcachefs-shared/one-index-copy.md`. Sent only on the owner's word.

## Exact next step
1. Read the result of `scripts/verify.sh 1`, record it (floor of `lost_data`: 5, now 10), fill in the Windows column in `reader-behaviour.md`.
2. Tell the owner to push: `bcachefs-test-images` first. After the push the owner opens a new manager session.
3. With the next commit on `main`: the cloud trial, its fuzzing (70,953 inputs, nothing found) and the web folder in `cloud-jobs.md` and `hardening.md`; the
   advice "rescue your files first, repair only a copy" in the message and the guide.
4. Then: a stick not removed safely, `bcw check`, and the [backlog](docs/agents/backlog.md), section 2 on. The cloud's next job, after the push: 640 hostile variants.
   The daily look at GitHub's jobs (`scripts/ci-findings.py`) needs a timer in each new session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
