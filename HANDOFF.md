# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on a real Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- Last full gate: `scripts/verify.sh 1` on 2026-12-24 at f50c205: 26681 of 26681 checks, hostile 640 of 640 clean, 0 wrong. The run before it, at ac15b3a, failed on one
  variant that our own rule allows; `corpus.py hostile` knows the rule now (log/devlog.md).
- `main` is pushed; at 54c1c52 (2026-12-25) GitHub's CI is green, on Windows too; the two Windows jobs gate now.
- GitHub: the manager pushes itself since 2026-12-24 (AGENTS.md section 4); compare with `git ls-remote origin main`. `bcachefs-test-images` is up to date there (9b1699b).
  The nightly canary is red until the series applies on upstream master (backlog, section 0).
- The test images are pinned by `CORPUS` at 0a67790; newer rows wait in `../bcachefs-test-images` (backlog, section 1).
- Kept outside this repository, in `../bcachefs-shared` if it is there: the owner's set-up and how the manager works here
  (`windows-setup/`), and the rules the three ports share (damaged files, the rescue design). Only the owner changes rules there.
- What we find in the shared engine is noted outside this repository until it is reported upstream (decision 2026-12-24). The first report was sent by the owner on
  2026-12-24, issue 1312 of bcachefs-tools. Look for an answer daily; only the owner answers; the next report waits for it.

## In work
Paused on 2026-12-25 at 18:32 at the usage limit; both workers were stopped, nothing is lost. The review's findings: `../bcachefs-shared/windows-setup/resume-2026-12-25.md`.

- Branch `torn-write` (`/var/tmp/torn-write/wt`): the note "This disk was not removed safely". The native tests pass now (`jobs2.log` there); what made the first run
  abort is not written down yet. Open: the proof of patch 0014 (`@@PROOF@@` in gaps), `p/flips1`, the gates. Its newest commit is "wip", documents only: `git reset --soft HEAD~1`.
- Branch `join` (`/var/tmp/join/wt`): `kit` and `bcw check` together, clean; eight commits fix what the review found. Open: the last measurement of the rare abort
  (`abort2.log`), `corpus.py check` under Wine, the gates, the worker's report. It stands on 10da564; `kit` has one newer commit, documents only.
- Branch `kit` (`/var/tmp/kit/wt`): the alpha kit, B1 to B3 done and reviewed, tried in the VM cut to three rows, documents committed. Finished until the merge.
- The cloud computer: what the newest fuzz run on GitHub found; it has a draft fix and fuzzes it for an hour. Its report is read with `list_events`; check it here first.
  Its next job: what the patch series needs on upstream's newest code (backlog, section 0).
- The branches `advice` and `check` are contained in the others; delete them after the merge.

## Exact next step
1. Finish both branches (one worker each, briefed from the lines above). Review `torn-write` (patch 0014, the reader) and the fixes on `join`, by workers that did not write them.
2. All of it together on one branch, the review points of backlog section 2 on top, one `scripts/verify.sh 1`, merge, push, look at the CI.
3. **The alpha kit** ([plan](docs/agents/plan-alpha-kit.md)) built from the merged commit, passed in the VM; then tell the owner, who runs it once on the real Windows PC.
4. Then `--rescue --ignore-checksums` and a progress display ([backlog](docs/agents/backlog.md), section 2); the series on upstream's master (section 0).

## Open questions to the owner
1. Not urgent: which drive replaces the retired first test drive as the correctness drive?

## Uncommitted work
None.
