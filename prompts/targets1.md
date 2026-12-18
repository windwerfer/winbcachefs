# Session targets1: record the new pin in decisions.md and update the Target lines

Goal (owner decision, Thomas, 2026-12-18 20:42 CET): "Ja, schreib den Eintrag in decisions.md und lass die
Target-Zeilen auf 66f0d49 anpassen." main was fast-forwarded to `upstream-merge` (bbc36fe), so `UPSTREAM` is
66f0d4964a367d006e91e6a592eef4785eec3de5 (upstream v1.40.2, 2026-12-15). Session merge1 noted that the status
lines "Target: bcachefs-tools at 11c35f7" still name the old pin and that changing them needs a decisions.md entry.

Done means: `docs/agents/decisions.md` has one new dated entry for this owner decision, every status line that says
"Target: bcachefs-tools at 11c35f7" names 66f0d49 instead, and `cargo xtask ci` and `cargo xtask verify` pass.

Read first: HANDOFF.md (top, session merge1, "For the owner"), AGENTS.md (sections 5 and 10),
docs/agents/decisions.md (the style of the dated entries, and the entry that mentions the pin),
docs/agents/upstream-update.md (the row "Format | unchanged: 0.14 to 1.40 at both"), docs/agents/upstream-trial.md.

## Where to work
Work on a new branch `target-pins` created from main in a separate worktree:
`git worktree add /var/tmp/targets1/wt -b target-pins main`. Do not move main, `upstream-merge` or `upstream-trial`.
The manager checks the result, then fast-forwards main.

## Steps
1. Add one dated entry to `docs/agents/decisions.md`, in the style of the existing entries:
   "## 2026-12-18 (adopted, owner): pin 66f0d49, format unchanged 0.14..1.40". Say that the owner approved the
   entry and the update of the Target lines on 2026-12-18, that UPSTREAM moved from 11c35f7 to 66f0d49 with the
   merge of `upstream-trial` (session merge1), and that the supported on-disk format range stays 0.14 to 1.40,
   if docs/agents/upstream-update.md supports that. Do not change older entries.
2. Update the status line "Target: bcachefs-tools at 11c35f7 (2026-12-04)" to
   "Target: bcachefs-tools at 66f0d49 (2026-12-15)" in:
   ROADMAP.md, docs/architecture.md, docs/hardening.md, docs/parity.md, docs/performance.md,
   docs/contracts/README.md, docs/contracts/code-quality.md, docs/contracts/on-disk-format.md,
   docs/contracts/os-backend.md, docs/contracts/test-images.md, docs/contracts/windows-semantics.md.
   Check with `git grep -n 'Target:.*11c35f7'` that no such status line remains.
   Bump "Last updated" and "Change" on each touched status line as AGENTS.md section 10 says. For each changed
   contract, add the revision-history row that section 10 requires, marked minor, referring to the new decision.
3. Leave dated historical statements alone: revision histories, ROADMAP session rows, older decisions, gap
   descriptions, scorecard notes that record a measurement "at 11c35f7", and test fixtures in xtask/tests.
   If one of these looks like a current claim rather than a record, list it under "For the owner" in HANDOFF
   instead of changing it.
4. Do not change code, patches, UPSTREAM, scripts or .devcontainer/.
5. Verify: `source /var/tmp/bcw/env.sh`, then `cargo xtask ci` and `cargo xtask verify`. Record both results.
   The long corpus and hostile runs are not needed for a documentation-only change; say they were not run.
6. Top of HANDOFF.md on `target-pins`: goal, result, files changed, verify results, commits, "For the owner",
   exact next step. One devlog line.

Stop rule: if the format range is not supported as unchanged by the trial records, or a Target line change would
need a content change to a contract beyond its status line and history row, stop cleanly and write `NEED_MANAGER`
in HANDOFF with the question, the options and a recommendation.

## Rules
Path-limited commits. git status clean at the end. No push, no force-push, no tag moves, no moving main,
upstream-merge or upstream-trial. No SD or NVMe writes, no VM, no sudo. Never edit scripts/run-gated.sh.
Do not change .devcontainer/. Do not touch /workspace/neurofeed. No contact with upstream people.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
