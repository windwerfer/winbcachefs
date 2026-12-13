# Task: cleanup session B, "the port's roots" (one or two sessions)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner Thomas pushes himself). Do not touch /vm. Never sudo, never install system packages (cargo install into the user's
dir is fine). Never rewrite history. Do NOT edit scripts/run-gated.sh this session: it is the watchdog that runs you.
Do not start sessions C or D.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
So: commit after every finished step, in small logical commits; keep the top HANDOFF.md section current as you go (Done,
State, exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not manage usage
yourself. The weekly cap is 0.30 today: be economical. If you are stopped, the next session resumes from HANDOFF.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. **Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>"** (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). **Every commit
message ends with a blank line and exactly these two trailers:**
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
No Co-authored-by or "Generated with" lines. Commit path-limited (git commit -- <paths>). Never `git commit -a` or
`git add -A`. Do not invent results: what is not proved is written as not proved. Contacting upstream is out of scope.

## Basis and decisions
The analysis is docs/agents/cleanup-plan.md (points 1-5, 7 and 14, and the "Proposed sessions" row B; it has the file:line
evidence). The owner's decisions are recorded in docs/agents/decisions.md (2026-12-13): 1. percpu destructor without a
lock, as a dated better-design exception (yes); 2. loom as a test-only dependency of our own crate, never in upstream's
lockfile (yes); 3. split patch 0001 in three, changing the one sentence of the code-quality contract (yes). E7 is in
docs/agents/shortcut-audit.md. Work in the patched clone bcachefs-tools/ and export the series with the existing tooling
(scripts/export-patches.sh, scripts/regen-lock-patch.sh, scripts/apply-patches.sh); never hand-edit patch files.

## Scope, in this order, one or more green commits per step
**B1: lock-free destructors (plan point 1).** `os/linux_user/percpu.rs`: `free_slots` becomes
`static SLOT_FREE: [AtomicBool; MAX_CPUS]` as the plan designs it (about 12 upstream lines; Linux behaviour unchanged).
The RCU half (`Local::drop` without `try_lock`, the `gone` flag pruned by `Local::new` and
`synchronize_rcu()`) as in point 2's design item 1. The proof first: a test that starts itself as a child (threads come
and go, allocate percpu memory, enter read sections while `main` returns; 200 exits, 10 s limit each). Show it hangs on
today's tree with `main` returning and passes after, under Wine; record both numbers. Then delete
`os/windows_user/process.rs`, the TerminateProcess path and the `cfg(windows)` exit in `crates/bcw/src/main.rs`, if
the test agrees. If another lock in a dependency's destructor shows up, keep process.rs, say why, and NEED_MANAGER.
Add the dated better-design entry for decision 1.

**B2: the RCU core, loom and stress (plan point 2, items 2-4).** Move the core into `os/windows_user/urcu_core.rs`
(a struct with no statics; sync types imported by the including file); `urcu.rs` keeps the statics, the thread-local, the
callbacks and liburcu's names. A new `crates/rcu-model/` outside upstream's workspace includes it by `#[path]` over
loom's types, with the plan's models (the three, two readers, a reader that exits during a grace period, an orphan, two
updaters). Show that each listed mutation (no reader fence; updater does not wait) fails at least one model, and record it.
The `#[ignore]`d release-mode stress test in `rcu_tests.rs`, calibrated as the plan says (time to detect each mutation,
run at least 100 times the slowest; a mutation never noticed is recorded as not covered), and the 10,000-thread test that
leaves `READERS` empty after a grace period. Decide the "not settled" Release store and record the decision. Wire the
loom models into ci.yml (and the xtask ci if that is where the other crates run).

**B3: os_str (plan point 3).** Gates become `all(feature = "std", unix)` / `not(all(feature = "std", unix))`, the module
is renamed `bytes`, the header says what is true. Linux and windows-gnu `cargo check`; a Windows test that a name holding
0xff survives `from_bytes`/`as_bytes`.

**B4: the constructor (plan point 4).** In `os/windows_user/module.rs` only: after `bcachefs_exit()`, one line
`bcachefs: starting up failed: {e}` on stderr and `std::process::exit(1)`, instead of the abort. Linux keeps its panic.
Proof as the plan says (one build with an `Err` put in by hand; output and exit code before and after; no permanent hook).

**B5: split patch 0001 in three (plan point 5), one export.** (a) linux_user: name the OS calls in one module; (b) percpu:
reserve address space, commit what is used; (c) the cfg hooks. The tree hash of a fresh apply must be unchanged; Linux
checks after (a) and after (b). Update the sentence in docs/contracts/code-quality.md and docs/agents/layout.md. This export
also rewrites every patch header: all patches must carry `From: Thomas Barth <windwerfer@gmail.com>`, and the
`From <hash>` lines change consistently across all patches in the same commit (no patch left with an old header, no
half-exported series). Check: `grep -L 'Thomas Barth <windwerfer@gmail.com>' patches/*.patch` is empty and the old names
appear nowhere in patches/.

**B6: D10 and E7.** D10 in `crates/bcw/src/lib.rs` (`mode(bi)` and `leaf(path)`, mask once) as in plan point 7. E7: a
`HashMap` index beside the `Vec` of `dir_names`, keeping first-seen order. bcw's tests stay green.

**B7: the identity table.** Drop the old-name entry ("Thomas Grok Bot Barth") from the identity table in
`xtask/src/hygiene.rs` together with its time limit and its test, if that stays clean (after B5, no patch or tree file
needs it; `verify --range` over origin/main..HEAD must stay green). If it is not clean, leave it and say why.

## Gates, at the end and before each commit that touches code
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`,
`python3 -I scripts/corpus/test_corpus.py`; a fresh apply of the series (tree hash recorded); the native engine tests and the
engine tests under Wine, the console test, bcw's tests and builds, and the windows-gnu check of bcachefs-kernel, each as
scripts/verify.sh phase 1 runs them; the loom models and the stress test; and the full image differential (expect 18
images, 20658 checks):
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
python3 -I scripts/corpus/corpus.py check /var/tmp/bcw/images/corpus /var/tmp/bcw/oracle-target/release/bcachefs \
  $CARGO_TARGET_DIR/debug/bcw $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe \
  scorecard/corpus-results.toml /var/tmp/bcw/writer-target/release/bcachefs
```

**Real device, once at the end (B1/B2 change the reader under everything):** only on whitelisted partition 4, as in G11:
`scripts/realdev.sh selftest` then `scripts/realdev.sh run dev-encrypted` (this formats partition 4 with the Linux oracle,
which is approved; the readers must leave it unchanged: same hashes and write counters before and after, as recorded in
scorecard/realdev-results.toml). No other partition, no other case. If the SD card is not attached, do not look for another
device: record it as open.

**Hostile rerun (plan point 14), only if time and quota allow**, after everything above and a full `corpus.py check`, in the
background, nothing heavy beside it, with the plan's exact command (H=/var/tmp/bcw/hostile6). Needed: hostile_rows = 18,
576 variants, 576 clean, 0 crash, 0 hang; then the results go to scorecard/hostile-results.toml and the floors rise from 480
to 576. If it cannot be run in this session, list it as open in HANDOFF; do not start it half.

## Finish
New top HANDOFF.md section (one only): Done per step with the evidence (numbers), Open, Verify (exact commands and
results), Commits, Next step. One devlog entry. Leave the tree committed. Do not push. Final message: what changed per
step, gate results with numbers, what is still open, any question as NEED_MANAGER.
