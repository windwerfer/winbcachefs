# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-23 at ae7ec54: 26488 of 26488 checks, hostile 640 of 640 clean, 0 wrong.
- **Ready to push, told to the owner on 2026-12-23:** first `bcachefs-test-images`, then this repository. After it the nightly canary is
  red and mails the owner, until the patch series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- The three ports share rules and knowledge in `../bcachefs-shared` (local, no remote): damaged files, the rescue design, cloud computers,
  file exchange, questions, the Linux test VM. Only the owner changes rules there.
- The managers' names (owner): Windy here, Andy for androidbcachefs, BigMac for macosbcachefs (paused).
- `../bcachefs-upstream-reports` is kept by Andy: read only here. New engine bugs go into `engine-findings.md` in `../bcachefs-test-images`.
- `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)) guards the turn: `take`, `hold`, `release`.

## In work
- **`export --rescue`**, branch `rescue`, `/var/tmp/rescue/wt`. Reviewed once: merge after fixes. The worker builds the fixes, then strict checking
  with the two kinds, then `--rescue` and `--rescue --all` ([decisions](docs/agents/decisions.md), 2026-12-23). The proof: the 1200 damaged copies of
  the review (`/var/tmp/review-rescue/flip2.py`) leave no wrong file under its own name; before, 53 copies did.
- **A Linux test VM** with upstream's kernel driver, in `../bcachefs-shared/linux-vm`, disks in `/vm/linux`. Its first test: what the driver does with
  damaged images by default, and whether `bcachefs fsck` repairs them.

## Exact next step
1. `rescue`: read the report, a separate review of the new parts, rebase, gates, merge, then `scripts/verify.sh 1` once. Then the Windows column in
   `reader-behaviour.md`.
2. After the owner's push: the cloud trial ([cloud-jobs](docs/agents/cloud-jobs.md)), with a test whether SSH gets out of there.
   Fuzzing there only when the owner says so.
3. Then the [backlog](docs/agents/backlog.md), section 2 on. A daily look at GitHub's jobs (`scripts/ci-findings.py`) needs a timer in
   each new manager's session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None on `main`. The branch `rescue` has uncommitted work of its worker.
