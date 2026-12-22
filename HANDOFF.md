# HANDOFF

Current state only, at most 60 lines, rewritten by the manager. History is in git and `log/devlog.md`.

## State
- The reader `bcw.exe` works under Wine, in the VM and on the owner's Windows PC. Stage: pre-alpha; W1, W5 and W7
  are still `partly` on a real PC ([ROADMAP](ROADMAP.md#stage-gates)).
- The test images come from `../bcachefs-test-images`, pinned by `CORPUS` at 0a67790. That repository's `main` is at
  aa73c5c (S1 to S4 done).
- Last full gate: `scripts/verify.sh 1` on the box on 2026-12-21, 26404 of 26404 checks, hostile 640 of 640 clean.
- **CI on `main` is red** (3d89994): four jobs cannot fetch the `CORPUS` pin, because `bcachefs-test-images` on
  GitHub is still empty. Nothing in the code is known to be wrong. It needs question 1.
- The workflow is new since 2026-12-22 ([decision](docs/agents/decisions.md)); no manager session has used it yet.

## Exact next step
Backlog item 1, S5 of the shared test images, in a worktree of `../bcachefs-test-images`
([backlog](docs/agents/backlog.md)). It does not wait for the owner. After the owner's push: check that CI is green.

## Open questions to the owner
1. **Push**, in this order: `bcachefs-test-images` `main`, then `winbcachefs` `main`.
2. `scripts/run-gated.sh` is unused, and its texts describe the old workflow. Delete it, with its scorecard row
   TOOL-11 and its SonarCloud exception? Recommended: yes.
3. Delete the ignored leftovers `prompts/`, `tmp/`, `.Trash-1000/` and the merged local branches `briefs-out`,
   `launcher-ext`, `pin-mentions`, `target-pins`, `upstream-merge`, `upstream-trial`? Recommended: yes.
4. Not urgent: which drive replaces the retired SD card as the correctness drive?

## Uncommitted work
None.
