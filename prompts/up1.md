# Session up1: trial update of the patch series to the newest upstream bcachefs-tools

Goal (owner, 2026-12-16): find out how easy it is to pull in the newest upstream changes. The result is a measured
answer plus a documented update procedure, not a merge. Read HANDOFF.md, UPSTREAM, docs/agents/layout.md,
scripts/apply-patches.sh and .github/workflows/canary.yml first.

State: pin 11c35f7 (2026-12-04), 14 patches in patches/. Upstream master was 66f0d49 (2026-12-15), about 546 commits
and 300+ files ahead; fetch and use the current master, note its sha and date.

## Work on a branch
Create branch `upstream-trial` from main (main is 10 commits ahead of origin; do not change main, do not merge,
do not push). All commits of this session go on that branch.

## Items (commit after each logical step, path-limited)
1. Apply the series to current master (e.g. APPLY_UPSTREAM_REF / a fresh clone under /var/tmp, never touching the
   pinned bcachefs-tools/ state needed by main's gates without restoring it). For each patch record: applies clean /
   applies with fuzz / conflicts (files, why, what upstream changed there), and the time it took to fix.
   Fix conflicts the right way (minimal diff, same intent, no shortcuts); regenerate patches/*.patch from the result.
   Write progress into docs/agents/upstream-trial.md after every patch, so a usage stop leaves a resumable record.
2. Build and test on the new base: the Linux oracle, the Windows cross build, `cargo xtask ci`, `cargo xtask verify`,
   and the Wine corpus (port tests). Record every failure and fix, separating "upstream changed behaviour/format"
   from "our patch needed adapting". Note any on-disk format version change and what it means for W1 and the kit.
3. Update UPSTREAM on the branch only if everything passes.
4. docs/agents/upstream-update.md: the repeatable update procedure (commands, order, checks) and the measured effort
   (conflicts per patch, hours of work, what will likely conflict again). HANDOFF top: result in plain words, what
   Thomas decides (merge the branch or not), devlog, ROADMAP sessions row.

## Rules and gates
Gates pass before each commit where the branch state allows; if the new base cannot pass yet, commit the record
anyway and say exactly what fails. Leave main's checkout and bcachefs-tools/ in a state where main's gates still pass
(switch back to main at the end and run `cargo xtask verify` there). git status clean at the end.
No SD or NVMe writes, no VM, no push, no sudo, never edit scripts/run-gated.sh, do not change .devcontainer/.
Commit identity "Thomas Barth <windwerfer@gmail.com>", trailers
"Assisted-by: Claude Opus 5.5 via Claude Code (implementation)" and "Assisted-by: Grok (project management and review)".
