# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on a real Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on 2026-12-24 at f50c205: 26681 of 26681 checks, hostile 640 of 640 clean, 0 wrong. The run before it, at ac15b3a, failed on one
  variant that our own rule allows; `corpus.py hostile` knows the rule now (log/devlog.md).
- `main` was pushed at 54c1c52 on 2026-12-25 and GitHub's CI is green there, on Windows too; the two Windows jobs gate now.
- GitHub: the manager pushes itself since 2026-12-24 (AGENTS.md section 4); compare with `git ls-remote origin main`. `bcachefs-test-images` is up to date there (b4fbb21).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- Kept outside this repository, in `../bcachefs-shared` if it is there: the owner's set-up and how the manager works here
  (`windows-setup/`), and the rules the three ports share (damaged files, the rescue design). Only the owner changes rules there.
- What we find in the shared engine is noted outside this repository until it is reported upstream (decision 2026-12-24). The first report was sent by the owner on
  2026-12-24, issue 1312 of bcachefs-tools. Look for an answer daily; only the owner answers; the next report waits for it.

## In work
Nothing runs: all workers were stopped on 2026-12-25 for a restart. Details and the review's findings: `../bcachefs-shared/windows-setup/resume-2026-12-25.md`.

- Branch `kit` (`/var/tmp/kit/wt`, contains `advice`): the alpha kit, B1 to B3 done and reviewed; its trial in the Windows VM (B4) was cut off.
- Branch `torn-write` (`/var/tmp/torn-write/wt`): the note "This disk was not removed safely", with the time of the last mount; last tests and documents open.
- Branch `join` (`/var/tmp/join/wt`): `kit` and `bcw check` together. A review found cases in which `check` says "no damage found" without knowing it; to be fixed here.
- The newest commit of `kit` and of `torn-write` holds open documents ("wip"): take it back with `git reset --soft HEAD~1` and commit it properly.
- Merged or contained elsewhere, can be removed after a look: the worktrees `old-inode`, `advice`, `check`.

## Exact next step
1. See that `/var/tmp` is the external drive (`findmnt /var/tmp`) before any build. Set the timers again (resume note).
2. Finish `kit` (B4) and `torn-write`, fix `bcw check` on `join`; one worker each, no more at once.
3. All of it together on one branch, one `scripts/verify.sh 1`, merge, push, look at the CI. A next job for the cloud computer.
4. **The alpha kit** ([plan](docs/agents/plan-alpha-kit.md)) built from the merged commit, passed in the VM; then tell the owner, who runs it once on the real Windows PC.
5. Then `--rescue --ignore-checksums` and a progress display ([backlog](docs/agents/backlog.md), section 2); the series on upstream's master (section 0).

## Open questions to the owner
1. Not urgent: which drive replaces the retired first test drive as the correctness drive?

## Uncommitted work
None.
