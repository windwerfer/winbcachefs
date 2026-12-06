# Task: phase 1, third slice: fix the findings of the design review (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool: for the WinFsp licence use only what is in the local cargo registry,
the repository, or the notes already on the box; if the current License.txt is not readable
offline, write the recommendation from what you can read and mark exactly what must still be
checked online (Thomas decides, so this is a draft for him).

An interactive `claude rc` session may use this same folder. If you find uncommitted changes you
did not make (apart from the ROADMAP.md edit named below), leave them alone and mention them in
HANDOFF. Do not kill other processes or tmux sessions.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a
short wrap-up resume). So: commit after every finished step, in small logical commits; keep the
newest HANDOFF.md section current as you go (done, state, exact next step), not only at the end;
leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not try to detect or
manage usage yourself and do not touch scripts/run-gated.sh. Keep doc bookkeeping small: one short
HANDOFF section and one devlog entry, no revision tables.

## Read first
The newest HANDOFF.md section (slice 2 stopped by the watchdog: its Uncommitted and Next step),
AGENTS.md (all), docs/agents/claude-loop.md, docs/agents/decisions.md, log/devlog.md,
prompts/phase1-slice2.md (style and rules; they all still apply: identity "Thomas Grok Bot Barth
<windwerfer@gmail.com>", no AI attribution, cfg(windows) only in os/windows_user and the front
end, workspace lints, no unwrap/panic/unsafe in our code), docs/gaps.md, scorecard/*.toml,
scripts/corpus/*, scripts/{apply-patches,export-patches,verify}.sh, xtask/, patches/, .github/workflows/.
The design review whose findings this slice fixes is in /var/tmp/bcw/review.json (field "result",
read it with python3; findings 1-14 and "FIRST FIVE THINGS"). Thomas approved fixing all of them.

Environment (same as slice 2):
  export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target   # never under /workspace
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  export GIT_PAGER=cat GIT_EDITOR=true
Linux oracle (pure 11c35f7, version 1.39.7): /var/tmp/bcw/oracle-target/release/bcachefs.
Scratch images: /var/tmp/bcw/images/ (never in the repository). Wine is slow: use release builds
for heavy runs, never run an unbounded stress test. The port is a patch series: edit upstream-side
code only in the gitignored bcachefs-tools/ clone on branch windows-user, commit there, run
`scripts/export-patches.sh` into patches/, and re-check `scripts/apply-patches.sh` on a fresh clone
at the pin. Our own code lives in this repository. Decisions of 2026-12-06 stand (small cfg-only
upstream diff, pure-Rust decompressors, own CLI, upstream src/ untouched). A real new question is
`NEED_MANAGER` (AGENTS.md 5): write that exact token only for a real new question, in the top
section of HANDOFF.md and at the end of your final message.

## Scope: deliver in this order, one commit per finished step, stop at the first step you cannot finish well
1. **Fix the ROADMAP W7 claim (finding 10), then finish the hostile run (finding 8).** ROADMAP.md
   has an uncommitted half-done edit from slice 2 that overclaims W7 (status cell and W7 row
   disagree, the run did not finish). Do not commit it as is: keep W1-W5 and W8 "yes (Wine)" and W6
   blocked as the evidence says, keep W7 out of the summary until the run completes, change "12646"
   to "10466". Commit that first. Then make `corpus.py hostile` sharded and resumable (a shard =
   one row's variants or a fixed number of variants; results appended per shard to a state file
   outside the repo or gitignored; a rerun skips finished shards; a stop loses at most one shard;
   seeded, deterministic variant lists; the final `scorecard/hostile-results.toml` merges all
   shards). Run it to completion (480 variants, about 50 min under Wine, in the background with
   output to /var/tmp/bcw/hostile3.log; keep working on later steps that do not touch the same
   binary while it runs, or build a copy of bcw.exe for the run). If 0 crash and 0 hang: update
   hostile-results.toml, flip SAFE-2 and W7, raise the hostile floors, commit. If the session is
   stopped first, the next run resumes: say so in HANDOFF with the exact command.
2. **Drift check and canary (findings 2, 7).** An xtask command (`cargo xtask drift`, wired into
   `cargo xtask ci` and the CI workflow) that, for each module copied from linux_user into
   windows_user, fails unless the diff is exactly the allowed import swap (`rustix::X` to
   `super::sys::X`, define the exact allowed patterns in one table in xtask, with a unit test of the
   checker on good and bad diffs). It runs against the applied tree (apply the series on the pin).
   Add a nightly non-blocking workflow `canary.yml`: clone upstream master, apply the series, run
   `cargo check` for x86_64-pc-windows-gnu plus the drift check, and record the result in a
   scorecard row (a `scorecard/` row `CANARY-1` with the last result and date, written by xtask from
   the job's output; the job itself must not push to main, so write the result as an artifact and
   make the row state "see the latest canary run" with an xtask command that updates the row from a
   downloaded artifact). Run actionlint.
3. **Restructure the series (finding 6).** Export three kinds of patch: (a) a tiny upstream-touching
   patch (edits to existing upstream files only, no new files, no lockfile), (b) new files only,
   (c) one last patch with Cargo.lock and the Cargo-table changes, regenerated on each rebase (a
   script `scripts/regen-lock-patch.sh` that does it). These are files in our repo; do not rewrite
   history. Keep the later patches (0004, 0009 and so on) working. VERIFY: `scripts/apply-patches.sh`
   on a fresh clone at the pin gives a tree byte-identical to the old series' result (compare `git
   write-tree` or a recursive hash of both trees and put the hash in the commit message). Update
   docs that describe the series.
4. **Percpu commit charge (finding 3).** In `os/windows_user` percpu: reserve the whole chunk with
   `MEM_RESERVE` and commit on demand up to the percpu allocator's high-water mark, growing under
   the allocator's lock, as the allocator already knows. Fix the false comment "Address space, not
   memory". Add a measurement hook (a test or an env-gated function in the front end, for example
   `bcw debug-commit` printing the process commit charge via `GetProcessMemoryInfo`'s
   PrivateUsage, or a `#[ignore]`d test) that is to run on native Windows later; document how in
   docs/performance.md. Wine tests must stay green. Do not claim a measurement you did not make.
5. **Deterministic corpus differential subset in CI (finding 8).** A CI job (or step in the existing
   workflow) that builds the small deterministic subset of the generator rows (pick the rows that
   build fast and need no writer-fix: say which and why), runs the differential check under Wine
   (or native Linux bcw plus the generator if Wine is too slow in CI; justify) and fails on any
   mismatch. Use the existing corpus script with a `--subset` option. Run actionlint. Record in
   docs/development.md.
6. **Sparse output (finding 14).** `cat` and `export` write holes as sparse (`FSCTL_SET_SPARSE` on
   Windows, `set_len` or seeking on Linux) or, where that is not possible, cap total output size
   with a default cap and an override flag (`--max-output <bytes>` / `--no-limit`). Do both: a cap
   by default (choose and document the number) and sparse where available. A hostile image claiming
   a huge file must exit with a stable error code before filling the disk. Add tests (native and
   Wine), a hostile corpus row or a refusal check, and update the contract docs.
7. **Cut doc bookkeeping (finding 9).** Drop revision tables from every document except
   docs/contracts/ and decisions.md. Add `cargo xtask roadmap` (and `--check` in CI) that generates
   the ROADMAP.md stage-gate (W1-W8) table from the scorecard rows (add a workflow-id field to the
   scorecard rows if needed), between marker comments. Add a rule to AGENTS.md and
   docs/agents/claude-loop.md: doc bookkeeping per session is capped at one HANDOFF section and one
   devlog entry.
8. **Docs only, no code:**
   - `docs/winfsp-licence.md`: read the current License.txt and FLOSS exception (from a local copy
     only; see above) and write a recommendation (GPL-2.0-only compatibility, fallbacks: Dokany,
     ProjFS, a process boundary). Thomas decides; label it as a recommendation to be confirmed.
   - `docs/design/bio-queue.md`: parallel-I/O and bio-queue design note behind `submit_bio`
     (thread pool vs overlapped I/O, `FILE_FLAG_NO_BUFFERING`, sector-aligned buffers).
   - `docs/design/write-gate.md`: write-support gate notes (process-kill tests on a VM, flush/FUA to
     `FlushFileBuffers`, "Linux fsck of a Windows-written image" as the gate).
   - RCU: in docs/performance.md or architecture.md, note the `FlushProcessWriteBuffers` idea for
     phase-2 measurement. Do not implement it.
   - `docs/upstream-style-check.md`: a short note on whether the series reads as a few commits Kent
     would take, to do before #983.

Items 1 to 8 are priority-ordered: if the session ends early, a later item is simply open.

## Local gates before each commit that touches code, and before you finish
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo deny check` and
`cargo audit` when dependencies changed, `actionlint` if workflows changed, `scripts/verify.sh 1`
(native engine tests, Wine engine tests, front-end tests, differential test; the differential must
stay at 15 images and 10466 checks or more), `scripts/apply-patches.sh` on a fresh clone at the pin
giving the same tree if patches changed. Never commit a half-done change.

## Finish
HANDOFF.md new top section (Goal, Done, Decisions, Open, Verify, Commits, Next step), one
log/devlog.md entry (wall-clock times measured with `date`), docs/gaps.md, scorecard. Do not push.
Final message: which items are done, partial or open, the exact resume command for the hostile run
if unfinished, any real question as NEED_MANAGER.
