# Upstream style check: would the series read as commits Kent takes?

Status: a check to redo before anything is offered on issue #983 (phase 4). Written 2026-12-06
against the series at 11c35f7 (then patches/0001-0010; 0001 was split into 0001, 0002 and 0004 on 2026-12-13). The detailed findings are in
`docs/agents/quality-review.md` once it exists; this note is the checklist and the
current answer.

## The checklist

1. **Each commit does one thing and builds.** Linux builds at every patch (checked for 0001 alone on
   2026-12-06); Windows builds only from the last patch, because the Cargo tables come last by design
   (three-kind series, [layout](agents/layout.md#the-shape-of-the-series)). For upstream the order
   would be reversed or the last patch folded in: upstream reviewers expect every commit to build for the
   target it introduces.
2. **Upstream files: the smallest edit that reads well.** 0001 is 16 files, +89/-28: the hook, the
   `cfg(unix)` gates, the `sys` module of rustix re-exports and its users, the percpu reserve/commit.
   Each hunk should be explainable in one sentence of the commit message.
3. **New code matches the code around it.** `os/windows_user` follows linux_user's layout (one file
   per kernel API), its error style (errno through one function) and comment style (`//!` header,
   C-style block comments for why).
4. **No project scaffolding in the series.** Nothing about our CI, corpus, xtask or agent rules
   appears in a patch; `crates/bcw` is not part of the series.
5. **unsafe is FFI only and small.** Today: `sys.rs` 12, `urcu.rs` 15, `blkdev.rs` 8, `futex.rs` 5,
   a few elsewhere (counts of the word, 2026-12-06). Each block wraps one call.
6. **Commit messages say why, in upstream's voice:** a subject in the imperative with the
   subsystem prefix upstream uses (`os/windows_user:` rather than our `windows_user:`), a body
   that explains the constraint (Windows has no overcommit; no `.init_array`; no liburcu).

## Current answer (2026-12-06)

Close, not yet. What would have to change before #983:

- Squash the history-shaped patches: 0003 (a thread id from a counter until `GetCurrentThreadId` is
  bound) only exists because the skeleton came first; upstream wants the final state, so 0002, 0003
  and 0005 become one "add os/windows_user: threads, clocks, memory" commit, and the skeleton's
  `unimplemented!()` stubs disappear from the history.
- Fold the Cargo tables into the commits that need them (each commit builds for Windows).
- Rename subjects to upstream's prefixes.
- Settle the open review items (quality-review.md, high and medium).

None of this is done now on purpose: the series is shaped for rebasing (one small upstream patch,
new files apart, the lockfile last), which is what this project needs until phase 4. Reshaping it
for upstream is a phase-4 step, done once, from the then-current series.
