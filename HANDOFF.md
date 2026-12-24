# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-24 at c05b320: 26668 of 26668 checks, hostile 640 of 640 clean, 0 wrong.
- GitHub: `main` is at 6ba3432. **Ready to push, told to the owner on 2026-12-24:** this repository; `bcachefs-test-images` is up to date there (b4fbb21).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- 2026-12-23, evening: the SSD behind `/var/tmp` dropped out and the container was restarted. It is back; read in full, no error counted. Builds, the corpus
  and scratch folders are on it, commits are in this clone. If it drops out again: stop, and tell the owner.
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- The three ports share rules and knowledge in `../bcachefs-shared` (local, no remote): damaged files, the rescue design, cloud computers,
  file exchange, questions, the Linux test VM. Only the owner changes rules there.
- The managers' names (owner): Windy here, Andy for androidbcachefs, BigMac for macosbcachefs (paused).
- `../bcachefs-upstream-reports` is kept by Andy: read only here. New engine bugs go into `engine-findings.md` in `../bcachefs-test-images`.
- `scripts/manager-turn.sh` ([how](docs/agents/manager.md#taking-turns)) guards the turn: `take`, `hold`, `release`.

## In work
- Nothing is running. `export --rescue` is finished: reviewed twice, all findings fixed, a Windows-only panic fixed in patch 0015. Not tried on real Windows.
- The owner's idea, `proposed` in `../bcachefs-shared/reader-behaviour.md`: a mode "Like Linux", perhaps `--trust-index`. After the push of `--rescue`.
- Notes for a later question to upstream: `../bcachefs-shared/one-index-copy.md`. Sent only on the owner's word.

## Exact next step
1. The owner pushes; then a new manager session starts. Look at the CI run of that push.
2. **E17** (backlog, section 2): is `bcw` affected? If so, fix it first: a wrong file under its own name.
3. The advice "rescue your files first, repair only a copy" in the message and the guide; then a stick not removed safely, `bcw check`, and on in the
   [backlog](docs/agents/backlog.md), section 2.
4. In the Linux VM, a small test: what does `bcachefs scrub` do with a damaged index block on a single disk? Does it say so, or write it again with a valid
   checksum? The answer goes into `reader-behaviour.md`.
5. The cloud's next job, after the push: the 640 hostile variants natively, then a try with Wine.
   The daily look at GitHub's jobs (`scripts/ci-findings.py`) needs a timer in each new session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
