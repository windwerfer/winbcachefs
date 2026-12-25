# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on a real Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on 2026-12-24 at f50c205: 26681 of 26681 checks, hostile 640 of 640 clean, 0 wrong. The run before it, at ac15b3a, failed on one
  variant that our own rule allows; `corpus.py hostile` knows the rule now (log/devlog.md).
- GitHub's CI is green, on Windows too; the two Windows jobs gate now.
- GitHub: the manager pushes itself since 2026-12-24 (AGENTS.md section 4); compare with `git ls-remote origin main`. `bcachefs-test-images` is up to date there (b4fbb21).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- Kept outside this repository, in `../bcachefs-shared` if it is there: the owner's set-up and how the manager works here
  (`windows-setup/`), and the rules the three ports share (damaged files, the rescue design). Only the owner changes rules there.
- What we find in the shared engine is noted outside this repository until it is reported upstream (decision 2026-12-24). The first report was sent by the owner on
  2026-12-24, issue 1312 of bcachefs-tools. Look for an answer daily; only the owner answers; the next report waits for it.

## In work
- Branch `advice` (`/var/tmp/advice/wt`): the advice "rescue your files first, repair only a copy" at the end of an export, and in the guide.
- Branch `torn-write` (`/var/tmp/torn-write/wt`): "This stick was not removed safely": first whether the engine's `read_entire_journal` gives right answers, then the message.
- Research in the Linux VM: what `bcachefs scrub` does with a damaged index node on a single disk. The answer goes into `../bcachefs-shared`.
- The cloud computer reads damaged images natively; its report is still to be read and checked (`../bcachefs-shared/windows-setup/cloud-jobs.md`).

## Exact next step
1. Look at the CI run of the last push. Take up the reports of the work above, review, merge, one full gate for all of it together, push.
2. **The alpha kit** ([plan](docs/agents/plan-alpha-kit.md), B1 to B5): the owner offered to run it on the real Windows PC and waits for the word. One run, once it passed in the VM.
3. `bcw check`, then `--rescue --ignore-checksums` ([backlog](docs/agents/backlog.md), section 2); then the series on upstream's master (section 0).
4. The owner's idea "Like Linux", perhaps `--trust-index`, is `proposed` in `../bcachefs-shared/reader-behaviour.md`; ask before building it.

## Open questions to the owner
1. Not urgent: which drive replaces the retired first test drive as the correctness drive?

## Uncommitted work
None.
