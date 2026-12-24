# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on a real Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on 2026-12-24 at 469f003: 26674 of 26674 checks, hostile 640 of 640 clean, 0 wrong.
- GitHub: the manager pushes itself since 2026-12-24 (AGENTS.md section 4); compare with `git ls-remote origin main`. `bcachefs-test-images` is up to date there (b4fbb21).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- Kept outside this repository, in `../bcachefs-shared` if it is there: the owner's set-up and how the manager works here
  (`windows-setup/`), and the rules the three ports share (damaged files, the rescue design). Only the owner changes rules there.
- What we find in the shared engine is noted outside this repository until it is reported upstream (decision 2026-12-24). The first report is being
  prepared; the owner sends it.

## In work
- Nothing is running. `export --rescue` is finished: reviewed twice, all findings fixed, a Windows-only panic fixed in patch 0015. Not tried on real Windows.
- The owner's idea, `proposed` in `../bcachefs-shared/reader-behaviour.md`: a mode "Like Linux", perhaps `--trust-index`. After the push of `--rescue`.
- Notes for a later question to upstream: `../bcachefs-shared/one-index-copy.md`. Sent only on the owner's word.

## Exact next step
1. A new manager session starts. Look at the CI run of the last push.
2. **E17** (backlog, section 2): is `bcw` affected? If so, fix it first: a wrong file under its own name.
3. The advice "rescue your files first, repair only a copy" in the message and the guide; then a stick not removed safely, `bcw check`, and on in the
   [backlog](docs/agents/backlog.md), section 2.
4. In the Linux VM, a small test: what does `bcachefs scrub` do with a damaged index block on a single disk? Does it say so, or write it again with a valid
   checksum? The answer goes into `reader-behaviour.md`.
5. On a second computer, after the push: the 640 hostile variants natively, then a try with Wine.
   The daily look at GitHub's jobs (`scripts/ci-findings.py`) needs a timer in each new session.

## Open questions to the owner
1. Not urgent: which drive replaces the retired first test drive as the correctness drive?

## Uncommitted work
None.
