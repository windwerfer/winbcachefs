# HANDOFF: session canary1, front-end job in the nightly upstream canary (2026-12-19)

## Goal
Owner-approved plan (Thomas, 2026-12-17; `/home/vscode/winbcachefs-manager/plans/canary-plan.md`, section "Session
canary1"): a non-blocking `frontend` job in `.github/workflows/canary.yml` that builds and checks `crates/bcw` and
`fuzz` against upstream master.

## Result
Done on branch `canary-frontend` (worktree `/var/tmp/canary1/wt`, from main a6bdefc); main and other branches not
moved. The job, on `ubuntu-24.04`, `timeout-minutes: 60`: apply on master (`continue-on-error`), `setup-port`
(linux, windows, wine, no cache), then the stages `locks` (`cargo metadata` in bcachefs-tools, crates/bcw, fuzz),
`manifest`, `bcw_linux` (`port-tests.sh bcw`), `bcw_windows` (clippy windows-gnu), `bcw_wine`
(`port-tests.sh bcw-wine`), `fuzz` (clippy), each `continue-on-error` and run when apply succeeded; a Summary step
(stage table ok / fail / not run and why, the `[patch]` diff if any, the lock drift stat, `::warning` if a stage
failed) and the artifact `canary-frontend` (30 days). Env: `CARGO_TARGET_DIR` outside the checkout,
`CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS=+crt-static`, `WINEDEBUG=-all`. No change to `canary.sh`,
`canary.txt`, `xtask/src/canary.rs`, `scorecard/` or other workflows.

One deviation from the plan, recorded in `docs/agents/choices.md`: the plan's plain `[patch.crates-io]` table diff
differs every night, because bcw and fuzz carry only `funty` (they link neither `fuser` nor `walkdir`). The step
compares upstream's entries for crates in the workspace's refreshed `Cargo.lock` against the workspace's whole
table.

## Files
- `.github/workflows/canary.yml`: job `frontend`, header comment.
- `docs/development.md`: "Upstream canary": three more jobs, a sentence on `frontend`.
- `docs/agents/upstream-update.md`: step 3's canary sentence; last bullet of "What will conflict again".
- `docs/agents/choices.md`: three entries (filtered `[patch]` comparison; job env; stage gating on apply only).

## Verification (box, 4 vCPU container; logs in `/var/tmp/canary1/logs/`)
- Upstream master today **is the pin**: `APPLY_UPSTREAM_REF=master scripts/apply-patches.sh` -> "APPLY_UPSTREAM_REF=master
  is 66f0d4964a36... (not the pin)", "16 patch(es) applied on 66f0d4964a36...". So the replay proves the wiring,
  says nothing new about master. (The "(not the pin)" text is printed whenever the variable is set; cosmetic.)
- actionlint v1.7.12 (release binary, SHA-256 as `ci.yml` checks it, `/var/tmp/canary1/tools`), with shellcheck
  v0.10.0 (official release, on PATH, as on the 24.04 runner): `actionlint -color .github/workflows/canary.yml` and
  over all workflows: exit 0, no findings.
- `for d in bcachefs-tools crates/bcw fuzz; do (cd $d && cargo metadata ...); done`: exit 0, no lock drift.
- Manifest step, extracted verbatim from the workflow and run: exit 0 (no difference). Scratch checks, each
  reverted: a `bitvec = { git = ... }` line in bcachefs-tools' `[patch.crates-io]`: "-bitvec = ..." for crates/bcw
  and fuzz, exit 1; a patch for a crate neither links: exit 0; `funty` removed upstream: "+funty = ..." for both,
  exit 1. bcachefs-tools/Cargo.toml restored (`git -C bcachefs-tools status` clean).
- Summary step, extracted and run with simulated outcomes: all green (no warning, table all ok, drift "none");
  failures (warning "failed: manifest bcw_linux bcw_wine", diff shown); apply failed (every stage "not run: the
  series does not apply on upstream master").
- `scripts/port-tests.sh bcw`: exit 0 (clippy clean, 12 tests passed).
- `(cd crates/bcw && cargo clippy --locked --target x86_64-pc-windows-gnu --all-targets -- -D warnings)`: exit 0,
  with and without the crt-static target flag.
- `scripts/port-tests.sh bcw-wine` (box Wine, crt-static): exit 0, 12 tests passed.
- `(cd fuzz && cargo clippy --locked --all-targets -- -D warnings)`: exit 0.
- `git checkout -- crates/bcw/Cargo.lock fuzz/Cargo.lock`: nothing had changed.
- `cargo xtask ci`: exit 0. `cargo xtask verify`: exit 0 ("floors: 19 floor(s) met by 25 recorded result(s)",
  "kit harness: self-test 33 of 33 ... passed", "16 patch(es) on upstream 66f0d49", "verify: ok").
- Not run: the job on GitHub (only GitHub proves the hosted 24.04 image with Wine and MinGW, the run time, the
  summary/warning rendering, the artifact); corpus, hostile, devices.

## Commits
4ae15c9 (workflow, docs, choices), and this records commit. Uncommitted: nothing.

## For the owner
- Upstream master has not moved past the pin (66f0d49), so the first nightly run should be green on all stages.
- The `[patch]` comparison deviates from the plan's plain diff (reason above, choices.md); say if you want the plain
  diff instead (it would warn every night today).

## Exact next step
Session canary2 (plan section "Session canary2: hostile job"): `corpus.py hostile --subset` with tests, the
`hostile` job on `ubuntu-26.04`, docs as the plan lists.

# HANDOFF: session briefs1, session briefs out of the repository, choices.md added (2026-12-18)

## Goal
Owner decision (Thomas, 2026-12-18 20:52 and 20:57 CET): the briefs under `prompts/` leave the repository and are kept
in `/home/vscode/winbcachefs-manager/prompts/`; new `docs/agents/choices.md` for choices sessions make themselves.

## Result
Done on branch `briefs-out` (worktree `/var/tmp/briefs1/wt`, from main 98217a4); main and other branches not moved.
- Before removal, each of the 37 tracked `prompts/*.md` was compared with `cmp` against the file of the same name in
  `/home/vscode/winbcachefs-manager/prompts/`: 37 identical, none missing. After the commit, rechecked against
  98217a4: 0 mismatches. That folder also holds `briefs1.md` and `targets2.md` (never tracked); not touched.
- `git rm` of exactly the 37 files; `git ls-files prompts` is empty. Gitignored session output in `prompts/` left in
  place; `.gitignore` unchanged; no symlink. `scripts/run-gated.sh` still runs `mkdir -p prompts`, so a fresh clone
  works without the directory.

## Files changed
- `prompts/*.md` (37): removed from git.
- `docs/agents/claude-loop.md`: the principle and both invocation examples name
  `/home/vscode/winbcachefs-manager/prompts/<task>.md` and say briefs are kept outside the repository. The statements on
  `run-gated.sh` output under `prompts/<name>.*` (gitignored) are unchanged, as is the quota text.
- `docs/agents/layout.md`: the `prompts/` line says it holds only gitignored output of `scripts/run-gated.sh` and that
  briefs live in `/home/vscode/winbcachefs-manager/prompts/`; `choices.md` added to the `docs/agents/` line.
- `docs/agents/choices.md` (new): purpose (AGENTS.md section 5 "Everything else"), separate from decisions.md; entries
  dated, naming session, choice, reason; appended. No entries yet.
- Unchanged as records: older HANDOFF sections, decisions.md, cleanup-plan.md, devlog history, AGENTS.md, scripts.

## Verify
- `source /var/tmp/bcw/env.sh; cargo xtask ci`: exit 0 (`/var/tmp/briefs1/logs/ci.log`).
- `scripts/apply-patches.sh` (fresh worktree): "16 patch(es) applied on 66f0d4964a36... (branch windows-user)".
- `cargo xtask verify`: exit 0: "floors: 19 floor(s) met by 25 recorded result(s)", "kit harness: self-test 33 of 33
  ... passed", "16 patch(es) on upstream 66f0d49", "verify: ok" (`/var/tmp/briefs1/logs/verify.log`).
- Not run (documentation and file-removal change only): corpus, hostile, port tests, Wine, fuzz, Windows CI, devices.

## Commits
a1509a6 (briefs removed, claude-loop.md, layout.md, choices.md), and this records commit. Uncommitted: nothing.

## For the owner
- Briefs are now only in `/home/vscode/winbcachefs-manager/prompts/`, which is outside git: there is no backup of
  new briefs unless that folder is backed up separately.

## Exact next step
Manager: check `briefs-out`, then fast-forward main (`git merge --ff-only briefs-out` on main). Thomas: push. Then
`git worktree remove /var/tmp/briefs1/wt`.

# HANDOFF: session targets2, the two remaining mentions of the old pin (2026-12-18)

## Goal
Owner decision (Thomas, 2026-12-18 21:01 CET): architecture.md points at `UPSTREAM`; the heading in on-disk-format.md
reads "verified at 11c35f7 and 66f0d49". The two dated places (hardening.md:52, test-images.md:74) stay.

## Result
Done on branch `pin-mentions` (worktree `/var/tmp/targets2/wt`, from main 706e5d6); main, `target-pins`,
`upstream-merge`, `upstream-trial` not moved. No NEED_MANAGER.

## Files changed
- `docs/architecture.md:17`: "`bcachefs-tools/` is a gitignored clone at the commit that `UPSTREAM` records;" (was
  "at 11c35f7 (2026-12-04)"); rest of the sentence unchanged.
- `docs/contracts/on-disk-format.md:9`: heading "## What is supported (verified at 11c35f7 and 66f0d49)"; new minor
  revision-history row dated 2026-12-18 referring to the owner's decision of 2026-12-18. No new decisions.md entry.
- Status lines left as they were: both already say Last updated 2026-12-18 (from targets1).
- Unchanged as records: hardening.md:52, test-images.md:74, revision histories, older HANDOFF sections.

## Verify
- `source /var/tmp/bcw/env.sh; cargo xtask ci`: exit 0 (`/var/tmp/targets2/ci.log`).
- `scripts/apply-patches.sh` (fresh worktree had no `bcachefs-tools/`): 16 patches applied on 66f0d49.
- `cargo xtask verify`: exit 0 (kit 33/33, floors 19 met by 25, 16 patches on 66f0d49) (`/var/tmp/targets2/verify.log`).
- Not run (documentation-only change): corpus, hostile, port tests, Wine, fuzz, Windows CI, devices.

## Commits
e2b4f15 (the two doc changes and the history row), and this records commit. Uncommitted: nothing.

## For the owner
Nothing open from this session.

## Exact next step
Manager: check `pin-mentions`, then fast-forward main (`git merge --ff-only pin-mentions` on main). Thomas: push. Then
`git worktree remove /var/tmp/targets2/wt`.

# HANDOFF: session targets1, pin 66f0d49 recorded in decisions.md, Target lines updated (2026-12-18)

## Goal
Brief ed8f405 (owner, Thomas, 2026-12-18 20:42 CET): one dated decisions.md entry for the new pin, and every status
line "Target: bcachefs-tools at 11c35f7" changed to 66f0d49.

## Result
Done on branch `target-pins` (worktree `/var/tmp/targets1/wt`); main, `upstream-merge`, `upstream-trial` not moved.
- `docs/agents/decisions.md`: new entry "2026-12-18 (adopted, owner): pin 66f0d49, format unchanged 0.14..1.40".
  Format claim backed by upstream-update.md row "Format | unchanged: 0.14 to 1.40 at both", and re-read here at
  66f0d49 (`/var/tmp/merge1/writer-pin`, format.rs unmodified): `MIN` = `btree_ptr_sectors_written`, last enum entry
  `inline_data_csum = BCH_VERSION(1, 40)`. Older entries unchanged.
- Status lines (Target, Last updated 2026-12-18, Change "minor (Target: pin 66f0d49)"; Last reviewed left as it was):
  ROADMAP.md, docs/architecture.md, docs/hardening.md, docs/parity.md, docs/performance.md, and the six contracts
  (README, code-quality, on-disk-format, os-backend, test-images, windows-semantics). Each contract has a minor
  revision-history row referring to decision 2026-12-18 (code-quality's table is newest first, the row is on top).
- `git grep -n 'Target:.*11c35f7'` now finds only prompts/targets1.md and the older HANDOFF section (records).

## Verify
- `source /var/tmp/bcw/env.sh; cargo xtask ci`: exit 0.
- `cargo xtask verify`: exit 0 (kit 33/33, floors 19 met by 25, 16 patches on 66f0d49). The first run failed only
  because this fresh worktree had no `bcachefs-tools/` (kit harness: missing fs/Cargo.toml); `scripts/apply-patches.sh`
  built it (16 patches applied on 66f0d49), then verify passed. Logs: `/var/tmp/targets1/{ci,verify,apply}.log`.
- Not run (documentation-only change): corpus, hostile, port tests, Wine, fuzz, Windows CI, devices.

## For the owner
Left alone as the brief says; these read like current claims rather than records:
- `docs/architecture.md:17`: "`bcachefs-tools/` is a gitignored clone at 11c35f7 (2026-12-04)": now 66f0d49.
  Body text, not the status line. Recommendation: let a session change it to point at `UPSTREAM` (no decision needed,
  architecture.md is not a contract).
- `docs/contracts/on-disk-format.md:9`: heading "What is supported (verified at 11c35f7)". The numbers are the same at
  66f0d49 (checked above). A contract body change needs a decision entry; recommendation: allow "verified at 11c35f7
  and 66f0d49" with a minor history row under today's decision, or leave it as a record.
- `docs/hardening.md:52` (`compress.rs:371` at 11c35f7) and `docs/contracts/test-images.md:74` (the oracle's lz4/gzip
  panic at 11c35f7, `compress.rs:506`): dated facts about the old pin; the trial says G6's bug is still upstream at
  66f0d49, but line numbers may have moved. Recommendation: keep as records.

## Commits
2378b70 (decisions entry, status lines, history rows), and this records commit. Uncommitted: nothing.

## Exact next step
Manager: check `target-pins`, then fast-forward main (`git merge --ff-only target-pins` on main). Thomas: push. Then
`git worktree remove /var/tmp/targets1/wt` and decide the "For the owner" items.

# HANDOFF: session merge1, upstream-trial merged with the hang fix, UPSTREAM 66f0d49 (2026-12-18)

## Goal
Brief c63f64e (owner, 2026-12-17: fix the Wine exit hang first, then merge and bump): merge `upstream-trial`
(b1cbfad, upstream 66f0d49, v1.40.2) with main's hang fix (hang2), bump `UPSTREAM`, pass every gate, hostile 576/576.

## Result, in plain words
Done, on branch `upstream-merge` (worktree `/var/tmp/merge1/wt`); main and `upstream-trial` not moved. `UPSTREAM` is
66f0d4964a367d006e91e6a592eef4785eec3de5. The series is 16 patches and applies cleanly to a fresh shallow clone of the
pin. Both the superblock fix (0005) and the hang fix (0015, plus `settle()`'s `maybe_rcu_alloc::barrier()`, still at
`crates/bcw/src/engine.rs:59` and compiling against 66f0d49) are in. Every gate passes. The hostile corpus is
**576 of 576 clean**: the one hang the trial had is gone with the hang fix. No conflict needed a design choice. One
tool bug came up and is fixed in its own commit: `scripts/corpus/build-writer.sh` left a fresh clone empty when the
pin is upstream's tip (as it is now).

## Conflict resolutions
- `HANDOFF.md`, `log/devlog.md`: both sides kept; HANDOFF newest on top (hang2, hang1, up1b, up1), devlog by date.
- `docs/agents/layout.md`: one text for the new numbering (0005 superblock fix, 0006 hooks, 0007..0015 windows_user).
- `patches/…Cargo…`: only the `From <sha>` line differed; the trial's content, re-exported.
- Merged without conflict, and checked: `crates/bcw/src/main.rs` (main's `process::exit`), `engine.rs` (both sides),
  `scorecard/hostile-results.toml` (the trial's 575 replaced by this run's 576).

## The series (UPSTREAM 66f0d49)
0001 linux_user sys module · 0002 percpu reserve/commit · 0003 percpu slot without the lock · 0004 journal replay
layout (G25) · **0005 sb/io repair() walks only the sections that fit** · 0006 select os/windows_user · 0007 skeleton ·
0008 RCU · 0009 futex, clocks, memory, thread ids · 0010 block backend · 0011 decompression · 0012 bcachefs_init from
the CRT · 0013 passphrase · 0014 raw disks · **0015 end the process with TerminateProcess** · 0016 Cargo and lockfile.
0015 applied unchanged on 66f0d49 (same blobs as main's 0014). Docs renumbered: layout.md, dependencies.md,
upstream-update.md, wine-exit-hang.md, development.md, gaps.md G18, scorecard PORT-0-3 and PORT-3-2.
Fresh `scripts/apply-patches.sh` (shallow fetch from GitHub) gives tree e449c98d…, the same as the hand-built clone
the gates used.

## Verify (Wine 10.0, dev container, 4 CPUs; next to hang2's and up1b's)
| Check | up1b (trial) | hang2 (main) | merge1 |
|---|---|---|---|
| `cargo xtask ci` | ok | exit 0 | exit 0 (before each commit) |
| `cargo xtask verify` | fails only hostile_clean 575 | ok, kit 33/33, 15 patches | ok, kit 33/33, floors 19 met by 25 results, 16 patches |
| windows-gnu `cargo check` | ok | | ok |
| `port-tests.sh native -p bcachefs-kernel` | 142 + 7 | not run | 142 + 7 doctests |
| `port-tests.sh wine` | 165 + console | 162/3 ignored + 28, console | 166 passed, 3 ignored, console ok |
| hang2's test `exit_while_threads_free_never_faults` | (not there) | ok (100 exits) | ok, in the Wine run, gate's prefix |
| `bcw`, `bcw-wine` | 12 + 12 | 12 + 12 | rc 0, 12 + 12 |
| `rcu` | 9 | not run | rc 0 |
| corpus | 20658/20658, 18 images | not run | **20658/20658, 18 images** (after the writer fix; first run 16 images, 2 rows blocked) |
| hostile, corpus.py runner, gate's prefix | 575 clean, 1 hang | 576/576 | **576/576 clean, 0 crash, 0 hang**, 2034 s |
| `repro.sh 600` zstd-f03, `warn+heap,warn+sync` | | new 0 faults, 0 skips | **0 faults, 0 skips**, 1200 × exit 0, private prefix |
| `cargo xtask unsafe-report` | | 157 | 157 (`os/windows_user/process.rs:19` the one new site since 11c35f7) |

bcw.exe measured: `/var/tmp/merge1/target/x86_64-pc-windows-gnu/release/bcw.exe`, sha256 64fffe6e…, built by the corpus
step from this tree. Oracle: up1b's pure upstream build at 66f0d49 (`/var/tmp/up1/oracle-target`, `version` 1.40.2).
Not run: `scripts/verify.sh 1` as one command (its steps were run one by one by `/var/tmp/merge1/gates.sh`, because
its first `xtask verify` would have stopped on the trial's recorded 575); fuzz; the Windows CI jobs; real devices,
VM. Logs: `/var/tmp/merge1/logs/` (summary.txt has every step's rc and time).

## Decisions
- `build-writer.sh` fixed (49c1fc3) instead of building the writer by hand: `verify.sh 1` runs it, so with the new pin
  the gate itself would have blocked the lz4 and gzip rows. Shown to work from an empty `BCW_WRITER_SRC`.
- `upstream-trial.md` and the measured-effort section of upstream-update.md keep the trial's numbers: they record
  that session. Dated records elsewhere (winvm.md, older gaps entries, ROADMAP session rows) keep theirs.

## For the owner
- The "Target: bcachefs-tools at 11c35f7" status lines of the contracts (and ROADMAP, architecture, parity,
  hardening, performance) still name the old pin. up1b said they follow with a `decisions.md` entry, which needs you
  (AGENTS 5). Recommendation: a short entry "pin 66f0d49, format unchanged 0.14..1.40", then one session updates
  every Target line.
- Patch 0005 is still the second upstream bug to report with 0004 (G18), whenever you decide to contact upstream.
- The Windows CI jobs will be the first real-Windows run of patch 0015's test on 66f0d49 (not seen; nothing pushed).

## Commits
70ed7d9 (the merge), 49c1fc3 (build-writer), and this records commit. Uncommitted: nothing.

## Exact next step
Manager: check `upstream-merge`, then fast-forward main to it (`git merge --ff-only upstream-merge` on main). Thomas:
push; watch `port-windows`. Then remove the worktree (`git worktree remove /var/tmp/merge1/wt`) and decide the Target
lines above.

# HANDOFF: session hang2, the Wine exit hang fixed: TerminateProcess and a complete settle() (2026-12-18)

## Goal
Brief 19bc431 (owner decision 2026-12-18 15:44 CET): implement both fix options of hang1: A, `settle()` completed with
upstream's `maybe_rcu_alloc::barrier()`; B, the process ends with `TerminateProcess`. Add a regression test that fails
before the fix, measure, and run the hostile corpus on main.

## Result, in plain words
Fixed. bcw.exe no longer ends through `ExitProcess`, so Wine has nothing left to run in the process once its threads
are stopped. The heap fault, and with it winedbg's hang in the hostile run, is gone: 0 faults and 0 skipped locks in
2400 runs, where the old build had 23 faults and 192 skipped locks side by side. The new test fails on the old code
(65 of 100 exits fault or hang) and passes on the new code (0 of 100). Outputs and exit codes are unchanged. The
hostile run on main is 576 of 576 clean. A (`settle()`) is in as well, but on its own it only narrows the window.
Details: docs/agents/wine-exit-hang.md, section "The fix".

## Done
- **A, 79527f8:** `crates/bcw/src/engine.rs` `settle()`: `maybe_rcu_alloc::barrier()`, then the RCU barrier as before.
- **B, fcf740a:** new **patch 0014** `windows_user: end the process with TerminateProcess` (`os/windows_user/process.rs`,
  `pub mod process` in mod.rs, the test in `exit_tests.rs`). The Cargo patch is renumbered **0015**; layout.md and
  dependencies.md are updated. `crates/bcw/src/main.rs` uses `bcachefs_kernel::os::process::exit` on Windows and
  `std::process::exit` elsewhere. That is bcw's one exit path; the exit codes are unchanged. A fresh clone at the pin
  plus `git am patches/*.patch` gives the clone's tree exactly (tree e15454d3…).
- **New unsafe site:** `bcachefs-tools/os/windows_user/process.rs:19`, `unsafe { TerminateProcess(GetCurrentProcess(),
  code as u32) }` (FFI). `cargo xtask unsafe-report` total 157.

## Measurements next to hang1's baseline (Wine 10.0, dev container, 4 CPUs)
| What | hang1 (before) | hang2 |
|---|---|---|
| `repro.sh 600` zstd-f03, `warn+heap,warn+sync`, control vs B | control 11 faults, 81 skips / B 0, 0 (throwaway) | old build (hang1's main, cdc29988…) 15 + 8 faults, 95 + 97 skips; **new 0 + 0 faults, 0 + 0 skips** (two pairs of 1200 runs, side by side) |
| regression test, 100 child exits under `-all,warn+heap` | none | before: **FAILED**, 64 exits 0xc0000005 + 1 hang; after: **ok**, 0 (gate's prefix) |
| output and exit codes old vs new | B matched on one image, missing image 3 | 16 cases on compress-zstd, zstd-f03, a missing image (3), a missing path (5): byte-identical except `version`'s commit name (`BCW_COMMIT`) |
| hostile corpus, main, corpus.py's runner, gate's prefix | the hang (up1b) | **576 of 576 clean, 0 crash, 0 hang** (2069 s, bcw.exe fcf740a sha256 b396ca2d…) |

One new-build run exited 1 after 17 ms, with no fault (pair 1, run 534, export). No real bcw.exe run was under
125 ms, so `wine` itself returned it, but its stderr was not kept. Pair 2 kept the stderr of every non-zero exit
(a copy of repro.sh, `/var/tmp/hang2/repro-keep.sh`), and that exit did not happen again in 1200 runs.

## Decisions
- **A new patch, not a fold.** None of 0006..0013 is about how the process ends. Putting it into 0011 (module start-up) or
  0007 (RCU, where exit_tests.rs began) would have muddled their subjects. The cost: the Cargo patch went from 0014 to
  0015, and two docs name it. The patch carries no trailers, like the rest of the series.
- **The test's shape differs from hang1's sketch.** "Threads keep freeing large blocks" never faulted in more than 400 runs,
  because Wine's free-checking holds the first 1024 frees back in a ring (heap.c `heap_delay_free`; the doc's step 4
  now says this). The test copies bcw's teardown instead: blocks the exiting thread keeps, between blocks other
  threads free. 100 exits, not 200: the old code failed 65 of them, and under Wine 100 exits take 34 s after the fix.
- `process::exit` falls back to `std::process::exit` if `TerminateProcess` returns. The module constructor's start-up
  failure (`module.rs`, exit 1 before `main()`) still uses `std::process::exit`; the brief named bcw's `main()` only.
- The hostile results equal `scorecard/hostile-results.toml` (576/576), so the file is unchanged.

## For the owner
- B skips DLL detach and the CRT's atexit when bcw exits, as decided. Nothing of ours uses them, and stdout and stderr
  are flushed first.
- A's remaining gap (workers spawned during teardown can still be starting) stays open. Closing it needs a counter in
  upstream's shared `linux_user` kthread/workqueue code, which would widen the upstream diff. With B it no longer
  matters for the fault, so I did not do it.
- The new test also runs in CI's `port-windows` job on real Windows Server (not seen: nothing pushed). The Windows
  result is not known yet; under Wine the test takes about 35 s.
- `os::exit_tests::returning_from_main_never_hangs` (unchanged) prints `wine client error:…: sendmsg: Bad file
  descriptor` from a child and still passes. This is not new: the gate's `/var/tmp/bcw/gate-logs/wine.log` and up1's
  logs have it too.
- Optional: repro.sh could keep the stderr of every non-zero exit, as the copy does, so that a rare `wine`-side exit
  like run 534 can be explained.

## Verify (next to hang1's)
| Check | hang1 | hang2 |
|---|---|---|
| `cargo xtask ci` | exit 0 | exit 0 before 79527f8, before fcf740a, before the records commit |
| `cargo xtask verify` | ok, kit 33 of 33 | ok before each commit: kit 33 of 33, floors 19 met by 25 recorded results, 15 patches |
| `scripts/port-tests.sh wine` | | rc 0: engine 162 passed / 3 ignored, 28 passed; console-test ok (243 s) |
| `scripts/port-tests.sh bcw-wine`, `bcw` | | rc 0, 12 + 12 tests each |
| hostile | not rerun | 576/576 clean (above) |

Not run: `scripts/verify.sh 1` as a whole (the full differential corpus, native engine tests, the RCU models; nothing
they cover changed apart from the parts run above); the Windows CI jobs. No device, no VM, no sudo, no push.
`.devcontainer/`, `scripts/run-gated.sh`, `upstream-trial` and `/workspace/neurofeed` were not touched.
Logs and builds are under `/var/tmp/hang2/` (`test-before.log`, `test-after.log`, `repro-{new,old}{,2}.log`,
`cmp-{old,new}.txt`, `hostile.log`, `bcw-{new,main}.exe`, `tests-{before,after}.exe`, the `probe/` used to find the
test's shape).

## Commits
79527f8 (A), fcf740a (B, patches 0014/0015), and this records commit. Uncommitted: nothing.

## Exact next step
Thomas: push. Then check that CI's `port-windows` job passes `os::exit_tests::exit_while_threads_free_never_faults`
on real Windows. After that, the next gap from docs/gaps.md.

# HANDOFF: session hang1, the Wine exit hang in the hostile corpus diagnosed (2026-12-17)

## Goal
Brief e5f11db: find the root cause of the hang up1b measured (a page fault inside Wine at bcw.exe's exit), propose
fixes. Diagnosis only: no product code changed.

## Result, in plain words
bcw.exe ends the process while the engine is still tearing itself down on other threads. Mostly this is a
workqueue worker dropping and freeing the `Fs`; sometimes it is the RCU callback thread, or a worker thread that is
only now starting up. Wine stops those threads wherever they are, then lets the exiting main thread enter the heap
lock that a stopped thread still held (Wine's rule during process shutdown). The main thread's own free then walks a
half-updated heap and faults in ntdll's `heap_free_block`. winedbg starts, and in the gate's prefix it never returns:
that is the hang. `settle()` waits for one RCU barrier only, which is not enough. This is not wine-exit.md's
glibc lock cycle and not a zstd thread. Any compressed export shows it, damaged image or not. Wine's heap checking
(`warn+heap`, which corpus.py sets) makes it about 25 times more likely by making frees slow.
Full write-up with evidence: **docs/agents/wine-exit-hang.md**.

## Measured (Wine 10.0, dev container; main's bcw.exe sha256 cdc29988…)
Smallest loop: `scripts/wine-exit/repro.sh` on up1b's variant `compress-zstd/flip-03`. Results: 11 faults in 400
exports with `warn+heap`, 0 in 400 without it, 0 in 400 `list`. Undamaged lz4 and zstd images: 2 in 400 each; plain:
0 in 400. All 10 faults of the `warn+sync` run came after Wine skipped a held lock at shutdown (57 skips in 400). In the
gate's prefix, through corpus.py's own runner, the fault became the hang: no exit within 30 s.

## Fix options (tried on throwaway builds outside the repo; 600 runs each against a control)
1. **Recommended (B):** end the process with `TerminateProcess(GetCurrentProcess(), code)` after flushing stdout and
   stderr. The FFI goes into `os/windows_user` (one new `unsafe` site), and bcw's `main()` calls it on Windows. In Wine
   this goes straight to `_exit()`: nothing runs in the process after the threads are stopped. Measured: **0 faults,
   0 skips in 1200 runs**, against 11 faults and 81 skips for the control. Same outputs and exit codes. By reading
   Wine's code, it also avoids wine-exit.md's -9 path (not measured).
2. **(A) Complete `settle()`** with upstream's `maybe_rcu_alloc::barrier()`: bcw only, safe. It cuts faults from 5 to 1
   and skips from 63 to 12, but does not close the gap, because workers spawned during teardown can still be
   starting. Closing that needs a change in upstream's shared `linux_user` code (widens the upstream hook). Useful
   only as tidiness next to option 1.
3. Rejected: dropping `warn+heap`, a longer timeout, reruns, a lower floor, or silencing winedbg.

## For the owner: which fix
Option 1, with or without option 2? Option 1 adds one FFI `unsafe` site in `os/windows_user` (a patch-series edit,
our own code) and skips DLL detach and the CRT's atexit at bcw's exit (nothing of ours uses them).

## Decisions
- The tracing shim's C source lives in the doc's appendix, not as a tracked `.c` file. No C file is tracked yet, and I
  could not check without a push how SonarCloud's C analysis would treat one. The doc gives the extraction and build
  commands (checked: the extracted file is byte-identical and builds).
- The experiments' worktree was detached, outside the repository, with its own target directory, and is removed. Its
  diff is kept at `/var/tmp/hang1/experiment-term.diff`; for the experiment it relaxed `unsafe_code` in a throwaway
  copy only.

## Verify
`cargo xtask ci` exit 0; `cargo xtask verify` ok (6 min; floors met from recorded results; kit 33 of 33);
`python3 -I scripts/wine-exit/test_exitdump.py` 8 tests; pycover 122 tests, the new exitdump.py at 99.0%, Python
total 89.6% (was 89.1%). The hostile check was not rerun: verify reads recorded results. No device, no VM, no sudo,
no push. crates/, patches/, bcachefs-tools/ and .devcontainer/ were not changed; `upstream-trial` was only read.
Logs, dumps, the three experiment builds and Wine's sources are under `/var/tmp/hang1/`.

## Commits
085ea11 (doc, scripts/wine-exit/), and this records commit. Uncommitted: nothing.

## Exact next step
The owner picks a fix. Then a session implements it in `os/windows_user` plus bcw's `main()`, with a regression test
that fails before the fix: a child-process test like `exit_tests.rs` under `WINEDEBUG=warn+heap`, and
`scripts/wine-exit/repro.sh 600` at 0 faults and 0 skips. Then the hostile run on main.
# HANDOFF: session up1b, the upstream trial built and tested (2026-12-17)

## Goal
Brief 5074288 (continues up1, 69474d5): items 2-4 of the trial: build and test the series on upstream master
66f0d49 (v1.40.2, 2026-12-15), bump `UPSTREAM` on the branch only if everything passes, write the update procedure.

## Result, in plain words
The series works on the newest upstream after four small adaptations and one new bug-fix patch. Every build and
test passes there, except that the hostile corpus ends with 1 hang in 576 (floor 0). That hang is not from the
update: main's own bcw.exe hangs the same way, at the same rate, on the same images (a page fault inside Wine at
process exit, after bcw's work is done). By the brief's rule `UPSTREAM` was **not** bumped: it still names 11c35f7.
On-disk format unchanged (0.14 to 1.40 at both), so W1 and the real-Windows kit's images and manifests stay valid.

## Done (branch `upstream-trial`, not merged, not pushed)
- 73b920d: Windows build. Upstream moved saving a stack into a shared `os/stacktrace.rs` and fs/ takes zlib's
  constants from `os::compress`; windows_user follows linux_user in both, folded into the skeleton patch.
- 40f594a: crates/bcw on upstream's changed engine API (OptsGiven, `SbFieldTypes`, `Errno`, `DirEmit`/`DType`,
  subvol u32); bcw and fuzz repeat upstream's new `funty` patch (num-traits' is gone), locks equal to the engine's
  for every shared package; root `Cargo.toml` excludes `bcachefs-tools` (cargo otherwise took fs/ as a member of
  our workspace once bcw-core was loaded, and fs/ now inherits `[workspace.dependencies]`).
- 33d9eb5: **new patch 0005 `sb/io: repair() walks only the sections that fit`**. The hostile corpus found 3
  panics: since upstream efb9417c8 (2026-12-06) a read repairs the superblock before validate() checks section
  extents; a section longer than the superblock panics (pure upstream `show-super` dumps core on the same image;
  main's bcw.exe refuses it). Test `sb::io::tests::section_past_the_end` fails without the change. Old 0005..0014
  are now 0006..0015 (layout.md, dependencies.md follow). G18 lists it.
- This commit: records; `docs/agents/upstream-update.md` (the procedure, measured effort, what will conflict
  again); `docs/agents/upstream-trial.md` (every step, failure, class, fix).

## Tested here (dev container, Wine 10.0), on 66f0d49 + 15 patches
Linux and windows-gnu `cargo check`; native 142 + 7 doctests; Wine 165 + console test; bcw 12, bcw-wine 12, fuzz
clippy; RCU models 9; pure-upstream oracle and writer (+ writer-fix.patch, G6 still upstream) built at 66f0d49;
corpus on fresh images 20658 of 20658 (18 images; `scorecard/corpus-results.toml` unchanged); fresh clone at
66f0d49 + patches = the clone's tree; `cargo xtask ci` ok. Hostile: first run 3 crashes (the bug above, fixed);
after the fix 0 crashes, 3 hangs; their two rows rerun idle: 1 hang (`scorecard/hostile-results.toml` on the
branch: 575 clean, 1 hang, committed as measured). Hang measured: harness loop on one variant, new bcw.exe 3 in
75, main's 4 in 74; main's bcw.exe on the two rows: 1 in 64. Not tested: real devices, the VM, a real PC.

## Decisions
- Fixed the upstream regression as a patch in the upstream-edit group (precedent: 0004, G18), commit message
  written to be sent unchanged. Not reported upstream (AGENTS 7).
- `UPSTREAM` not bumped (the brief's rule), though the remaining failure is pre-existing. Hostile rows not rerun
  further: rerunning until clean would hide the hang.
- Contracts and the "Target" status lines still say 11c35f7: changing a contract needs a decisions.md entry.
- `os/iattr.rs` (30c91c19f) not mirrored: no userspace caller yet; listed as the next likely break.

## For Thomas (decide)
1. **Merge `upstream-trial` or not.** If yes: allow the `UPSTREAM` bump despite the hostile hang (it is
   pre-existing), or first have the hang fixed on main. The bump: `UPSTREAM` sha 66f0d4964a367d006e91e6a592eef4785eec3de5,
   short 66f0d49, date 2026-12-15, then `scripts/export-patches.sh` (no diff expected) and `cargo xtask verify`;
   then contracts' Target lines with a decisions.md entry, `scripts/verify.sh 1`.
2. **Main's hostile gate is flaky today:** main's bcw.exe hangs at Wine exit on some zstd variants (new gap
   candidate, beside wine-exit.md's -9 case). Worth its own session.
3. Patch 0005 is a second upstream bug to report with 0004 (G18), when you decide to contact upstream.
4. The canary builds only the engine for windows-gnu; it would not have caught the front-end, lock and hostile
   failures (upstream-update.md, "What will conflict again").

## Verify
On the branch: `cargo xtask ci` ok; `cargo xtask verify` fails on one check only: `hostile_clean` 575, floor 576 (the
Wine exit hang above); kit harness 33 of 33, floors otherwise met. Main: `cargo xtask
verify` at the end of the session (main's checkout and `bcachefs-tools/` untouched; only read).

## Commits
73b920d, 40f594a, 33d9eb5, ddf3d7c (HANDOFF in progress), and the records commit. Uncommitted: nothing.
Worktree `/var/tmp/up1/wt` removed after the records' commit (the branch holds everything; its clone is
rebuilt from `patches/` as upstream-update.md step 5 shows). Logs, oracle, writer and corpus stay under `/var/tmp/up1/`.

## Exact next step
Thomas: decision 1. If merged: the bump commands above, then a full `scripts/verify.sh 1`.

# HANDOFF: session up1, trial update of the series to upstream master (2026-12-17, watchdog stop)

## Goal
Brief 69474d5: measure how hard it is to move the series to the newest upstream; record the procedure. Not a merge.

## State
- Branch `upstream-trial` (from main 69474d5), worktree **`/var/tmp/up1/wt`** with its own clone
  `/var/tmp/up1/wt/bcachefs-tools` (branch `windows-user` = new base + 14 patches). Main's checkout and
  `bcachefs-tools/` are untouched (only a `git fetch` of origin master into main's clone; it stays at the pin).
- New base: upstream master `66f0d4964a367d006e91e6a592eef4785eec3de5` ("v1.40.2", 2026-12-15), still the newest
  on 2026-12-17: 546 commits, 507 files past the pin 11c35f7.
- **Item 1 done (9555ff2):** the series applies on the new base and `patches/` is regenerated from it. 8 clean,
  0001/0005 merged by 3-way, 0002/0004/0014 by hand, 0003 redesigned (upstream's percpu has unbounded slots in an
  RCU array; our per-slot free flag is now a leaked `&'static AtomicBool` per slot, no lock in `Slot::drop`).
  G25 is still unfixed upstream. Lock delta identical to the old series' (RUSTSEC bumps redone). Per patch:
  `docs/agents/upstream-trial.md`.
- `UPSTREAM` on the branch still names 11c35f7, so `scripts/apply-patches.sh` on the branch is inconsistent with
  `patches/` until item 3. Expected.
- **Not run yet:** no build or test on the new base (item 2), no gates on the branch.

## Uncommitted
Nothing on the branch besides this records commit. Not stashed anywhere.

## Exact next step
In `/var/tmp/up1/wt` (`CARGO_TARGET_DIR=/var/tmp/up1/target`): item 2. `cd bcachefs-tools && cargo check -p
bcachefs-kernel` (Linux), then `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel`; expect
os/windows_user to need upstream's new os items (e.g. sched's `memalloc_flags_save/restore`, `ThreadRef`) and
`cargo xtask reused 11c35f7 66f0d49`. Then the Linux oracle, `scripts/port-tests.sh wine`, `cargo xtask ci`,
`cargo xtask verify`; record each failure in upstream-trial.md as "upstream changed" vs "our patch adapted";
on-disk version check. Then item 3 (UPSTREAM) and item 4 (docs/agents/upstream-update.md, ROADMAP sessions row).
At the end: switch to main, `cargo xtask verify` there, `git worktree remove` only once the branch is committed.

## For Thomas
Nothing to decide yet; do not merge `upstream-trial` (unbuilt). No push, no device, no VM, no sudo.

# HANDOFF: session sonar1, the SonarCloud new-code gate: S2612 scoped, Python coverage (2026-12-17)

## Goal
Brief 9184c8d: the gate on new code fails on security C (2 x python:S2612 in scripts/corpus/trees.py) and
coverage 50.5% (dashboard on 17 Dec: 46.9%, 4249 lines to cover, 2258 uncovered). Gate wants >= 80%.

## Done
- **Item 1 (1fab068):** both chmods are intentional (`mkfifo`/`makedirs` take the umask; the manifest records
  every mode, so FIFO 0o644 and directories 0o755 are pinned). Ignore rule e10 `python:S2612` on
  `scripts/corpus/trees.py` only, reason in docs/agents/sonarcloud.md. SonarCloud's API listed exactly these two
  open vulnerabilities.
- **Why coverage was low:** not Rust. SonarCloud's per-file API: Rust 98% (local `cargo llvm-cov`, as the
  workflow: 2068 lines, 41 missed, 98.0%). Every Python and PowerShell file counted 0% because the workflow
  uploaded no report for them (~1890 Python + ~330 PowerShell lines).
- **383cc51:** `scripts/pycover.py` (stdlib only: `sys.monitoring`, one line per statement as coverage.py
  counts; coverage.py itself would be a new dependency). Runs every tracked `test_*.py` in one process,
  writes SonarCloud's generic coverage XML for every tracked `*.py`, a per-file table on stderr; exit 1 on a
  failing test. Wired: sonarcloud.yml step "Coverage (Python)" + `-Dsonar.coverageReportPaths`, the
  properties file, ci.yml's Python step and scripts/verify.sh (every test file now runs, not only
  test_corpus.py). 14 tests of its own (scripts/test_pycover.py).
- **66cf19b:** scripts/corpus/test_tools.py (21): superblock.py on synthetic two-copy superblocks with real
  crc32c, qmp.py against a stand-in QMP server, the harness's pty.py with a child prompting on a pty,
  fuzz/seed.py with a stand-in oracle.
- **19659f6:** scripts/corpus/test_checks.py (14): check_images against stand-in readers answering from the
  generated manifests (all counts), one flaw at a time counted and named; the locked and console checks
  (a child that turns echo off after the prompt). scripts/corpus/test_hostile.py (14): variants, mutate,
  crash/hang/refused, the resumable state, --rerun, main's dispatch. Four mutants of corpus.py tried; each
  fails a test (the echo-wait one only after the stand-in got Wine's late echo-off, now in).

## Coverage, measured here (pycover, statements; Rust by cargo llvm-cov)
| File | before | after |
|---|---|---|
| scripts/corpus/corpus.py | 51.1% | 92.3% |
| scripts/corpus/superblock.py | 39.6% | 100% |
| scripts/winvm/qmp.py | 0% | 98.0% |
| fuzz/seed.py | 0% | 94.1% |
| scripts/real/harness/pty.py | 0% | 82.8% |
| scripts/corpus/trees.py | 88.4% | 95.7% |
| scripts/corpus/realdev.py, prepare_nvme.py, winvm/console.py, real/manifest.py | 27.7, 59.9, 69.4, 91.0% | unchanged |
| **Python total** | 61.3% of 2011 (SonarCloud saw 0%: no report) | **89.1% of 2901** (317 missed) |
| Rust (lcov) | 98.0% of 2068 | unchanged |

PowerShell (test-real.ps1, bcw-setup.ps1, the harness's .ps1) has no report: CI has no Wine and no Pester, so
those ~370+ lines stay uncovered. Projection for new code: about 730 missed of about 5340, ~86%. **Not seen on the
dashboard** (nothing pushed); the real figure comes from the first scan after the push.

## Decisions
- Measure Python with the standard library, not coverage.py (no new dependency, no NEED_MANAGER). Lines that
  run only inside pycover's own monitoring callback cannot be measured by it (6 lines).
- No coverage exclusions, no test files reclassified: test files count as code and are covered by running.
- Not fixed, seen in passing: qmp.py never closes its socket (a one-shot CLI that exits; ResourceWarning
  under `-W` only).

## What Thomas does next
1. Push (`main` = this records commit on 19659f6).
2. Check the dashboard after the CI SonarCloud run: https://sonarcloud.io/summary/new_code?id=windwerfer_winbcachefs
   (security A, e10 applied; coverage ~86% expected). If the job's "Coverage (Python)" step fails, its log
   shows the failing test; if coverage stays near 50%, the generic report was not imported: the scan log says
   why ("Sensor Generic Coverage Report").
3. Still open from R3b: copy `tmp/devcontainer-staged/` into `.devcontainer/` and rebuild; the Windows kit run.

## Verify
`cargo xtask ci` exit 0 and `cargo xtask verify` ok (kit harness 33 of 33) before each commit;
`python3 -I scripts/pycover.py /tmp/x.xml` (114 tests, about 9 s here). actionlint is not installed here: the two
workflow edits were not linted. No device, no VM, no sudo, no push, `.devcontainer/` untouched.

## Commits
1fab068, 383cc51, 66cf19b, 19659f6, and this records commit. Uncommitted: nothing.

## Next step
Thomas: push and read the dashboard. If a gap to 80% remains, the next candidates are realdev.py (133 missed)
and prepare_nvme.py (63), testable with the stand-in style of test_corpus.py's RealdevPartitions.

# HANDOFF: session R3b, finish R3: the kit's harness in git, pwsh for the container, the kit rebuild (2026-12-17)

## Goal
Brief: the R3b message on f624788 (owner decisions 2026-12-17 04:52 CET): item 0 (re-run the self-test on the
current kit), items 3 and 4 of `prompts/r3.md`.

## Done
- **Item 0:** kit of f624788 (`/var/tmp/r3b/kit0/`), R2's harness (`/var/tmp/r2/harness`, pwsh
  `/var/tmp/r2/pwshl`), bundle `/var/tmp/w2/bundle`: self-test **33 of 33 PASS**, `PASS unclean: opened as
  unclean ...` with the wording of 12a185f, not as admin (`/var/tmp/r3b/h0.txt`).
- **Item 3:** `scripts/real/harness/`: `run.sh` (R2's wrapper, now with `$PWSH`, a clear refusal if the
  script's `Is-Admin`/`File-Sha` change), `prelude.ps1` (CIM, `Get-Partition`, `cmd` stand-ins), `units.ps1`
  (parses; Partition-List, Quote-Arg, Unescape-Bcw/Escape-Manifest by syntax tree: 28 checks), `pty.py` (types
  the passphrase), `check.sh` (pwsh from PATH else `/var/tmp/bcw/pwsh-7.4.22`; units; kit.sh of the working
  tree; self-test exactly 33 checks with unclean; zero-image and one-member hints; encrypted at a terminal, the
  passphrase not shown; exit 77 + reason without pwsh, Wine or bundle, or with `BCW_SKIP_KIT=1`). xtask `kit`
  module: 0 and 77 are notes, anything else fails verify (4 tests). Docs: real-windows-test.md "How the kit is
  tested here" (stand-ins, what stays untested), development.md. Ran: `cargo xtask verify` 3m49s, note
  `kit harness: self-test 33 of 33, ... passed (PowerShell 7.4.22)`; the three skip paths; units on a mutated
  script: 3 WRONG, on an unparsable one: the parse error.
- **Set up here, outside git:** `/var/tmp/bcw/pwsh-7.4.22` (by the staged install-pwsh.sh from
  `/var/tmp/r2/dl/psl.tgz`), `/var/tmp/bcw/bundle` -> `/var/tmp/w2/bundle` (symlink: the harness's default).

- **Item 4:** kit of 982c6ad with `--manifests /var/tmp/bcw/nvme-kit` (the prepare-nvme output of
  2026-12-16): **`/var/tmp/bcw/kit/winbcachefs-real-kit-982c6ad.zip`** (8.6 MB, sha256
  `3267687455d0f27a9662727c4ded1c94f2db64ed9182d43bd71887df59e5e6d6`, also in the `.sha256` beside it); `nvme\`
  holds dev-plain.tsv, dev-replicas.tsv, encrypted-zstd.tsv, README.txt, results.toml. Its self-test through the
  in-git harness: **33 of 33 PASS**, bcw.exe says `winbcachefs 982c6ad` (`/var/tmp/r3b/kit-selftest-982c6ad.txt`).
  Records: ROADMAP sessions rows r3 and r3b, devlog.

## Decisions
- Harness default bundle `/var/tmp/bcw/bundle` (a stable name; `BCW_BUNDLE` overrides), here a symlink to w2's.
- The self-test count is pinned (33) in check.sh: a check that silently disappears fails verify; adding a
  self-test row means changing that number with it.
- Verify runs the full harness (about 4 min) as the decision of 2026-12-16 says; `BCW_SKIP_KIT=1` exists for a
  run that must be quick and is reported as a skip, never as a pass.
- GitHub's ubuntu runners have pwsh but no Wine: CI's `cargo xtask verify` runs the units there, then skips.
  Not seen yet (not pushed).

## `.devcontainer/` (the owner wants every change listed)
Writes to `.devcontainer/` were **refused again** this session ("sensitive file", despite
`.claude/settings.local.json`). Not worked around: the exact contents are staged in `tmp/devcontainer-staged/`
(gitignored). Nothing in `.devcontainer/` changed. To apply: `cp tmp/devcontainer-staged/{install-pwsh.sh,Dockerfile,README.md} .devcontainer/`.
- `install-pwsh.sh` (new): `install-pwsh.sh DIR [TARBALL]`, PowerShell 7.4.22 linux-x64, sha256
  `9de443bef974f219c98a33b0f4096aace7f30b42188f37a1b14c5da7e82c8a6a` checked before anything is unpacked; checks
  the unpacked pwsh starts and is 7.4.22, then replaces DIR. Why: the pin the decision asks for, usable with and
  without root. Tested: into `/var/tmp/bcw/pwsh-7.4.22` from R2's tarball, exit 0; a wrong file refused, DIR not made.
- `Dockerfile`: `libicu76` added to the apt list (pwsh needs ICU; libssl3 and libgssapi-krb5-2 are already in
  through curl); `COPY install-pwsh.sh` and a `RUN` into `/opt/pwsh`, `/usr/local/bin/pwsh` linked. Not built here.
- `README.md`: one bullet "The real-Windows kit's PowerShell" (the pin, the harness, the no-root install).

## What Thomas does next
1. Copy the staged files in and rebuild the container (or let a session do it once `.devcontainer/` writes are
   granted): `cp tmp/devcontainer-staged/{install-pwsh.sh,Dockerfile,README.md} .devcontainer/`, then
   `chmod +x .devcontainer/install-pwsh.sh`, commit, "Rebuild Container". Afterwards `pwsh --version` says 7.4.22
   and the harness uses it from the PATH; until then it uses `/var/tmp/bcw/pwsh-7.4.22` (survives rebuilds:
   /var/tmp is a volume).
2. Push (`main` is 982c6ad plus the records commit).
3. On the Windows PC: unpack `/var/tmp/bcw/kit/winbcachefs-real-kit-982c6ad.zip`, PowerShell (not as admin)
   `.\test-real.ps1 -SelfTest` (33 checks: now with v1.37-empty and unclean); then as administrator, the NVMe
   drive plugged in, the three lines of the kit's `nvme\README.txt` (N = the Samsung MZVLB256's disk number):
   `-Disk N -Partition 1 -Manifest .\nvme\dev-plain.tsv`, `-Disk N -Partition 2,3 -Manifest
   .\nvme\dev-replicas.tsv`, `-Disk N -Partition 4 -Encrypted -Manifest .\nvme\encrypted-zstd.tsv` (passphrase
   `test-only passphrase`). Send back the four `bcw-result-*.txt`. Optional for W13: plug the drive back in here
   afterwards; a session hashes it read-only against `results.toml`.

## Verify
`cargo xtask ci`, `cargo xtask verify` (now with the kit harness, note `kit harness: self-test 33 of 33 ...`):
exit 0 before each commit. No device touched, no prepare-nvme, no VM, no sudo, no push.

## Commits
982c6ad (item 3), and this records commit. Uncommitted: nothing (`tmp/devcontainer-staged/` is gitignored).

## Next step
Thomas: the three steps above. Then the SonarCloud session (the owner's order); after the Windows run, a session
records the NVMe results (W12 all members, W5 zstd, 4096-byte sectors) and the new self-test rows (W1, W8).

# HANDOFF: session R3, owner decisions from R2: W13, the kit's self-test, the harness in git (2026-12-16)

## Goal
Brief `prompts/r3.md` (929d68b): record the owner's decisions (W13 partial; v1.37-empty and unclean in the
self-test; the harness and a pinned PowerShell in git, run by `cargo xtask verify`); rebuild the kit.

## Done
- **Item 1 (records):** W13 `partial` (scorecard, ROADMAP table), the decisions in `docs/agents/decisions.md` and
  `docs/real-windows-results.md`.
- **Item 2 (self-test):** kit.sh ships `v1.37-empty` and `unclean` too. The bundle's `unclean.tsv` is the
  generator's intended tree (6008 paths); the kill left 239, and the contract compares that row with bcw on Linux.
  So kit.sh writes its manifest with the new `manifest.py --bundle BUNDLE ROW OUT`: bcw on Linux's recorded answers
  to `list -R` and `export` in `bundle.json`. test-real.ps1: an `unclean` check in the self-test (bcw says
  "recovering from unclean shutdown"), a note on any other source. Harness (the R2 one in /var/tmp/r2), kit of
  663b21d-dirty, bundle /var/tmp/w2/bundle: **33 of 33** (was 21: unclean 8, v1.37-empty 4), not as admin.
  test_corpus.py 51 of 51 (2 new).

## Stopped by the usage watchdog during item 3 (nothing of it in the tree)
- **Commits:** 663b21d (item 1), 12a185f (item 2), and this records commit. **Uncommitted: nothing**; item 3 had
  not written a file yet (writing `.devcontainer/install-pwsh.sh` needed a permission for `.devcontainer/` that was
  not granted).
- **Found for item 3:** the pin is PowerShell **7.4.22**, `powershell-7.4.22-linux-x64.tar.gz`, sha256
  `9de443bef974f219c98a33b0f4096aace7f30b42188f37a1b14c5da7e82c8a6a` (equal to GitHub's release digest and to
  R2's `/var/tmp/r2/dl/psl.tgz`). pwsh needs `libicu76`, which the Dockerfile does not install now (it comes in
  only through npm in quality_of_life.sh): add it. The Dockerfile's build context is `.devcontainer/`, so it can
  `COPY` an install script.
- **Plan for item 3** (decided, not started): `.devcontainer/install-pwsh.sh DIR` holds the pin and checks the
  sha256; the Dockerfile copies it, installs into `/opt/pwsh`, links `/usr/local/bin/pwsh`; until a rebuild,
  `install-pwsh.sh /var/tmp/bcw/pwsh-7.4.22` (no root). `scripts/real/harness/`: `run.sh` (R2's wrapper: Wine
  bcw.exe, Unix paths to `Z:\`, the copied test-real.ps1 with `Is-Admin` = false and File-Sha without the `\\?\`
  prefix), `prelude.ps1` (stubs of `Get-CimInstance`, `Get-Partition`, `cmd`), `units.ps1` (parse check;
  Partition-List, Quote-Arg, escaping by AST), `check.sh` (pwsh from PATH, else /var/tmp/bcw/pwsh-7.4.22; exit 77
  with a reason if pwsh, Wine, bcw.exe or the bundle `${BCW_BUNDLE:-/var/tmp/bcw/bundle}` is missing; kit.sh, then
  self-test 33 of 33, `-Image` zero and one-member hints, encrypted through a pty). xtask: a `kit` module run by
  `verify::run`, 0 = note, 77 = skip note, other = failure; a missing script is a note (verify's tests use temp
  repos). Docs: a section "How the kit is tested here" in real-windows-test.md (decisions.md already names it):
  what the stubs replace and what stays untested (Get-Disk, `-Disk/-Partition`, the `\\?\` prefix, CIM, admin).

## Next step
Grant the edit of `.devcontainer/`, then item 3 as planned above; then item 4 (kit rebuild: `/var/tmp/bcw/nvme-kit`
does not exist unless Thomas ran prepare-nvme; HANDOFF for Thomas, ROADMAP sessions row r3).

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit. `python3 -I scripts/corpus/test_corpus.py`: 51
of 51. The clock reads 2026-12-16 (CET) while R2's records say 2026-12-17; dates here follow the clock. Not pushed.

# HANDOFF: session R2, the first real-Windows results, kit fixes, the NVMe 4K preparation (2026-12-17)

## Goal
Brief `prompts/r2.md` (fe3fc5d): record the owner's run on a real PC (2026-12-16, kit 2f200a4); fix what it found
in the kit; prepare the NVMe 4K test; the exact command for Thomas.

## Done
- **Item 1 (records):** `docs/real-windows-results.md` (facts, what was not covered). Scorecard: W2, W3, W4, W11
  **done** (real PC); W1 partial (only the current version 1.40 on the PC), W12 partial (erasure coded, read
  from 2 of 3 members; all members present not yet). ROADMAP stage line, phases 1 and 3, sessions row r2,
  progress log. Still pre-alpha: W1, W5-W8 not on a real PC.
- **The third member of the SD card's erasure-coded filesystem:** realdev history: `dev-ec` formatted test
  partitions 2, 3, 4 (e1c52e7), later cases used 4 alone (`dev-encrypted`, 8a1539e). Read-only on 2026-12-17
  (`/var/tmp/r2/sd-hashes.txt`): first and last GiB of p2, p3 equal dev-ec's recorded hashes, of p4 equal
  dev-encrypted's. Proved: member 2 was p4 and is overwritten; the Windows run changed none of those 6 GiB
  (not the whole partitions).

- **Item 2 (kit fixes):** `test-real.ps1`: `-Partition 2,3` (or typed `2,3`) passes the members as one `;` list,
  `-Image a.img,b.img` too, and `-Manifest` compares the export as before; show-super's `Devices:` against the
  members given, with a hint; `invalid_sb_layout`/`invalid_sb_magic` say "No bcachefs superblock on ...";
  %TEMP% on a drive without a partition no longer throws (found by the harness, below). Self-test: one
  filesystem per manifest, `ROW.img` or `ROW-N.img`; the kit adds the bundle's `multi-2dev` (two members).
  Guide (EN/DE) and README: several partitions, the hint, the test passphrase `test-only passphrase`
  (`PASSPHRASE` in corpus.py, the whole string with the space).
- **How the kit script was tested:** PowerShell does not start under Wine 10 (7.7.1 and 7.4.22, portable zips,
  both die in .NET start-up, exception 0x80131501), so not "under Wine" as briefed. Instead Linux PowerShell
  7.4.22 (`/var/tmp/r2/pwshl`, from GitHub, sha256 checked) runs the kit's `test-real.ps1` with bcw.exe under
  Wine through a wrapper (`/var/tmp/r2/harness/run.sh`, not in git: it stubs `Is-Admin`, CIM, `Get-Partition`,
  `cmd` and the `\\?\` prefix). Self-test **21 of 21** (multi-2dev, names, v1.40-plain); `-Image` one member: the
  members hint, list exit 4; `-Image zero.img`: the superblock hint; `-Image m0,m1 -Manifest`: 7 of 7, 0
  differences; `Partition-List`: 5 accepted, 7 refused as meant (`harness/partlist.ps1`). Not tested: `Get-Disk`,
  `-Disk/-Partition` on real disks (Windows only; the VM's kit-check.sh can, not run: no VM work this session).

- **Item 3 (NVMe 4K preparation):** `scripts/realdev.sh prepare-nvme [--dry-run] OUT` ->
  `scripts/corpus/prepare_nvme.py`. Partitions only by name through realdev.sh/testdrive.sh; refused unless one
  disk, model MZVLB256HAHQ, on USB, exactly 500118192 sectors, 4096-byte physical blocks, no partition of it
  mounted (`/proc/self/mountinfo`) or held, each >= 2 GiB. Prints what it erases and the format commands, then
  wants `ERASE nvme1 nvme2 nvme3 nvme4` typed. Cases (corpus rows): `dev-plain` nvme1, `dev-replicas`
  nvme2+3, `encrypted-zstd` nvme4. Each: realdev's evidence checks, block size must equal the drive's physical
  4096, bcw for Linux reads it (`manifest.of_bcw`) into OUT/ROW.tsv = generator's manifest, write counters and
  first/last GiB unchanged around that read. OUT: manifests, results.toml, README.txt (Windows commands).
  `kit.sh --manifests OUT` puts them in the kit's `nvme\`. Guide: "The NVMe 4K test" (EN/DE); nvme-testdrive.md.
- **Tested:** test_corpus.py **49 of 49** (11 new: model SD/MMC, off USB, wrong size, 512-byte physical,
  mounted or held sibling, two disks, small partition, dry run asks nothing, only the exact words go on,
  a realdev refusal stops it, arguments, block size parsing). End to end on four 2 GiB sparse image files
  with a made-up sysfs (`/var/tmp/r2/e2e.py`, not in git): 3 cases 15 of 15 checks, block size 4096, unchanged;
  those manifests through the kit's test-real.ps1 (harness): dev-plain 7/7, dev-replicas (`-Image a,b`) 7/7,
  encrypted-zstd (`-Encrypted`, typed through a pty) 7/7, 0 differences each. **Not run on the drive**, not
  even `--dry-run` (the brief: the owner runs it).

## Decisions
- **No sudo, no host script.** AGENTS.md 1.1 and the test-image contract: the NVMe partitions only from
  `testdrive.sh path nvme`, only through `scripts/realdev.sh`; the hot-plug unit already hands them to the
  user in the container. A host script with sudo would bypass both and need the Debian-built oracle on
  Fedora. So it is a realdev.sh subcommand Thomas runs in the container.
- **Four partitions, five wishes:** plain, replicas=2 (two partitions), encrypted, zstd. zstd shares nvme4
  with encryption, as the corpus's `encrypted-zstd` row does; plain and replicas stay pure.
- No new rows in `DEVICE_ROWS`: `realdev.sh run` (the SD card's) is unchanged in what it formats.

## Open
- W13 and MOUNT/PORT-3-2 have real-PC evidence too (a real USB reader, raw `\\.\HarddiskNPartitionM`, the 6 GiB
  above unchanged); the brief limited the rows, so they are unchanged. Proposal: W13 partial now, done once the
  whole partitions are shown unchanged (`realdev.py --full-hash` style, or the NVMe run below).
- Proposal for the next kit: add `v1.37-empty` and `unclean` (both in the bundle) to the self-test: W1's old
  versions and W8 on a real PC at no cost.
- The harness that runs test-real.ps1 on Linux PowerShell with bcw.exe under Wine (`/var/tmp/r2/harness/`) is
  not in git; committing it needs PowerShell for Linux in the container (a new tool, the owner's call).

## Where the kit is
**`/var/tmp/r2/kit/winbcachefs-real-kit-a953ac0.zip`** (7.7 MB, sha256
`d4795726670bd68a2257ed8e09f98406219e7cac3c6bcada9cf29b4a87644222`): self-test 21 of 21 in the harness
(`/var/tmp/r2/kit-selftest-a953ac0.txt`). It has no NVMe manifests: those come from Thomas's run below.

## What Thomas runs (the NVMe 4K test)
In the dev container, the NVMe drive plugged in (`.devcontainer/testdrive.sh nvme` shows four `ready`
partitions), **no sudo**, from the repository:

```sh
scripts/realdev.sh prepare-nvme --dry-run /var/tmp/bcw/nvme-kit    # read the plan: only nvme1-4 of MZVLB256HAHQ
scripts/realdev.sh prepare-nvme /var/tmp/bcw/nvme-kit              # type: ERASE nvme1 nvme2 nvme3 nvme4
scripts/real/kit.sh --manifests /var/tmp/bcw/nvme-kit /var/tmp/bcw/kit /var/tmp/w2/bundle
```

The second command erases all four NVMe partitions (nothing else) and must end `prepare-nvme: ok`. Then on
the Windows PC, the new kit unpacked (`/var/tmp/bcw/kit/winbcachefs-real-kit-*.zip`), PowerShell as
administrator, steps 5-8 of `docs/real-windows-test.md`, and the three lines of `nvme\README.txt`, with N the
NVMe disk's number (2 last time):

```powershell
.\test-real.ps1 -Disk 2 -Partition 1 -Manifest .\nvme\dev-plain.tsv
.\test-real.ps1 -Disk 2 -Partition 2,3 -Manifest .\nvme\dev-replicas.tsv
.\test-real.ps1 -Disk 2 -Partition 4 -Encrypted -Manifest .\nvme\encrypted-zstd.tsv   # passphrase: test-only passphrase
```

**Send back:** the terminal output of the second Linux command (or `/var/tmp/bcw/nvme-kit/results.toml`), and
the three `bcw-result-*.txt` files from the kit folder (plus the self-test's, if run). Optional, for W13:
plug the drive back in here after the Windows run; a session can then hash the first and last GiB of each
partition read-only and compare them with `results.toml`, as it did for the SD card on 2026-12-17.

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit; `scripts/verify.sh 0`: exit 0 (a953ac0).
`python3 -I scripts/corpus/test_corpus.py`: 49 of 49. `scripts/realdev.sh selftest`: ok. Logs `/var/tmp/r2/`.
No VM started. Not pushed.

## Commits
8d6e64b (records), a01f8c9 (test-real.ps1, kit, guide), a953ac0 (prepare-nvme), and this commit (records).
Uncommitted: nothing.

## Next step
Thomas runs the commands above and sends the results; the next session records them (W12 with all members,
W5 zstd, 4096-byte sectors) and, if the hashes allow, W13.

# HANDOFF: session R1, the kit for the first test on a real Windows PC (2026-12-16)

## Goal
Brief `prompts/r1.md` (b9586d4): the owner's decisions; console gaps; a kit Thomas runs on a Windows PC of his own;
its guide; records.

## Where the kit is
**`/var/tmp/r1/kit/winbcachefs-real-kit-2f200a4.zip`** (5.8 MB, sha256
`6c01c25f3ad67e69f0389ad3472b4ffc1c71581018fde8c7ade7cb0823891397`, also in the `.sha256` beside it). Outside
git; rebuild it from any commit with `scripts/real/kit.sh OUT [BUNDLE]` (here: `BUNDLE=/var/tmp/w2/bundle`). The
guide is `docs/real-windows-test.md` (English and German), also in the zip.

## Done
- **8c0da6e decisions:** alpha needs a real Windows PC; Wine and the VM make a stage gate `partial` at most:
  W1-W5, W7, W8 flipped from done to partial ("partly"), W11's note says the VM does not count. New entry in
  `docs/agents/decisions.md` (the brief's owner decision, recorded as the brief asks). `/vm/winvm-msi` is the
  spare VM (winvm.md: `WINVM_DIR=/vm/winvm-msi WINVM_SSH_PORT=2223`).
- **5200ea4 console (item 1):** console.py: `Grüße-ß` on `umlaut.img` (the bundle's encrypted.img, passphrase
  changed by the oracle's `set-passphrase` in corpus.sh) and Ctrl-C at the prompt (exit -1073741510 =
  0xC000013A, nothing listed, nothing typed shown, cmd's next `set /p` echoes). corpus.sh from `clean`:
  **452 of 452, console 24 of 24**. **Windows Terminal** 1.24.11911.0 is inbox: driven by hand (scheduled task
  into the desktop session, QMP keys, screenshots): wrong then right passphrase and Ctrl-C behave as in
  ConPTY, nothing typed shown; not scripted (needs pixels), see winvm.md.
- **b7862e4 raw disks (patch 0013):** `\\.\PhysicalDriveN`, `\\.\HarddiskNPartitionM` open read-only
  (sharing writes), size and sector size by IOCTL, unaligned reads bounced through 4096-aligned whole sectors;
  Cargo patch now 0014 (windows-sys Win32_System_IO, Win32_System_Ioctl); `git am` at the pin gives the clone's
  tree (63635c3c). blkdev tests 5 of 5 under Wine (new: `reads_whole_sectors_for_any_range`).
  `start.sh --usb-disk IMG`: a read-only QEMU USB disk. **New unsafe sites (2):** `blkdev.rs` `ioctl()`'s
  `DeviceIoControl`, and `read_bio`'s slice over a mapped bio page (the bounce copy needs a slice).
- **e444e31, 2f200a4 the kit (item 2) and guide (item 3):** `scripts/real/` (kit.sh, manifest.sh/.py,
  test-real.ps1, README.txt), `scripts/winvm/kit-check.sh`, `docs/real-windows-test.md`; `bcw version` names
  the winbcachefs commit (`BCW_COMMIT` at build time, else "commit unknown"). manifest.py: 6 unit tests in
  test_corpus.py (39 of 39 pass).

## Tested, where
- VM (`/vm/winvm`), from `clean`, `kit-check.sh` with the kit of 2f200a4 (07:20-07:25 UTC): self-test **14 of 14**
  (v1.40-plain by export, names by one cat a file as export refuses its names); disk 1 (256 MiB, bcachefs on the
  whole disk) and disk 2 (512 MiB GPT, zstd bcachefs on partition 1), both read-only USB: **7 of 7** each,
  0 differences from their Linux manifests (made by `manifest.sh --bcw` with Linux bcw; equal to the
  generator's). Image sha256 unchanged. `-Encrypted` at a console (ssh -tt) with the 2f200a4 script on the
  e444e31 kit: right passphrase 7 of 7, wrong one refused, neither shown. Disk 0 (Windows) refused.
- Disks and manifests: `/var/tmp/r1/disks/` (usb-whole.img, usb-gpt.img, their .tsv, disks.sha256). Results:
  `/var/tmp/r1/kit-check/`. corpus.sh from `clean` with patch 0013's bcw.exe (07:50-07:57 UTC):
  **452 of 452, console 24 of 24** (two earlier tries stopped at their first ssh command: the guest's banner
  took over the 10 s ConnectTimeout just after boot; e9dc6b5 makes it 60 s). Not tested: a real PC (the point of the kit), a disk with 4096-byte sectors,
  a filesystem bigger than 0.5 GB, the DIR mode of manifest.sh on a real read-only bcachefs mount (no mount here).

## Decisions
- The kit links WinFsp 2.2 (`winfsp-2.2.26323.msi`, sha256 36ce01f9... as GitHub publishes it, equal to the file
  fetched into `/vm/winfsp/`) instead of bundling it: there is no mount yet, so nothing needs it.
- The native manifest is the corpus format (trees.py); a tree must be on a read-only mount (a read-write mount
  would change access times), else `--bcw`. Directory size and mtime are not compared (as the corpus).
- test-real.ps1 hashes by one export into %TEMP% when it fits and is not on the disk read; else one `cat` a file.
- The self-test images are the bundle's `v1.40-plain` and `names` with their generator manifests.

## Open
- Thomas runs the kit on a PC; his result files decide W1-W8 (alpha) and W13/PORT-3-2.
- Nothing else from this brief.

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit; `scripts/verify.sh 0`: exit 0 (b7862e4).
`scripts/port-tests.sh bcw`: 12 of 12. Logs `/var/tmp/r1/`. VMs stopped. Not pushed.

## Commits
8c0da6e, 5200ea4, b7862e4, e444e31, 2f200a4, e9dc6b5 (ssh banner timeout 60 s), and this commit (records). Uncommitted: nothing.

## Next step
Thomas pushes, copies the zip to a Windows PC and follows `docs/real-windows-test.md`; the result files come back.

# HANDOFF: session S1, the SonarCloud findings (2026-12-15)

## Goal
Brief `prompts/s1.md` (d26fbdd): the 205 open SonarCloud issues of the analysis of 0a0ae55 (gate ERROR).

## Done (from the public API, 205 open: S7688 162, taint 34, S8786 2, S6506 2, S3518 2, S2583 1, S2612 1, S5443 1)
- **1c3d901 trees.py:** S3518 x2 and S2583 are one false positive: Sonar reads `b"..." % i` (i = 0) as a modulo
  by zero and the rest of the loop as unreachable. The two indices are now tuples (`% (i,)`). S2612: `gen()` no
  longer sets the process umask; it chmods directories 0755 and the FIFO 0644. Manifests of all 8 generators
  byte-equal to before under umask 022, 077, 002.
- **9afeec8 fuzz:** S5443: seed.py writes to DIR, else `$BCW_FUZZ_SEEDS`, else `tempfile.mkdtemp()`, and prints
  `BCW_FUZZ_SEEDS=`; `common.rs` has no default any more (exit 2 with a message; CI sets it). S8786: the root
  node found by two searches, equal to the old regex on 4 images x 3 btrees. hardening.md commands updated.
- **ee3beaf console.py:** S8786: `text.split(b"\n")`, equal to `re.split(rb"\r*\n")` after rstrip (20000 inputs).
- **dacb6f2 quality_of_life.sh:** S6506 x2: `--proto '=https' --tlsv1.2`. The Claude Code line ran the Windows
  installer (`install.cmd`, `del`) in the Linux container, so it never installed; now `install.sh`.
- **37ccff9 `[[`:** 123 tests in 24 bash files (117 flagged lines, plus the unflagged lib.sh x2 and bcw-hot-node).
  No `-a`/`-o`, every `=` right side quoted or a plain literal. `WINVM_MEM` gets `^[0-9]+$` first, as `[[`
  would read a non-number as 0. `testdrive.sh` (info, path, nvme): output and exit equal to before.
- **fa990b1 sonar-project.properties:** multicriteria e1-e8 (S8701/S8703/S8705/S8707 on `scripts/**`,
  `fuzz/**`), e9 (S7688 on `scripts/run-gated.sh`, not edited). Reasons: `docs/agents/sonarcloud.md`.

## Expected after the push (not seen: SonarCloud only updates after the push)
126 fixed in code, 79 ignored: 0 open. Reliability and security A. Risk: S2612 may come back on the new
`os.chmod(..., DIR_MODE)` (0755: others may read) if Sonar resolves the constant; that is the corpus contract (the
mode the image records), so mark it Safe in the UI rather than change it. **The gate stays ERROR** on
`new_coverage` 56.9% < 80% (Rust lcov since 2026-12-05), which this brief did not cover.

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit; `scripts/verify.sh 0`: exit 0 (includes
test_corpus.py 32 OK and test-nvme-testdrive). shellcheck is not installed (no sudo): `bash -n` on every file
instead. Logs `/var/tmp/s1/`. Not pushed.

## Commits
1c3d901, 9afeec8, ee3beaf, dacb6f2, 37ccff9, fa990b1, and this commit (records). Uncommitted: nothing.

## Next step
Thomas pushes; check the new analysis (open issues 0, or the S2612 above), then the coverage condition.

# HANDOFF: session W2b, W2 finished and the heap corruption on `unclean` fixed (2026-12-15)

## Goal
Brief `prompts/w2b.md`: finish W2 (console.py), then the heap corruption by the manager's option (a).

## Done
- **Item 1, db81ba9:** `scripts/winvm/console.py` with a control (cmd's echoing `set /p` must show what is typed),
  called by `corpus.sh` after check-bundle. From `clean`: console **16 of 16**, corpus 448 of 452 (before the fix).
- **Item 2, 7823a92:** patch `0004-journal-read-allocate-a-replay-at-the-layout-its-Thi.patch`:
  `JournalReplay::alloc()` makes the replay with `ThinBox::pin_init()`, at the layout the drop frees at (was
  `kvzalloc()`, aligned up to a page; freed at align 8). Old 0004..0012 are now 0005..0013, otherwise unchanged;
  `git am` on a fresh clone at the pin gives the clone's tree (a29b0ea2). Message written for Kent as is; gap G18.
  Regression check: `corpus.py`'s `Wine` program runs bcw.exe with `WINEDEBUG=-all,warn+heap`; a heap warning
  makes the answer `0xC0000374`. Before the patch, `check-bundle` under Wine: 449 of 452 (`unclean` list and
  export); after it no warning. **VM from `clean` with the patch: 452 of 452, console 16 of 16, exit 0**
  (12 min 56 s). `scripts/verify.sh 1`: exit 0, 16:45:45-17:52:16 UTC, log `/var/tmp/w2b/verify1.log`: engine
  138 native, 160 under Wine (3 ignored); bcw 12 + 12; loom 9; differential 18 images, 20658 of 20658;
  hostile 576 variants, 576 clean.
- **Item 3, 86f4e2e:** `winvm.lock` pins `OpenSSH-Win64-v10.4.0.0.msi` (PowerShell/Win32-OpenSSH release
  10.4.0.0p1; the SHA-256 GitHub publishes for the asset, equal to the file's; fetched by hand into `/vm/openssh/`).
  `create.sh` puts it on the stick; `bcw-setup.ps1` installs the server from it and adds its directory to the
  machine PATH (sshd runs `sftp-server.exe`, which scp needs, through cmd: without it every scp failed
  "Connection closed"); Windows Update stays the fallback. From scratch in `WINVM_DIR=/vm/winvm-msi` (port 2223):
  first ssh login after **55 min** (W1: 125); `corpus.sh` there: 452 of 452, console 16 of 16.
- **Item 4:** this section, devlog, ROADMAP sessions rows (w2, w2b) and its stage line, W11's note (evidence only).

## Decisions
- Patch 0004 goes after the three Linux-valid edits and before the cfg hooks; layout.md lists the series.
- The regression test is unsafe-free (our Rust stays so): Wine's own heap check, not a checking allocator in our tree.
  A heap warning becomes exit `0xC0000374` in corpus.py, so every comparison and the hostile run count it.
- The rebuild proof ran in a second VM directory, so /vm/winvm (inbox OpenSSH, `clean`) was not replaced.
  /vm/winvm-msi (about 22 GB, snapshot `clean`, OpenSSH 10.4) is left in place; delete it or adopt it as the
  VM as the owner prefers.

## Open
- W11 (stage gate) stays `missing`: the encrypted row and the console ran on the Windows 11 VM, not on a
  dedicated machine. Whether a VM counts for beta is the manager's call.
- The report of patch 0004 upstream: phase 4, the owner's call (G18).
- Not tested: Windows Terminal itself, a non-ASCII passphrase, Ctrl-C at the prompt (G11).

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit. Logs: `/var/tmp/w2b/` (verify1.log,
vm1..vm4 toml/log/out, create-msi*.log). Both VMs stopped; `clean` of /vm/winvm unchanged. Not pushed.

## Commits
db81ba9, 7823a92, 86f4e2e, and this commit (records). Uncommitted: nothing.

## Next step
Thomas pushes; CI's `port-windows-corpus` should now pass the `unclean` row too.

# HANDOFF: session W2 stopped by the watchdog; item 1 committed, item 2 half done, NEED_MANAGER (2026-12-15)

## Goal
Brief `prompts/w2.md`: the corpus bundle and the console passphrase prompt (G11) on the Windows 11 VM.

## Committed
- **Item 1, 7d1a40d:** `scripts/winvm/corpus.sh BUNDLE RESULTS`: from `clean`, one command, builds bcw.exe, boots,
  runs `corpus.py check-bundle` in the guest under Python.org's embeddable Python 3.15.3 (pinned in `winvm.lock`,
  SHA-256 equal to the one python.org publishes), copies the counts out, stops. `check_lock` takes names now.
  Run: 4 min 38 s, **448 of 452** (bundle made here: 452 of 452 on Linux). The 4 failures: the `unclean` row's
  `list` and `export` abort with `0xC0000374` (heap corruption). Recorded in winvm.md, gaps G2 and G10, DIST-1.

## NEED_MANAGER: the heap corruption is upstream's
Cause, found natively with a layout-checking global allocator in a scratch copy of bcw (`/var/tmp/w2/bcw-check`,
not committed): `JournalReplay::alloc()` (`fs/journal/read.rs:86`) takes memory from `kvzalloc()`, which
`kv_layout()` aligns up to a page (4096 here); `ThinBox`'s drop frees it through `RcuFreeing::free`
(`fs/util/maybe_rcu_alloc.rs:488`) by `Layout::for_value`, align 8. glibc ignores the layout; Windows' std
allocator then passes an interior pointer to `HeapFree`. All 7 mismatches in the corpus are this one, `unclean`
only (Wine shows the same 7 as `warn:heap` "invalid block type"). Not in the port, so not fixed (brief).
Options: (a) a new patch in `patches/` on `fs/journal/read.rs` allocating with the layout ThinBox frees by
(narrow, but outside os/windows_user: widens the upstream diff), and later an upstream report with results;
(b) a Windows-own allocator that frees regardless of layout (copy of linux_user/alloc.rs in os/windows_user, or
a global allocator crate in bcw: a new dependency); (c) leave it, unclean images abort on Windows.
**Recommendation: (a)**, with a regression test (the scratch checker as a test allocator), and (a)'s fix
offered upstream when the manager says so.

## Uncommitted (half-done item 2, in the working tree, not stashed)
- `scripts/winvm/console.py`: drives `bcw.exe list -R` of the bundle's `encrypted.img` at a real Windows console:
  local pty -> `ssh -tt` -> Windows sshd's ConPTY (conhost, as under Windows Terminal). With a pty Windows' sshd
  ends every session with status 0, so the remote is `cmd /v:on /c "... & echo bcw-exit=!errorlevel!"`.
  **Ran once by hand in the VM from `clean`: 12 of 12**: right passphrase exit 0 with Linux's listing; wrong then
  right: asked twice, "incorrect passphrase" once, exit 0; wrong then Ctrl-Z Enter: exit 4, `no_encryption_key`;
  neither passphrase shown in any case.
- `scripts/corpus/test_corpus.py`: tests of console.py (`plain`, `in_order`, `exit_code`, `drive` against a stand-in
  prompt); all pass (`python3 -I scripts/corpus/test_corpus.py`).

## Next step
1. Add a control to console.py: cmd's echoing `set /p` prompt must show what is typed, so "not shown" means
   something. Was being tried with Ctrl-C at the prompt (exit code, echo back afterwards) when stopped: no result.
2. Call console.py from `corpus.sh` after check-bundle (copy the unpacked `encrypted.img` in; ssh argv from
   `common_opts`), rerun `corpus.sh` from `clean`, record in winvm.md, G11 and FEAT-8; commit console.py with
   its tests.
3. Item 3 (pinned OpenSSH package) and item 4 (ROADMAP sessions row) not started.

## Verify
`cargo xtask ci`, `cargo xtask verify`: exit 0 before 7d1a40d. Gates not run on the uncommitted files.
VM: stopped. Logs and bundle: `/var/tmp/w2/` (bundle, vm-results.toml, vm-results.toml.log). Not pushed.

# HANDOFF: session W1, a Windows 11 test VM (2026-12-15)

## Goal
Brief `prompts/w1.md`: a Windows 11 VM in this container that anyone can rebuild from scripts; a first run of bcw.exe on real Windows.

## Done
- **Items 1-2, 2548cbe:** `scripts/winvm/` (create, start, stop, status, ssh, copy-in, copy-out, snapshot, screen, `qmp.py`,
  `winvm.lock`, `unattend/`). QEMU/KVM q35, swtpm TPM 2.0, OVMF Secure Boot with Microsoft keys, QMP socket, user net with
  only 127.0.0.1:2222 -> 22. Answer file on a read-only vvfat USB stick (no xorriso, mtools or wimtools needed). Windows 11 Pro,
  generic key; user `bcw`; OpenSSH server, key-only, key in /vm/winvm. State only under /vm/winvm.
- **Item 3, 849470b:** the one install ran end to end without a manual step, 09:39-11:45 UTC, **125 min** to the first ssh
  login (80 min of it the OpenSSH download from Windows Update). The shell that ran `create.sh` hit this agent's 2-hour
  background limit at 120 min; the VM went on alone, so `create.sh --resume` was added and finished it (ssh, `ver`, shutdown,
  snapshot `clean`). `status.sh` needed `qemu-img -U` while the VM runs.
- **Item 4:** bcw.exe (windows-gnu release, built as `port-tests.sh` does) in the VM over ssh: `--version`, `list -R`, `list`,
  `show-super`, `cat /d0/f0.txt` of `v1.40-plain.img`, each **byte-equal** to native bcw on Linux. No failures, so no port bug.
- **Item 5:** `docs/agents/winvm.md`; G10 and DIST-1 (`partial`); ROADMAP sessions row.

## Decisions
- AHCI disk and DVD, e1000e network: inbox drivers, so setup needs no driver path or drive-letter guess. virtio-win is pinned
  and checked, not used.
- Snapshots offline: qcow2 internal snapshot plus copies of the UEFI vars and TPM state (`savevm` cannot: raw pflash vars).
- 4 GiB RAM by default (`WINVM_MEM`, capped at 6 GiB). Automatic updates, sleep, hibernation and device encryption are off.
- No swtpm_setup: swtpm creates the TPM state itself (no EK certificate); Windows setup accepted it. No LabConfig bypass.

## Not done
- The corpus bundle in the VM: `check-bundle` needs Python on Windows (not installed; would mean a download in the guest), or a
  corpus.py runner that calls bcw.exe over ssh. Recorded in G10.
- The console passphrase prompt on real Windows (G11), WinFsp, real devices.

## Verify (this box, 2026-12-15)
`cargo xtask ci`, `cargo xtask verify`: exit 0 before each commit. `scripts/winvm/ssh.sh 'ver'`: `Microsoft Windows [Version
10.0.26300.9457]`. stop, `snapshot.sh restore clean`, start (55 s to ssh), `ver`, stop: ok, and a file made before the restore
was gone. Password login: `Permission denied (publickey)`. In the guest: Windows 11 Pro, Secure Boot on, TPM ready, C: decrypted.
Nothing under /vm is in git.

## Commits
2548cbe, 849470b, and this commit (docs and records). Uncommitted: nothing. Not pushed.

## Next step
A runner for `corpus.py check-bundle` against bcw.exe in the VM (over ssh, or Python in the guest from a pinned package),
then the console prompt (G11) on the VM. Faster rebuilds: a pinned OpenSSH package on the answer-file stick.

# HANDOFF: session C3-fix, the exit -9 under Wine found and fixed; verify.sh 1 passes (2026-12-15)

## Goal
Brief `prompts/c3-fix.md`: the manager's `scripts/verify.sh 1` after C3 failed once (`encrypted-zstd: list, a wrong
passphrase: exit -9`); find the cause, fix it, run the check to its end.

## Cause
Not C3 and not the process teardown at 21:25: the same failure was seen in session C (`encrypted`). Reproduced alone:
13 of 1790 runs of `wine bcw.exe list` with a wrong passphrase (fresh Wine session each), 0 of 40 native. wineserver sends
the SIGKILL, after bcw has printed everything and wineserver has the exit code 4. The process hung in glibc's `exit()`:
Wine stops other threads with `pthread_exit()` from a signal handler, which leaves a lock (loader, TLS, malloc arena) held
when it hits a thread inside libc; three stack dumps showed three such cycles. The busy thread is our `rcu-callbacks`,
freeing what the failed open queued. Wine only; real Windows ends threads in the kernel. Note: `docs/agents/wine-exit.md`.

## Fix, 1109da5
`bcw::engine::settle()` (an `rcu_barrier()` once the engine has started), called by `main()` before `exit`. After it:
0 of 990 runs. No retry, no timeout changed; corpus.py is unchanged.

## Verify (this box, 2026-12-15 00:10:49-00:56:49 UTC, log /var/tmp/c3fix/verify1.log)
`scripts/verify.sh 1`: exit 0. Gates, corpus script and NVMe script tests; engine 138 native, 160 under Wine (3 ignored,
1 skipped), console test ok; bcw 12 + 12 under Wine; loom models 9; differential 18 images, **20658 of 20658**; hostile
18 rows, 576 variants, 576 clean, 0 crash, 0 hang; floors met. The first start failed at the floors gate only because the
manager's failing `corpus-results.toml` was still in the working tree; it was restored to the committed file first.

## Only a push proves
Unchanged from C3 (next section): the Windows jobs `port-windows` (gnu, msvc), `port-corpus`'s bundle and
`port-windows-corpus`, and one canary run by hand. On real Windows `settle()` costs one barrier; it was not run there.

## Commits
1109da5 (fix and note), and this commit (records). Uncommitted: nothing. Not pushed.

## Next step
Thomas pushes and starts the canary once (`gh workflow run canary.yml`); read the Windows jobs' logs.

# HANDOFF: session C3 stopped by the watchdog, all items committed (2026-12-14)

## State
C0, C1, C2 and C3 of `prompts/c3.md` are done and committed; details, evidence and what only a push proves are in the next section.
Committed: 52c0cd3, 49e8372, cb7ee59, d1a91ec, 585136a, and this commit. Uncommitted: nothing. Not pushed.

**`scripts/verify.sh 1` did not finish.** It started at 21:16 UTC and was ended a minute later, during the native engine tests.
Passed before that: the gates, the corpus script tests, the NVMe script test. **No result** after C2's change of
`corpus.py` for: the full differential (18 images, 20658 checks expected), the hostile corpus, the console test, the RCU models.
The eight CI rows and the refusals did pass with the new script (457 of 457, the same counts as the old one).
Log: `/var/tmp/c3/verify1.log`.

## Next step
Run `scripts/verify.sh 1` to its end on the box (about an hour). If it passes, Thomas pushes and starts the canary once
(`gh workflow run canary.yml`); then read the Windows jobs' logs.

# HANDOFF: session C3, Windows CI (2026-12-14)

## Goal
Brief `prompts/c3.md`: cleanup plan point 9, and before it the stale HANDOFF entry and `post-setup.sh`.

## Done
- **C0, 52c0cd3:** session D's block about D4 removed (D4 is in 1b3c202); `cargo xtask verify` no longer says "pause the loop".
- **C1, 49e8372:** `post-setup.sh` clones at the pin, read with `upstream_field` of scripts/lib.sh; a clone that is elsewhere
  is left and named. Proved on a copy of the repository with sudo, rustup and wineboot stubbed and this box's clone as the
  remote: fresh clone at 11c35f7, a second run changes nothing, `apply-patches.sh` applies 12 patches (tree ebe4f4a2, as
  here), a third run leaves the patched clone and an uncommitted edit. Not run: the real script with the network. The extra
  command is out of CONTRIBUTING.md; development.md and verify-setup.sh never had it. .devcontainer/README.md said to copy
  the folder into a new project; the script needs the repository, so it says that now.
- **C2, cb7ee59:** `corpus.py bundle` and `check-bundle`. The comparisons exist once: they ask the oracle, bcw on Linux and
  bcw.exe through one interface (`Program`), and the first two can be recorded and played back. `bundle` runs the checks with
  bcw on Linux in bcw.exe's place and writes nothing if one fails. `pty` and `termios` are imported by `type_passphrases()`
  only. `realdev.py` uses the same interface now. Format: the test-images contract, "The bundle"; entry in decisions.md.
- **C2, d1a91ec:** `ci.yml`: `port-windows` (windows-gnu and windows-msvc, the engine's and bcw's tests) replaces
  `port-windows-msvc`; `port-corpus` uploads the bundle (3 days); `port-windows-corpus` (windows-gnu) checks it and puts the counts in the job
  summary. Both Windows jobs are `continue-on-error` (G17). `port-tests.sh` has the modes `windows TARGET`, `bundle`, `check-bundle`.

## Decisions
- The corpus is a job of its own, so that the tests on Windows do not wait for `port-corpus` or fail with it.
- It is windows-gnu only: what Wine tests and what we ship.
- The strict `cargo check` for MSVC is gone with its job: until `port-windows` gates, a break of the MSVC build is a red job in a green run.
- decisions.md has an entry although AGENTS.md section 5 asks first: the brief names the decision, and a contract changes only with one.

## Assumed about the Windows runner, not known
- `x86_64-w64-mingw32-gcc` is on PATH, in Git Bash too, and links with Rust's windows-gnu std (posix threads; its C runtime may be UCRT
  where Rust's std uses msvcrt). A step prints `gcc -v`.
- rustc finds MSVC's `link.exe` itself and not Git Bash's `link`.
- bindgen's crate builds without libclang (our build script returns before using it); `python` is Python 3.8 or newer.

## Only a push proves
Push to `main` (Thomas) starts CI:
1. the new jobs parse on GitHub and start (actionlint is clean);
2. `port-windows`: the MinGW link, the MSVC link, and how many tests pass on each;
3. `port-corpus`: `unclean` is killed in time on that runner (a format that finishes first fails the bundle step, and so this
   job, which gates), the upload, then the download in `port-windows-corpus`;
4. the Windows counts. Expected from here: 8 images, 452 checks;
5. `continue-on-error`: a failed Windows job leaves the run green. When a job has passed, remove its line (G17).
The canary's changed `wine` job (session D) needs one run by hand: `gh workflow run canary.yml`.

## Verify
With `source /var/tmp/bcw/env.sh`, on the box:
- `cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask
  roadmap --check`, actionlint 1.7.12 on all workflows: exit 0. `python3 -I scripts/corpus/test_corpus.py`: 24 tests pass (16 before).
- `corpus.py bundle` from the existing images: 452 of 452, 23 MB on disk, 22 MB of it images. `check-bundle`, bcw.exe under Wine: 452 of 452.
- `check` live under Wine on the same 8 rows, old script and new: 457 of 457 each, the same counts. The 5 more are the typed passphrases.
- One byte changed in `v1.40-plain.tsv`: exit 1, 450 of 452. One byte changed in `v1.40-plain.img`: exit 1, the image is refused.
- `scripts/port-tests.sh bundle` and `check-bundle`, with `unclean` built anew, as CI runs them: 452 of 452.
- `scripts/port-tests.sh windows x86_64-pc-windows-gnu` under Wine: engine 160 pass (3 ignored, 1 skipped), doc tests 28, bcw 12.
- `scripts/verify.sh 1`: **not finished**, see the section above.
- Not run: anything on Windows or GitHub; MSVC (no linker here); `realdev.py` on a device after its change (its unit tests pass); shellcheck (not installed).

## Open
- The Windows runs above. `scripts/realdev.sh run` should run once before its results are next relied on.
- As before: moving HANDOFF.md, log/devlog.md and prompts/ to docs/agents; BB-12, BB-14; a new hostile run.

## Commits
52c0cd3, 49e8372, cb7ee59, d1a91ec, and the records. No uncommitted work. Not pushed.

## Next step
Thomas pushes and starts the canary once. Read the Windows jobs' logs, fix what they find, then remove `continue-on-error` job by job.

# HANDOFF: session D, documents, the sessions table, two fixes (2026-12-14)

## Goal
Brief `prompts/docs-d.md`: cleanup plan points 8 and 10, a measured sessions table, the canary's Wine job, the NVMe script test.

## Done
- **D3, c537962:** the canary's `wine` job: the apply step continues on error, the rest runs only if it succeeded, and one
  summary step prints the warning and says which happened (series does not apply, or tests do not build or pass). The job-level
  `continue-on-error` is gone there, and stays on `reused`. A failed set-up (apt, Wine prefix) still makes the job red, as in
  the main canary. actionlint 1.7.12 is clean; the summary script ran with all three outcomes.
- **D1.2, e72f56d:** `docs/agents/prior-art.md` deleted (288 lines); its one live mention was in layout.md.
- **D1.3, 627313a:** `upstream-style-check.md` and `design/bio-queue.md` are now in `docs/agents/`.
- **D1.6, f2669a4:** two old briefs had a name; replaced, with a decision entry.
- **D1.1, b6edcf9:** `CONTRIBUTING.md` (117 lines); AGENTS.md from 271 to 228 lines, its section numbers kept because other files cite them.
  The set-up's patch steps were run in a fresh clone: 12 patches, tree ebe4f4a2, the same as here. README: two test drives, not one
  card; verify refuses `Co-Authored-By` AI trailers, not every attribution.
- **D2, 618abdd:** "Measured sessions" in the ROADMAP, 14 rows. Every time in the brief matches the gated logs. cleanup-a has no end.
  The supervisor's checklist in claude-loop.md says that the manager appends the rows; its item 4 no longer forbids our trailers.

**Found already done (session A):** D1.5, no hour estimates in gaps.md or AGENTS.md; D1.7, every stale sentence the brief lists, and
the decision "read-only; write support is not planned" (2026-12-13, point 6); D1.3, `write-gate.md` was deleted then.

## State
Stopped by the usage watchdog. D1, D2 and D3 are committed. D4 was refused by the session's permission mode; the manager applied it in 1b3c202.

## Open
- `HANDOFF.md`, `log/devlog.md` and `prompts/` stay where they are. Moving them goes with `run-gated.sh`, `xtask/src/hygiene.rs`,
  `verify.rs`, `unsafe_scan.rs`, their tests and .gitignore: a later manager step.
- Only a push and a Canary run prove D3 on GitHub.
- Intended hits of the name search: `prompts/cleanup-a.md`, `prompts/cleanup-review.md`. "phase 5" is left in history, the briefs,
  cleanup-plan.md, and quality-review.md:54, a dated review that quotes an old comment.
- `.devcontainer/post-setup.sh` clones upstream's master, and `apply-patches.sh` then says "already ahead of the pin; nothing
  applied" with exit 0. CONTRIBUTING.md has the extra command; the better fix is in one of the two scripts. Not done, out of scope.
- The devlog's "slice 3" (2026-12-06, 20:46-20:55 +07) also has both times; left out because the brief's list does not name it.

## Verify
With `source /var/tmp/bcw/env.sh`, on the box, the NVMe drive plugged in:
- `cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
  `cargo xtask roadmap --check`: exit 0. `python3 -I scripts/corpus/test_corpus.py`: 16 tests pass.
- `scripts/verify.sh 1` failed in the session at the NVMe script test (D4). At 1b3c202, run by the manager, it passes: 18 images,
  20658 of 20658 checks, hostile 576 of 576 clean.
- D4's fix on a copy: the test passes with the drive plugged in; a trace has no path under `/dev/bcw-hot/`. Its node directory is
  always an empty one of its own, which is also the "no nodes" case.
- `scripts/verify.sh 1` in a clone of 618abdd with D4's patch: **not finished**, the session was stopped during the corpus
  step. Passed before that: the gates, the NVMe script test, engine tests 138 native and 160 under Wine, the console test, `bcw`,
  `bcw-wine`, the RCU models. **No result** for the full image differential and the hostile corpus. No port, corpus or bcw
  code changed in this session. Log: `/var/tmp/docs-d/verify1-scratch.log`.
- Not run: real devices, anything on GitHub.

## Commits
c537962, e72f56d, 627313a, f2669a4, b6edcf9, 618abdd, and this HANDOFF/devlog commit. No uncommitted work. Not pushed.

## Next step
Thomas pushes; then one Canary run by hand (`workflow_dispatch`). Then C3 (plan point 9).

# HANDOFF: cleanup session C, checks: C1 and C2 (2026-12-14)

## Goal
Briefs `prompts/cleanup-c.md` and `prompts/cleanup-c-resume.md`: remove the duplicates D3-D13 (C1), `cargo xtask reused` (C2).

## Done
- **D3, D9, 8223017** (the session the usage cap stopped): `corpus.Exit`, `run_both()`.
- **D5, D6, 8eaac24:** `corpus.make_image()` makes seed.py's images too, so its unclean one gets the retry; `checked()` replaces
  `run_format()` and seed.py's copy. It is in corpus.py, not trees.py as planned: `format_killed()` is there. superblock.py names
  its offsets, common.rs the four it repeats. A fake oracle that exits 9 shows seed.py still prints command, code, stdout and stderr.
- **A flaky unit test, 75616dc:** the `FormatKilled` tests patched `time.sleep` for subprocess as well and failed on a busy machine
  (5 of 6 runs of the old commit, with a corpus run beside them); 8 of 8 pass since, under the same load.
- **D8, ccd3d84:** `xtask/src/files.rs` (`write_or_check()`, `append()`), and one `--check` parser in cli.rs.
- **D13, e3bf87c; D12, 3146250:** the guards are gone (the lockfile one in audit.yml too: dead once the script runs);
  `cargo fuzz list` prints the same five targets.
- **D11, 4e9b6bf:** two composite actions, `setup-rust` (version from rust-toolchain.toml, cache) and `setup-port` (packages,
  MinGW, Wine prefix, then setup-rust). Not identical: `port-windows-gnu` now takes the posix MinGW as every other job does;
  Wine's directory goes on PATH only where `wineserver` is missing. The `detect` job stays in two workflows, now three steps each.
- **D4, aada1eb:** `scripts/port-tests.sh native|wine|bcw|bcw-wine|rcu|corpus`. `native` takes cargo arguments, because CI tests all
  of bcachefs-tools and verify.sh only the engine; that difference is kept. In CI the console test is no longer a step of its own.
- **D2, D7, D10:** nothing to do (decision 4; sessions A and B).
- **C2, bb38262, dec04c4:** `cargo xtask reused OLD NEW`. From the `.d` file: 56 reused files, the plan's number. Followed: the seven
  of the plan, plus `linux_user/mod.rs` (our mod.rs, sys.rs) and `shim/src/wrapper.h` (shim_bindings.rs). From 11c35f7 to the
  clone's origin/master (ef1adad, 2026-12-12): 17 reused and 3 followed files changed. Its use in a pin bump: docs/agents/layout.md.
- **Canary, dec04c4:** two more jobs, each `continue-on-error`: `reused` (list from a build at the pin, so it is there when master
  does not build) and `wine` (engine and console tests on master). Neither goes into `canary.txt`.

## Flaky observation
In the manager's verification run the full differential failed once: `encrypted: list, a wrong passphrase: exit -9 (native 4), want 4`
(20657 of 20658); the rerun passed. -9 is a SIGKILL of the Wine process. Looked at briefly: nothing in corpus.py kills that
command, the kernel's `oom_kill` counter is 0 in two days of uptime, and a `wineserver -k` ended a test `wine cmd` with
exit 1, not -9. Cause unknown. Both full runs of this session passed. If it comes back, note what else ran on the box.

## Open
- **Only a push proves on GitHub:** the composite actions on real runners (Windows too), port-tests.sh there, both canary jobs
  and their lockfile step. Checked here: actionlint 1.7.12 is clean, and a shallow clone of the pin unshallows to master (27 s).
- percpu.rs (+114 -78) and kernel.rs (+134 -24) are the big reused changes waiting in the next pin bump; not looked at.

## Verify
With `CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix`, on the box:
- `cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
  `cargo xtask roadmap --check`: exit 0. `python3 -I scripts/corpus/test_corpus.py`: 16 tests pass.
- `scripts/port-tests.sh native -p bcachefs-kernel` 138 passed; `wine` 160 passed and the console test ok; `bcw` 12; `bcw-wine` 12; `rcu` 9.
- `scripts/port-tests.sh corpus --subset ...`: 447 of 447. Full: 18 images, 20658 of 20658, twice (once through port-tests.sh);
  `scorecard/corpus-results.toml` unchanged.
- `python3 -I fuzz/seed.py ORACLE DIR`: exit 0; the five fuzz targets build and replay 20 mutations each, all clean exits.
- Not run: the hostile corpus (bcw is unchanged), `scripts/verify.sh 1` as a whole, real devices.

## Commits
8223017, ccd3d84, bb38262, 75616dc, 8eaac24, e3bf87c, 3146250, 4e9b6bf, aada1eb, dec04c4, and this HANDOFF/devlog commit. No
uncommitted work. Not pushed.

## Next step
Thomas pushes; then check CI, Build and one Canary run by hand (`workflow_dispatch`). Then C3 (plan point 9: the `port-windows` job
for gnu and msvc with a corpus bundle), on top of `setup-port` and `port-tests.sh`.

# HANDOFF: a hot-pluggable NVMe test drive (2026-12-14)

## Goal
Brief `prompts/nvme-hotplug.md`: a second real test drive for speed and TRIM tests that the container does not need to start.

## Done
- **Host script, c9e1381:** `.devcontainer/host/install-nvme-testdrive.sh` (wipe, N raw partitions, udev rule, unit, helper,
  directory, the mount line; `--uninstall`). Separate from the SD card's script, which is unchanged.
- **Hot plug, c9e1381:** chosen: a bound directory plus copied device nodes. devcontainer.json binds `/var/lib/bcw-hot` to
  `/dev/bcw-hot`; udev starts `bcw-hot@sdXN.service`, bound to the device, which copies the node in and removes it on unplug.
  A listed `--device` would stop the container when the drive is out; a directory is always there. No fallback was needed
  on paper. Reasons, sources and stale-node cases: [docs/agents/nvme-testdrive.md](docs/agents/nvme-testdrive.md).
- **Whitelist, f209809:** names `nvmeN` in `realdev.sh path` and `run --on nvme1,...`; `run` alone still takes the SD card.
  `testdrive.sh path nvme` lists a node only if sysfs shows that partition name and drive model behind its number.
- **Check command, c9e1381:** `testdrive.sh nvme [--strict]`, sysfs only.
- **Docs, eaebbf9:** decision of 2026-12-14, AGENTS.md 1.1, the test-images contract, SECURITY.md, development.md, README.

## Deviations from the brief, and why
- devcontainer.json holds an **empty** marked block; the host script fills it. Podman refuses a missing bind source, so a
  committed line would stop the container on a host where the script never ran.
- Mount option `dev` only: no `rslave` (nothing is mounted later) and no `:Z` (the directory is root's).
- TRIM is set from the disk's own udev event, not `scsi_disk`'s: serial and size are known there.
- Partitions are numbered from 1 (there is no VM partition). The host script accepts only the model MZVLB256HAHQ.
- `run --on` results are not recorded: `realdev-results.toml` is the SD card's evidence.

## Proved, in the container
`realdev.sh selftest` (also with a stub that has no drive at all); `path 2 3 4` unchanged; the check command on the real
drive's sysfs (5000 Mbit/s, uas, unmap, 512/4096, "no test partitions"); `test-nvme-testdrive.sh` on made-up sysfs trees;
`systemd-analyze verify` accepts the unit, with `/bin/true` as the helper.

## Not proved (needs root on the host)
The host script as a whole, the udev rules (no `udevadm` here), copying a node, the mount with `dev`, opening a node through
it, plug and unplug, the clean-up at boot, SELinux on the host, and `realdev.sh` accepting a real `nvmeN`. shellcheck is not
installed here: only `bash -n` ran. No real device was written.

## Open risks
- SELinux: this container runs as `spc_t`, which nothing in devcontainer.json asks for. If a rebuilt container came up as
  `container_t`, both drives would need `sudo setsebool -P container_use_devices 1`.
- A reread of the partition table turns TRIM off until the next udev event; `testdrive.sh nvme --strict` catches it.
- The drive could be swapped between the check of a path and its use, as with the SD card.

## Instructions for Thomas
1. **Host, once.** Find the name: `lsblk -o NAME,SIZE,MODEL,TRAN` (the line MZVLB256HAHQ; `/dev/sdb` at this writing). It matters only
   for this command. Unmount whatever the desktop mounted from it. In the project folder:
   `sudo bash .devcontainer/host/install-nvme-testdrive.sh /dev/sdb` (four partitions of 50G, 38 GiB left free; other sizes:
   append e.g. `60G 60G 60G`). It shows the drive and asks for `YES`; then **everything on it is erased**. It installs
   `/etc/udev/rules.d/99-bcachefs-nvme.rules`, `/etc/systemd/system/bcw-hot@.service`, `/etc/tmpfiles.d/bcw-hot.conf`,
   `/usr/local/bin/bcw-hot-node` and `/var/lib/bcw-hot/`. Not touched: `/etc/fstab`, the SD card, its rules.
   Expect `nvme1`..`nvme4` listed, owned by you, and `provisioning_mode unmap`.
2. **Rebuild the container once** (as after the SD card's script; a plain restart does not add a mount). The script has
   added one line to devcontainer.json, between the nvme-hotplug marks: `"-v", "/var/lib/bcw-hot:/dev/bcw-hot:dev",`. Commit it.
3. **Verify.** Container: `ls -l /dev/bcw-hot`, `lsblk`, `.devcontainer/testdrive.sh nvme --strict` (four times "ready", exit 0),
   `.devcontainer/testdrive.sh path nvme`, `scripts/realdev.sh path nvme1 nvme2 nvme3 nvme4`, `scripts/realdev.sh selftest`. A harmless
   read that proves the node opens: `head -c 4096 /dev/bcw-hot/nvme1 | wc -c` prints 4096.
   Host: `udevadm info /dev/sdb1 | grep -E 'SYSTEMD_WANTS|UDISKS_IGNORE|PARTNAME'`, `cat /sys/block/sdb/device/scsi_disk/*/provisioning_mode`
   (unmap), `systemctl status 'bcw-hot@*'`.
4. **Unplug and replug**, with nothing using the drive. Out: `ls /dev/bcw-hot` in the container is empty,
   `testdrive.sh nvme` says "not present". In again (any USB 3 port): the four nodes are back and `--strict` exits 0, without a
   restart. Also start the container once with the drive out. If nodes are missing: `journalctl -b -u 'bcw-hot@*'` on the host.
5. **Undo:** `sudo bash .devcontainer/host/install-nvme-testdrive.sh --uninstall`, then rebuild the container (the old one would not
   start again: its mount source is gone). By hand: stop `bcw-hot@*.service`, remove the four files and the directory of step 1 and the line of
   step 2, `sudo systemctl daemon-reload`, `sudo udevadm control --reload`. The drive keeps its partitions.

## Verify
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
`cargo xtask roadmap --check`: all exit 0 (CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target). `python3 -I scripts/corpus/test_corpus.py`,
`.devcontainer/host/test-nvme-testdrive.sh`, `scripts/realdev.sh selftest`: pass.

## Commits
c9e1381 (host script, hot plug, check command), f209809 (realdev.sh), eaebbf9 (docs), and this HANDOFF/devlog commit. No
uncommitted work.

## Next step
Thomas: steps 1 to 4 above. Then session C, started separately by the manager.

# HANDOFF: make the Fuzz workflow green (2026-12-14)

## Goal
Brief 5f82832: Fuzz fails in "Seed images" on GitHub (run 49225825464): surface the oracle's error, then fix the cause.

## Done
- **Step 1, 288b272:** `fuzz/seed.py`'s `run()` exits with the command line, exit code, stdout and stderr when a tool call
  fails; `format_image` uses it. Checked with `/bin/false` and `/bin/ls` as the oracle (stderr shown, exit 1).
- **Step 2, 7c480c0, the cause (from the code, not from a runner log):** upstream's `format` calls `blkid_check`
  (`bcachefs-tools/src/wrappers/bdev.rs:116`), which `die()`s, exit 1, on libblkid older than 2.40.1 unless `--force`.
  ubuntu-24.04 has 2.39.3 (already recorded in G17: it is why `port-corpus` runs on 26.04). Fuzz now runs on
  `ubuntu-26.04`; G17 names both jobs. Not `--force`: it would hide the same refusal in any other job, and 26.04 is the
  decided workaround.
- **Locally (the box, Debian 13, libblkid 2.41):** release oracle `/var/tmp/boxci/tools/release/bcachefs`, `seed.py` wrote
  all five seeds; `cargo fuzz build --sanitizer none --features libfuzzer` built the five targets; `superblock` ran 10 s
  from its seed with no finding.

## Open
- **Not proved:** the Fuzz run on GitHub's ubuntu-26.04 runner (not pushed). If it still fails, step 1 prints the reason.
- The box cannot reproduce the 24.04 refusal (its libblkid is new enough), so the cause is shown by the code and G17's
  recorded versions, not by a runner log.

## Verify
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`,
`cargo xtask roadmap --check`: all pass (CARGO_TARGET_DIR=/var/tmp/boxci/ws).
`python3 -I fuzz/seed.py /var/tmp/boxci/tools/release/bcachefs /var/tmp/seedtest`: five seeds.

## Commits
288b272 (seed.py error output), 7c480c0 (Fuzz on ubuntu-26.04, G17), and this HANDOFF/devlog commit.

## Next step
Manager: push, run Fuzz by hand (`workflow_dispatch`). Green: done. Red: resume with the log; seed.py now prints the
oracle's stderr.

# HANDOFF: cleanup session B, "the port's roots" (2026-12-13)

## Goal
Brief `prompts/cleanup-b.md`: B1 lock-free destructors, B2 the RCU core with loom and stress, B3 os_str, B4 the
constructor, B5 patch 0001 split, B6 D10 and E7, B7 the identity table, one real-device case, the hostile rerun if possible.

## Done
- **B1, the exit path:** percpu's free slots are flags (`SLOT_FREE`, one upstream patch, +14/-12); RCU's `Local::drop` only
  sets `gone`, pruned by whoever next holds the list. `process.rs`, `TerminateProcess()` and `bcw`'s `cfg(windows)` exit are
  gone. `exit_tests.rs`, 200 child exits of 10 s each under Wine: **99 hung before, 0 after**. No other lock in a
  destructor showed up. Engine tests: 138 native, 158 under Wine. All patch headers already say Thomas Barth.
- **B2, the RCU:** the grace periods are `urcu_core.rs`, no statics; `urcu.rs` keeps liburcu's names, callbacks and the
  thread-local. `crates/rcu-model` runs it under loom: 9 models pass; no reader fence, and an updater that does
  not wait, each fail 8 of them, and 9 more mistakes at least one (table in decisions.md, 2026-12-13); one is caught by
  none, a relaxed store at a section's start. Found by loom: an orphan's read section had no fence (harmless on x86), added.
  The "not settled" store is Release. 10,000 exiting threads leave the list empty (the old destructor left 6,319).
  Stress: the slowest mutation was noticed within 7.5 s, so it runs 800 s; passed.
- **B3, os_str:** std's `OsStr` on `unix` only, the other module is `bytes`. Linux and windows-gnu `cargo check` pass; the
  kernel build was reasoned (no `std` feature), not built. Test: a name holding 0xff.
- **B4, the constructor:** one line and exit 1. With an `Err` put in by hand: 57 lines and exit 9 before, 1 line and exit 1
  after ("bcachefs: starting up failed: ENOMEM at ../os/windows_user/module.rs:19").
- **B5, the split:** 0001 is now 0001 (sys), 0002 (reserve and commit), 0004 (hooks), with B1's percpu patch as 0003. Tree
  before, after and of a fresh apply: ebe4f4a2. `cargo check --all-targets` on Linux passes after each of the four.
  All 12 headers say Thomas Barth. The contract's rule 2 and layout.md follow.
- **B6:** D10 (`mode`, `leaf`, the mask once) and E7 (a `HashMap` index, first-seen order kept). `bcw`: 12 tests, both hosts.
- **B7:** the old name, its time limit and `Commit.time` are gone from xtask.

- **Real device:** `realdev.sh selftest` ok; `run dev-encrypted` on partition 4: 119 of 119, hashes and write counters the same
  before and after (875916 sectors).
- **Hostile rerun (point 14):** the plan's command on the same `bcw.exe`, H=/var/tmp/bcw/hostile6: 18 rows, 576 variants, 576
  clean, 0 crash, 0 hang. `scorecard/hostile-results.toml`, SAFE-2, W7 and SECURITY.md updated; the floors are 576.

## Decisions
decisions.md, 2026-12-13: no destructor takes a lock (better-design exception, percpu +14/-12); the RCU's models, the Release
store and the stress time; four patches edit upstream's files; one agent identity. The contract changed in rule 2 only.
`crates/rcu-model` is outside `cargo xtask ci`, as `crates/bcw` is (it needs the clone): CI's `port-native` job and
`verify.sh 1` run it; `audit.yml` covers its lockfile.

## Open
- **Not proved:** anything on real Windows (exit path, RCU, constructor); the three workflow edits (models, audit, deny): not
  run, `actionlint` and `cargo deny` are not installed here; the kernel build of `os_str.rs`.
- No test distinguishes the Release store from a relaxed one; the mutation table says so.
- The stress test is run by hand (docs/development.md), not by CI or `verify.sh`.
- The exit test takes about 70 s under Wine in CI's `port-wine` job.

## Verify
```sh
cargo xtask ci; cargo xtask verify; cargo xtask verify --range origin/main..HEAD      # pass
cargo xtask scorecard --check; cargo xtask roadmap --check                            # current
python3 -I scripts/corpus/test_corpus.py                                              # pass
# fresh apply of patches/ (12) at the pin: tree ebe4f4a2080aca027d90a1c5a848215960233ed9, the clone's
# native engine tests: 138 passed, doc tests 28 passed, 5 ignored
# engine tests under Wine: 160 passed, 3 ignored; doc tests 28 passed, 5 ignored; console test ok
# bcw: clippy on both targets, 12 tests native and under Wine, both builds; windows-gnu check ok
(cd crates/rcu-model && cargo test --locked)                                          # 9 models
# stress, release mode under Wine: 1 passed, 800 s
# corpus.py check, the brief's command: 18 images, 20658 of 20658; bcw.exe sha256 0bf34734...
```

## Commits
- ae72a0c Port: no destructor takes a lock, so leaving the process cannot hang
- 8238283 Port: the RCU's grace periods in a file of their own, modelled with loom
- adb8543 Port: fs/util/os_str.rs selects on unix, and calls its own type bytes
- 3e246b9 Port: a failed start is one line and exit code 1
- 37646e8 bcw: name the mode and leaf helpers, index the directories of an export
- 49342eb Port: patch 0001 split into three, one subject each
- d48071e xtask: drop the agents' former name from the identity table
- 8a1539e realdev: dev-encrypted again, after the port's new exit path and RCU
- and the hostile rerun's commit, with this section. Nothing is uncommitted.

## Next step
The owner may push, then look at `port-native` (loom), `port-wine` (the exit test) and the audit workflow. Session C
(checks: D3-D6, D8, D9, D11-D13, the followed-files list, Windows CI) is started separately by the manager.

---

# HANDOFF: CI fixes (2026-12-13)

## Goal
Brief `prompts/ci-fixes.md`: cargo audit red (1), the corpus script hanging on GitHub's runner (2), the canary red (3),
the Assisted-by rule in the docs (4).

## Done
- **1, cargo audit:** serde_json 1.0.150 to 1.0.157 (the newest) in patch 0010, one lockfile entry, no new dependency
  (`cargo update -p serde_json`, then `scripts/regen-lock-patch.sh`, which keeps the bump). Upstream's CLI only: neither
  `crates/bcw` nor `fuzz` has the crate. `cargo audit` on the lockfile: 3 vulnerabilities before, 0 after; 3 allowed
  warnings stay (chrono, paste, clipboard-win). A fresh apply gives the clone's tree, 5f78ebb7. The export also changed
  the `From <hash>` line of seven other patches; left out of the commit, as their content is the same.
- **2, corpus stdin:** `corpus.run` gives an empty pipe instead of `/dev/null`, so a locked image is refused at once ("end
  of file on stdin"). It was the only place: `realdev.py` calls the same function, and `console-test.sh` uses
  `/dev/null` for `script`, not for a tool on an image. Two new unit tests (the pipe, the passphrase).
- **3, canary:** the step is `continue-on-error`; the summary's title and a warning give its outcome, and `canary.txt`
  has the first errors as `reason=` lines. Run here on upstream master ef1adad0: apply fails at patch 0001
  (`fs/mod.rs`, `percpu.rs`, `sched.rs`), exit 1, reasons written; `canary-record` still reads the file (row not
  recorded: that is for a run on GitHub).
- **4, docs:** AGENTS.md, claude-loop, layout, and a decisions entry that supersedes the one of 2026-12-05.

## Open
- **Not proved:** all three CI fixes on GitHub itself (nothing pushed; the hang was not reproduced here, and the
  workflow file was not run or linted).
- A canary that fails before its step (apt, toolchain), or runs into the 60 minutes, is still red: there is no result then.
- The old agent name stays in `hygiene.rs`'s table: dropping it also takes its time limit and a test, so it was not trivial.
- Patch headers 0001-0009 keep the old name until session B exports the series.

## Verify
```sh
cargo xtask ci                                    # pass
cargo xtask verify; cargo xtask verify --range origin/main..HEAD   # ok
cargo xtask scorecard --check; cargo xtask roadmap --check         # current
python3 -I scripts/corpus/test_corpus.py          # 11 passed
cargo audit -f bcachefs-tools/Cargo.lock          # exit 0, 3 allowed warnings
# native engine tests (the command of scripts/verify.sh 1): 138 passed, 0 failed; doc tests 28 passed, 5 ignored
# in bcachefs-tools/: cargo check --locked --bin bcachefs    # pass (the crate that uses serde_json)
# the corpus check of the brief: 18 images, 20658 of 20658
```
Not run: the engine tests under Wine, the hostile corpus (no port code changed). No device was touched.

## Commits
- 0d42278 corpus: an empty pipe on stdin, not /dev/null, without a passphrase
- d827011 Lock patch: serde_json 1.0.157 past its advisories
- a7d239d Docs: AI work is marked by two Assisted-by trailers
- bc195f6 Canary: a failed run warns instead of failing the workflow
- and the HANDOFF commit

## Next step
The owner may push, then look at the audit, corpus and canary jobs. Cleanup session B is started separately by the manager.

---

# HANDOFF: cleanup session A, "true and green" (2026-12-13)

## Goal
Brief `prompts/cleanup-a.md`: the identity gate and who pushes (A1), the flaky `unclean` row (A2), documents that say
what is true (A3). The plan is [docs/agents/cleanup-plan.md](docs/agents/cleanup-plan.md). No port code touched.

## Done
- **Step 0:** the nine decisions and the history-file rule are one entry in `docs/agents/decisions.md`.
- **A1, gate:** `xtask/src/hygiene.rs` has one table, `IDENTITIES`. The old agent name is valid only for commits up to
  c9055ca's commit time, so `git::Commit` carries the time. Tests: agent name, owner's hand-commit name, old name
  before and after its last commit, wrong names. `verify --range origin/main..HEAD` passes (failed before).
- **A1, text and D7:** AGENTS.md, README, claude-loop, glossary: the owner pushes; the manager is the owner's assistant.
  `scripts/lib.sh` (`upstream_field`, `export_identity`) serves the four scripts that repeated them. Proof: the series
  applied in a fresh directory gives the same tree, 01d80ccf.
- **A2:** an empty unclean listing fails instead of raising; a kill that lands before the first file is built again,
  up to 5 times with twice the delay, judged by the oracle alone. `scripts/corpus/test_corpus.py`: 9 tests, in CI's tooling
  job and `verify.sh`; with the old comparison they fail with the known `TypeError`. With the real oracle and a first
  kill at 0.05 s, the third build had files. D5 is left for session C.
- **A3:** README, ROADMAP, SECURITY rewritten where false; write support is "not planned" everywhere; hour estimates out
  of ROADMAP and gaps. Phase 5 and row FEAT-12 are gone (phases end at 4, `LAST_PHASE`); G14 stays, marked not planned.
  MNT-1 is `done` (decided 2026-12-07). `docs/design/write-gate.md` deleted. Names of other projects replaced.

## Open
- **Other-project names left on purpose:** `docs/agents/prior-art.md` (about 30 lines; deleted in session D);
  `prompts/cleanup-review.md:62` and `prompts/cleanup-a.md:83,86`, the briefs that ask for the search. `/workspace/bcachefs-windows`
  in old briefs, HANDOFF and layout.md is this project's own old path.
- Patch headers keep the old name until session B exports the series.
- Two commits in pushed history are by "Thomas Podman Barth", which the gate refuses; only a range that reaches back to
  them would notice.
- Not checked: CI on GitHub (nothing pushed; the new test step is untried there), shellcheck (not installed), real Windows.

## Verify
```sh
cargo xtask ci                                    # pass
cargo xtask verify --range origin/main..HEAD      # pass
cargo xtask scorecard --check; cargo xtask roadmap --check   # current
python3 -I scripts/corpus/test_corpus.py          # 9 passed
# the corpus check of the brief: 18 images, 20658 of 20658
```
Engine tests were not run: no Rust of the port changed. No device was touched.

## Commits
- 9a58946 Decisions: the cleanup plan is agreed
- de3822f xtask: accept the new commit identity, the old one only in history
- ddc31d2 scripts: one place for the pin's fields and the commit identity
- 5fbbfe4 Docs: the new commit identity; the owner pushes
- 0e51b49 corpus: an empty unclean listing is a failure, an early kill is built again
- fbba3ec Shortcut audit: D7 is fixed
- 6c727d3 README, ROADMAP, SECURITY: say what is tested and what is not
- d5edc44 Write support is not planned; hour estimates and other projects' names removed
- 9bf556c History files: neutral words for other projects' names
- and the HANDOFF commits

## Next step
The owner may push. Session B (exit path, RCU, constructor, `os_str.rs`, splitting patch 0001) is started separately by
the manager.

---

# HANDOFF: cleanup review, step 1: analysis and plan (2026-12-13)

## Goal
Brief `prompts/cleanup-review.md`: check the 14 points of the outside review against the current tree and propose
fixes. No code changed. The plan is [docs/agents/cleanup-plan.md](docs/agents/cleanup-plan.md).

## Done
- All 14 points have a verdict with evidence, a design, files, upstream-diff impact, proof, effort and order.
  11 are valid (1, 2, 6-14), 3 partly (3, 4, 5). None is stale or fixed.
- Measured with throwaway programs in `/var/tmp/cleanup` (safe to delete): a thread-local destructor that takes a lock
  hangs the exit under Wine (19 of 20), one that only sets a flag does not (0 of 120); a constructor's panic prints 56
  lines, a plain exit one; a hand-made loom model of the RCU core passes, and fails when its fence or its wait is removed;
  `compare_generator` raises on an empty listing, and kills at 0.12 s or earlier produce one.
- **`cargo xtask verify --range origin/main..HEAD` fails now:** the gate demands the old commit identity, and b1b60b2,
  ff27ef4 and this session's commit do not have it. Session A1 fixes it.
- **README.md and SECURITY.md state false things** (no code yet; no code writes to a disk). Session A3.

## Open
- Nothing implemented, no file half done. No device was touched, no patch or clone changed.
- Not checked: real Windows, CI's state on GitHub, the exit fix in the real engine, the kernel build of `os_str.rs`. Full
  list at the end of the plan.

## Decisions needed (recommendations in the plan)
1. Percpu destructor without a lock: about 12 lines in upstream's `percpu.rs`. Yes.
2. loom as a test-only dependency of a small crate of ours. Yes.
3. Split patch 0001 into three reviewable patches. Yes.
4. D2 stays as it is, watched by a list of followed upstream files. Yes.
5. The document move, deleting `prior-art.md`, editing `run-gated.sh`, hour estimates out of gaps.md too, project names out of
   the history files. Yes.
6. README, ROADMAP and SECURITY wording; "write support not planned" as a decision entry. As in the plan.
7. AI section: "reviews results and plans, not every line" (A) or "reviews every change" (B). A, unless B is true.
8. Who "the manager" is, and which identities the gate accepts. As in the plan.
9. Push before A1 (one red CI run) or after. After.

## Verify
```sh
cargo xtask verify                              # only the commit-identity check fails, see above
git --no-pager log --stat ff27ef4..HEAD           # f764b56 has the plan, HANDOFF and devlog; the next commit a link fix
```

## Next step
The owner reads the plan and answers the decisions. Then session A: the identity gate and "who pushes" (11, 13), the empty
listing (12), README and SECURITY (10, 11). The owner pushes.

NEED_MANAGER: agree the cleanup plan

---

# HANDOFF: G11, passphrase-locked filesystems unlock under Wine (2026-12-13)

## Goal
Brief of 2026-12-13 (G11): a filesystem formatted `--encrypted` with a passphrase reads byte-identical to
the manifest and to Linux through `bcw.exe`, on images and on the SD card; a wrong passphrase is refused cleanly.

## Done
1. **Set up:** oracle, writer, Wine prefix and both `bcw` rebuilt under `/var/tmp/bcw`; the unchanged `--subset`
   passed first (6 images, 347 of 347).
2. **Locked fixtures:** the oracle's `format --encrypted --no_passphrase --source`, then its `set-passphrase`
   (stdin) on the unmounted image or partition. No writer of ours.
3. **Unlock path:** new patch 0009 (`os/windows_user/{prompt,keyring,sys,mod}.rs`), one `windows-sys` feature in
   patch 0010, no upstream file touched. Echo-off console prompt, asked again when wrong; pipe or file on
   stdin, one go; NUL is nobody to ask. No keyring, by decision. `bcw --passphrase-file FILE` as upstream's
   mount. `bcw` refuses scrypt parameters beyond 1 GiB or 32 times upstream's work.
4. **Image rows:** `encrypted`, `encrypted-zstd`, `encrypted-big-dir`, refusal `scrypt-huge`. Whole differential:
   **18 images, 20658 of 20658** (was 15 and 10469); floors raised. `encrypted` is in CI's subset.
5. **Console:** every locked row types a wrong and then the right passphrase at `bcw.exe` in Wine's console on a pty:
   nothing typed is shown, both prompts appear, the listing equals Linux's. `scripts/console-test.sh` checks
   the mode bits off and restored. Wine only.
6. **SD card, partition 4:** `dev-encrypted` now holds 36 files (48 MB): **119 of 119**, format 2 s, compare 63 s.
   Unchanged: write counter 779885 before and after, sha256 of the first GiB `0ff85ef0...` and of the last
   `6f72ace4...` both times (`scorecard/realdev-results.toml`). The refusal without a passphrase is kept in it.
7. **Records:** W11 and W13 stay "no" (not real Windows), FEAT-8 stays partial, G11 rewritten.

## Decisions
Two entries of 2026-12-13 in `docs/agents/decisions.md`: unlocking asks each time and keeps nothing;
locked test filesystems are filled first, then locked.

## Open
- The prompt on a real Windows console, and the rest of G11's list.
- `derive_passphrase()` upstream aborts on an absurd scrypt N: an upstream issue candidate, not raised.
- Audit D2 grew: `read_passphrase` now follows upstream's loop too (about 25 lines). Moving the shared items
  into `fs/util/prompt.rs` is still the manager's call.
- **Hostile run not repeated.** The series changed only the prompt, but `bcw` now reads each superblock once
  more before the open, and there are three new rows (96 variants, given the passphrase). Worth one run when
  there is time; the floor stays 480.
- `cargo audit` and `cargo deny` are not installed here: CI runs them. No lockfile gained a crate or a
  version; `bcw` now names `zeroize`, which was already locked.
- Not this session's and left alone: the uncommitted `.gitignore` line `.Trash-1000/`, and `install.cmd`,
  which went to that trash folder while the session ran.

## Verify
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
scripts/console-test.sh
python3 -I scripts/corpus/corpus.py check /var/tmp/bcw/images/corpus /var/tmp/bcw/oracle-target/release/bcachefs \
  $CARGO_TARGET_DIR/debug/bcw $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe \
  scorecard/corpus-results.toml /var/tmp/bcw/writer-target/release/bcachefs   # about 20 min
scripts/realdev.sh selftest
scripts/realdev.sh run dev-encrypted                                         # ERASES partition 4
```
Ran here (dev container, Wine 10.0): engine tests native 138, Wine 157 plus the console test; bcw clippy, and its
12 tests native and Wine; `cargo xtask ci`, `verify`, `scorecard --check`, `roadmap --check`. A fresh apply of the 10
patches at the pin gives the tree tested here (`01d80ccf`) and checks for Linux and windows-gnu.

## Commits
`79c2928` series, `46c772f` bcw, `4973c11` corpus rows, `12db2f4` realdev, and the one with these records.

## Next step
The manager pushes and decides on the hostile rerun. Then raw Windows disks (G4), or the prompt on a real
Windows machine once there is one (G10).

# HANDOFF: phase 3, first real-device evidence on the SD card (2026-12-13)

## Goal
Brief: `prompts/phase3-realdev-sd.md`. The Linux oracle formats the whitelisted test partitions; `bcw.exe`
under Wine reads them directly, equal to the manifest, bcw on Linux and the oracle, without a write.

## Done
**11 cases, 1371 of 1371 checks, every partition unchanged.** Full record (hashes, write counters,
sectors read): `scorecard/realdev-results.toml`. Format takes 1-6 s each.

| Case | Partitions | Checks | Compare |
|---|---|---:|---:|
| dev-plain | 4 | 97 | 15 s |
| dev-zstd, dev-lz4 | 4 | 33 each | 28 s, 47 s |
| dev-crc32c, dev-crc64, dev-xxhash | 4 | 99 each | 15-20 s |
| dev-replicas (full size) | 2, 3 | 222 | 83 s |
| dev-replicas-small (128 MiB) | 2, 3 | 223 | 163 s |
| dev-ec (2+1 stripes) | 2, 3, 4 | 360 | 262 s |
| dev-encrypted-nopass (key in the clear) | 4 | 98 | 20 s |
| dev-encrypted (passphrase) | 4 | 8 | 7 s |

- **Failed: none. Unsupported:** unlocking with a passphrase: every command exits 4 with
  `no_encryption_key`, no panic, as on Linux (G11).
- **Unchanged:** in every case the kernel's write counter and the sha256 of the first and last GiB are the
  same before and after the readers. For dev-plain the whole 30 GB partition as well:
  `a5a85c0613a454f7f27caa4249fa69313c55cc27f12384c410b469fd9b14521f` both times, counter 683551 both times.
- **Member left out:** dev-ec reads all 36 files without any one of its three members. The replica
  cases read 13 and 16 (full size), 5 and 22 (small) of 36, the rest refused exactly as on Linux: upstream's
  `format` writes most file data once (G12).
- **Backend:** Wine gives a block device no file information, size 0 and no length ioctl, so `blkdev.rs`
  takes the size from where reads end (patch 0005 only; nothing outside `os/windows_user` changed).
- **Guard:** `scripts/realdev.sh` takes partition numbers, never paths; `selftest` shows 17 refusals.

## Decisions
Two entries of 2026-12-13 in `docs/agents/decisions.md`: a device's size is where its reads end;
`scripts/realdev.sh` hands out device paths.

## Open
- The full-size replica case checks replicated *btree nodes*; which data extents get a second copy varies
  per format, so `files_read_per_member_left_out` differs between runs. Full replication needs a writer
  that runs reconcile. The `format` behaviour is an upstream issue candidate, not raised.
- `list` stops at the first symlink target it cannot read when a member is missing (G5).
- `\\.\PhysicalDrive` stays refused and W13 stays "no": none of this is real Windows.
- The hostile run was not repeated. The engine-side change is only how a *device's* size is found; an image
  file still takes its length from its metadata, so a rerun looks unnecessary. The manager decides.

## Verify
```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
scripts/realdev.sh selftest
scripts/realdev.sh run                         # ERASES partitions 2, 3, 4; every case, about 45 min
scripts/realdev.sh run --full-hash dev-plain   # about 25 min
```
Ran here (dev container, Wine 10.0, SD card in a USB reader): engine tests native 138 and Wine 155
passed; bcw clippy and tests native and Wine; the image differential 15 images, 10469 of 10469; after it
only `corpus.py`'s `run()` changed (stdin closed), and the `--subset` rows passed again. A fresh apply of the
series at the pin gives the tree tested here (`d725b97b`). `cargo xtask ci`, `verify`, `scorecard --check`,
`roadmap --check`.

## Commits
3f3a3a7 (port), c65f138 (realdev.sh and the cases), 1238ca2 (members left out, lock), d5fcb75 (no stdin), and the commit
with this section (results and records). Nothing uncommitted. Not pushed.

## Next step
G11: a passphrase prompt in `os/windows_user/prompt.rs`, then `dev-encrypted` turns from refused to read (it
needs a writer that fills a passphrase-locked filesystem: `format` ignores `--source` there). Raw Windows
disks (PORT-3-2) wait for a Windows machine.

# HANDOFF: phase 1 dependency check (2026-12-07)

## Goal
Brief: phase 1 dependency check: are the dependencies we add ourselves up to date (our workspaces
and the Windows tables of the series' last patch, which is 0009, not 0010: the polish folded one).

## Done
- 99674b9 docs/agents/dependencies.md: every direct dependency we add (serde, toml, libfuzzer-sys;
  windows-sys, miniz_oxide, ruzstd, crossterm's windows feature) and what they pull in, with locked
  and latest version, compatibility, licence, MSRV, advisories; skipped updates; advisories.
- f8b9511: ctutils 0.4.2 -> 0.4.4 (RUSTSEC-2026-0385,
  vulnerability) and rustix 1.1.4 -> 1.1.6 (RUSTSEC-2026-0486, unsound) in the lock patch 0009,
  crates/bcw/Cargo.lock and fuzz/Cargo.lock; the audit ignores in audit.yml, crates/bcw/deny.toml
  and fuzz/deny.toml are gone; G17 rewritten. Fresh-apply tree ee7fd4e88b32e74b79e574b1de92d72638bbf0a7.

## Decisions (mine)
- All our direct dependencies are at their latest release except windows-sys (0.61.2, latest
  0.101.0): skipped, since upstream's crates lock 0.61.2 on Windows and 0.101 would add a second
  windows-sys and windows-link for no gain (reasons in dependencies.md).
- The brief allowed the advisory bumps; G17 used to say "not bumped in patches/: upstream's call".
  Reversed per the brief: two lock entries more in the series, strict audits everywhere.
- New warnings only (left, upstream's): chrono unmaintained (RUSTSEC-2026-0543), paste
  unmaintained, clipboard-win yanked.

## Open
- None new. Earlier open items still stand: D2 (prompt copies; better-design exception left
  for the manager), the remaining audit/review nits (D3-D13, W3, W5, W6, E4-E7, M5, L4, L7-L9,
  L11), and SAFE-6 (sites not listed one by one).

## After this session (manager, 2026-12-07)
- Hostile rerun on the polish `bcw.exe` (`/var/tmp/bcw/hostile5`, sha256 0e1401c2...): 15 rows,
  480 variants, 480 clean, 0 crash, 0 hang.
- CI, Build and CodeQL on `6eca8cf` were green. The first GitHub TOOL-3 run applied the series
  and listed the `os/windows_user` sites (job "Unsafe report" on
  https://github.com/windwerfer/winbcachefs/actions/runs/47771612779).
- Re-verified after the lockfile bumps: native 138, Wine 154 (+28), bcw 11 native + 11 Wine,
  corpus 15 images 10469/10469, fresh-apply tree `ee7fd4e88b32e74b79e574b1de92d72638bbf0a7`.

## Verify (this box, Wine 10)
cargo xtask ci, verify, scorecard --check, roadmap --check ok; actionlint ok; cargo deny check ok
(root, crates/bcw, fuzz); cargo audit: no vulnerabilities on all four lockfiles, no ignores
(warnings only). Engine tests native 138 + 28, Wine 154 + 28; bcw clippy native and Windows, tests
11 native + 11 Wine; fuzz superblock builds; differential 15 images, 10469/10469. Fresh apply at the
pin (cloned from the local clone, no web): tree ee7fd4e88b32e74b79e574b1de92d72638bbf0a7 = clone,
cargo check native and windows-gnu ok; regen-lock-patch.sh reproduces 0009 (Date line only).
Hostile run not rerun: only lockfile pins moved (rustix is Linux-only; ctutils is in the crypto
path, not reached by the read-only corpus). Logs: /var/tmp/bcw/depcheck/logs/.

## Next step
Manager: push; the Audit job should now pass with no ignores. Then the earlier next step below.

---

# HANDOFF: phase 1 polish: quality review and shortcut audit (2026-12-07)

## Goal
Brief: the phase 1 polish brief (quality review H1-H3, M1, M6-M8, L*; shortcut audit U1-U5, small
W/E items; D1/D2 only if clean; docs).

## Done (committed)
- 397fcb1 H1, H2, M6, M7 (part): Cargo comments move with their deps (linux-keyutils optional behind
  `std` again, as upstream); old 0003 folded into the futex patch: nine patches; messages rewrapped.
- 94d507f U1: `scripts/unsafe-report.sh` applies the series at HEAD and in a worktree at the base;
  `cargo xtask unsafe-report --base-dir DIR`; gitlink baseline removed. TOOL-3 done (local run).
- 3b13f5c U2, U3 (+ tests): unreadable range fails the commit check; base floors fail on any read
  error, skip only when absent.
- 7c3fb2a H3: lossless paths: `path_to_cstr()` = `as_encoded_bytes()` (Unix unchanged, upstream's two
  lines become one, no cfg; Windows WTF-8), `os/windows_user/path.rs` decodes WTF-8 for `read_file()`
  and blkdev open; bcw passes image paths the same way. Regression tests fail on the old code.
- 91af9f6 series step 3: D1 (+M3, M4) `os/windows_user/win32.rs` shared by futex.rs and sys.rs via
  `#[path]`, no upstream edit; M1, M8, M7 rest (libc in fs and futex), L1, L2, L3, L5, L6, L10.
- 2194308 U4, U5, E1, E2, E3, W1, W2, W4.
- Docs commit (this one): decisions.md entry 2026-12-07 (D1 taken without an upstream edit; D2 left
  open), quality-review.md status table, shortcut-audit.md fixed rows, G1 / PORT-0-3 remeasured
  (+121/-46 in 19 upstream files, 0001 alone +85/-28 in 16), SAFE-6 note.

## Decisions (mine)
- H3 lossless (WTF-8) rather than an error: it costs no wider upstream edit (it narrows fs/mod.rs).
- D1 as a shared windows_user file, not a `pub mod sys` in upstream's futex crate.
- D2 not done: ~30 upstream lines moved across two files plus kernel cfg gates; not "slightly larger".
- The unsafe report scans xtask and os/windows_user only; 0001's one moved upstream `unsafe` (percpu
  mmap into linux_user's `sys::mm`) is not scanned.

## Open
- D2 / M2 (manager: better-design exception or leave), D3-D13, W3, W5, W6, E4-E7, comment-rule
  items; M5, L4, L7-L9, L11 as judged in the review. SAFE-6: sites not listed in HANDOFF.
- TOOL-3 has not run on GitHub yet (first run after the push; it fetches upstream twice).
- The engine-side series changed (paths, blkdev read path, futex/clock helpers): the manager should
  rerun the hostile run on a fresh bcw.exe (command in the 2026-12-06 section below, with a new
  directory, e.g. /var/tmp/bcw/hostile5).

## Verify (this box, Wine 10, final state)
Fresh apply at the pin: tree 54848100340d4ead7c4dc03285623ed2a571e8d2 (= clone; 0001 alone checks
on Linux). Engine tests native 138 + 28, Wine 154 + 28 (4 new); bcw clippy native and Windows,
tests 11 native + 11 Wine; differential 15 images, 10469/10469; cargo xtask ci, verify,
scorecard --check, roadmap --check ok; actionlint ok. Logs: /var/tmp/bcw/polish/.
Clone backup of the pre-session series: branch `windows-user-pre-polish`.

## Next step
Manager: push, watch the Unsafe job's first run, rerun the hostile corpus; decide D2. Then the next
audit items (D3-D13 tooling de-duplication).

---

# HANDOFF: phase 1 slice 3b finish: shortcut audit, hostile rerun, quality review (2026-12-06)

## Goal
Brief: prompts/phase1-slice3b.md steps D and E plus the hostile rerun on the final bcw.exe (the
slice 3b finish brief). Earlier slice 3b state (C4/C5 committed as 1ace8a8, bfaaaaf; CI green on
9c54736) is in git; this section replaces the old top note.

## Done (committed)
- D, fixes (each gated; list in docs/agents/shortcut-audit.md "Fixed"):
  - cc52b09 series: prompt.rs EOF blank line, FILE_SHARE_* from windows-sys (new feature
    Win32_Storage_FileSystem in 0010), one EIO arm. Fresh apply tree f838f6f4.
  - bebb1e3 series: compress.rs copied() once instead of three copies. Fresh apply tree
    0b40ed3d612a035dfaf165a76df346e638aa1f28 (the current one).
  - ae0abea bcw: export panicked on Windows for an mtime past FILETIME's end (shown under Wine:
    "overflow when adding duration to SystemTime"); host_time() + regression test.
  - 406d435 bcw: SubvolInum::ROOT, kind() once per entry (an error was swallowed).
  - 61994af fuzz: clean exits from Class::CODES (exit 8 was reported as a crash).
  - 413e3df CI/corpus: restating and history comments gone; G17 records the runner workarounds
    (ubuntu-26.04, Wine 10 wineserver PATH, posix MinGW, crt-static).
  - df9930e docs/agents/shortcut-audit.md (open: U1-U5, D1-D13, W1-W6, E1-E7); TOOL-3 back to
    partial: CI's unsafe report never applies the series, so it scans xtask only (U1).
- E: c42d673 docs/agents/quality-review.md (verdict + H1-H3, M1-M8, L1-L11).

## Tested (this box, Wine 10)
Wine engine tests 150 passed (+28 in the second binary) after each series fix; bcw clippy ok,
tests 10 native + 10 Wine; fuzz superblock target 20 seeded mutations clean; differential on the
final bcw: 15 images, 10469/10469 (/var/tmp/bcw/logs/d-corpus.log); actionlint clean; cargo xtask ci
and verify ok. Native engine tests not rerun: no Linux-compiled file changed (series edits are in
os/windows_user and the windows target table only).

## Hostile rerun (done)
- On the final bcw.exe (/var/tmp/bcw/hostile4/bcw.exe, sha256 8c67cf61..., HEAD's crates/bcw and
  series; nothing after 406d435 changed bcw), 22:11-22:37 UTC, under Wine 10 on this box:
  15 rows, 480 variants, 480 clean, 0 crash, 0 hang (/var/tmp/bcw/hostile4.log,
  /var/tmp/bcw/hostile4/hostile-results.toml). Identical to scorecard/hostile-results.toml, so no
  scorecard change. Command: `WINEPREFIX=/var/tmp/bcw/hostile4/wineprefix WINEDEBUG=-all python3 -I
  -u scripts/corpus/corpus.py hostile /var/tmp/bcw/images/corpus-verify /var/tmp/bcw/hostile4/bcw.exe
  /var/tmp/bcw/hostile4/hostile-results.toml /var/tmp/bcw/hostile4/state.jsonl`.

## Decisions (mine)
- export: an mtime the host cannot hold is not set and is reported on stderr (was: clamp/panic).
- The series fixes went in as fixups of the patch that introduced each line (autosquash), so the
  series shape is unchanged.

## Open
- Shortcut audit, open items; U1 (unsafe report hollow) and U2/U3 (xtask gates that pass on
  error) first. D1 (futex/sys WaitOnAddress) and D2 (prompt.rs copies) need the better-design
  exception, so a decisions.md entry: manager.
- Quality review H1-H3 (series polish, about half a day), then M1, M6-M8.
- WinFsp licence online check (Thomas).

## Verify
`cargo xtask ci && cargo xtask verify`; `scripts/verify.sh 1` (full: engine native + Wine, bcw,
differential, hostile); fresh apply at the pin must give tree 0b40ed3d.

## Next step
A session on quality-review H1-H3 plus shortcut-audit
U1-U3.

---

# HANDOFF: phase 1 slice 3, stopped by the usage watchdog (2026-12-06, 20:55 +07)

## Goal
Brief: prompts/phase1-slice3.md (review findings in /var/tmp/bcw/review.json), items 1-8 in order.

## Done (committed)
- 98e0a3b item 1a: ROADMAP W7 kept out until the hostile run completes; 12646 -> 10466 (gaps G6 too).
- faaa042 item 1b: `corpus.py hostile` sharded per row (32 seeded variants, seed per row), resumable
  via a JSONL state file; a shard keyed by image and bcw.exe hashes.
- 9800c0c item 2: `cargo xtask drift` (step of `cargo xtask ci`; build.yml port-windows after apply),
  nightly `.github/workflows/canary.yml` + `scripts/canary.sh` + `cargo xtask canary-record`, rows
  TOOL-12 and CANARY-1, `APPLY_UPSTREAM_REF` in apply-patches.sh. actionlint ok. Canary tried only
  against a local copy of the pin (apply/check/drift ok), never against master or on GitHub.
- 9e9f15d item 3 (code part): series is now 0001 upstream edits only, 0002 new files only, 0003-0009
  the old 0004-0010 minus Cargo hunks, 0010 Cargo tables + Cargo.lock; `scripts/regen-lock-patch.sh`.
  Fresh apply at the pin gives tree de112194e3ed85c332b6a7581de77a656d4d8aad = old series' tree.
  The clone keeps the old branch as `windows-user-v1`.

## State
- Hostile run still going in the background (if the process survived): log /var/tmp/bcw/hostile3.log,
  state /var/tmp/bcw/hostile3/state.jsonl (4 of 15 rows done at 20:54, all clean so far).
- Uncommitted: nothing.
- Note: Windows builds of intermediate patches 0001-0009 lack the Cargo tables (all in 0010); Linux
  builds are unaffected.

## Next step
1. Hostile run: if the process is gone, resume (finished rows are skipped):
   `cd /workspace/bcachefs-windows && WINEPREFIX=/var/tmp/bcw/hostile3/wineprefix WINEDEBUG=-all
   python3 -I -u scripts/corpus/corpus.py hostile /var/tmp/bcw/images/corpus-verify
   /var/tmp/bcw/hostile3/bcw.exe /var/tmp/bcw/hostile3/hostile-results.toml /var/tmp/bcw/hostile3/state.jsonl
   >> /var/tmp/bcw/hostile3.log 2>&1`. At 480 variants, 0 crash / 0 hang: copy the results file to
   scorecard/hostile-results.toml, flip SAFE-2 and W7, raise floors hostile_variants/hostile_clean, commit.
2. Finish item 3's docs: docs/agents/layout.md and docs/development.md describe the three-kind series
   and regen-lock-patch.sh; scorecard/port.toml PORT note (still says "+11 Cargo.lock" under 0001).
3. Then items 4-8 of the brief (percpu commit charge first). The percpu change must add its allowed
   edits to the table in xtask/src/drift.rs.

---


# HANDOFF: phase 1 slice 2, stopped by the usage watchdog (2026-12-06, 13:24 UTC)

## State
- Committed this session: c9171ef, 9ef558d, 537b32f, dcbeb39, b612639, 4b5cedd, 861cbce, (handoff), 45283e2,
  3d1ea90, 93ec8e1, plus this handoff/devlog commit. Details: the section below.
- Last full `scripts/verify.sh 1` (BCW_CORPUS=/var/tmp/bcw/images/corpus-verify): xtask gates ok, native
  engine tests 138 passed, Wine engine tests 150 passed, bcw tests 8 native + 8 Wine, differential
  **15 images, 10466/10466 checks** (deterministic count; the earlier 12646 counted the unclean row per
  path), refusal rows 6/6. Its hostile stage was **cut off** by the stop.
- Hostile rerun (step 4) was cut off too: **190 of 480 variants run, 190 clean, 0 crash, 0 hang**
  (rows v1.40-plain through v1.0-empty, /var/tmp/bcw/hostile2.log). `scorecard/hostile-results.toml`
  still holds slice 1's 96/96. SAFE-2 and W7 not flipped.
- Floors raised (93ec8e1) to the 10466 run.

## Uncommitted (half-done, not stashed)
- `ROADMAP.md`: W1-W5, W8 set to "yes (Wine)", W6 blocked, W12 Wine note, status line, phase row, current
  focus, progress-log and revision rows. Still to do: W7 (after the hostile run), and change "12646
  checks" to "10466" in the progress-log row.

## Next step
1. Run `python3 -I -u scripts/corpus/corpus.py hostile /var/tmp/bcw/images/corpus
   /var/tmp/bcachefs-windows-target/x86_64-pc-windows-gnu/release/bcw.exe scorecard/hostile-results.toml`
   (about 50 min under Wine); if 0 crash / 0 hang: flip SAFE-2 done, W7 yes, raise the hostile floors
   (`hostile_variants`, `hostile_clean`) and commit.
2. Finish ROADMAP.md (above), replace "12646" with "10466" in docs/gaps.md G6 and in the section below,
   `cargo xtask verify && cargo xtask scorecard --check`, commit.
3. Then the open items below (snapshots W6 first).

---

# HANDOFF: phase 1, second slice: corpus rows, safety items, floors (2026-12-06)

## Goal
Brief: the phase 1 slice 2 prompt (commit 67efcdc): lz4/gzip rows, the missing corpus rows, SAFE-3/4/5/7,
a hostile rerun over every row, floors and the W1-W8 rows.

## Done
- **lz4 and gzip** (c9171ef, W5): the oracle's panic is upstream's: in userspace lz4 and deflate need no
  workspace, `Mempool::with_size(1, 0)` never counts as made (`is_made()` is `size != 0`), the first
  compressed write derefs it. `scripts/corpus/build-writer.sh` builds the pin plus
  `scripts/corpus/writer-fix.patch` (`size.max(1)`) to /var/tmp/bcw/writer-target and writes only those
  rows; the pure oracle reads them (19 lz4, 16 gzip extents plus incompressible ones).
- **bcw** (537b32f): opens with `norecovery` as upstream's `list`/`dump` (an unclean open whose journal is
  empty hung for ever in the allocator; journal keys are still overlaid); several member files as one
  PATH-style argument (`a.img;b.img` on Windows); symlinks over 4096 bytes refused. 4 new unit tests.
- **Corpus rows** (dcbeb39): six old milestones (empty: upstream refuses `--version` with `--source`),
  `unclean` (oracle SIGKILLed 0.4 s into format), `casefold`, `big-dir` (5000 entries, 10 dirent nodes),
  `multi-2dev`; refusal rows (SAFE-5). Manifests committed (big ones as sha256). Every image hashed before
  and after the reads. Corpus modules split: `trees.py`, `superblock.py` (crc32c, patching), `corpus.py`.
- **Fuzz** (4b5cedd, SAFE-4/7): `fuzz/` crate, five targets, `fuzz/seed.py`, `.github/workflows/fuzz.yml`.
- **Docs** (861cbce): test-images rows, G6/G7, hardening review (SAFE-3).
- Differential (bcw.exe under Wine 10 against bcw on Linux, the pure oracle 1.39.7 and the generator, this
  box): **15 images, 12646/12646 checks**; refusal rows 6/6 as expected.

## Decisions (mine)
- lz4/gzip images come from a second build (pin + 2-line patch) used only as a *writer*; the pure oracle
  stays the reference reader. Not an upstream edit: the patch never enters `patches/`.
- `future-minor-ok`: a newer minor version (1.99) is *read*, as upstream allows (minor versions are
  compatible unless version_incompat is newer); the refused rows are version_incompat 1.99, major 2.0 and
  unknown feature bits 62 and 64.
- Fuzz on stable with `--sanitizer none` (cargo-fuzz 0.13.2 builds that way; no nightly here or in CI).
  `libfuzzer-sys` 0.4.13 ((MIT OR Apache-2.0) AND NCSA, NCSA being libFuzzer's BSD-style licence) is a
  fuzz-only dependency, never linked into bcw; `fuzz/deny.toml` allows NCSA. Its release date could not be
  checked offline: the manager may want to add it to the crate table in decisions.md.
- The unclean row is judged against bcw on Linux, not the generator (what was written varies with the
  kill); its per-path checks count as one so totals stay deterministic.

## Open
- **Snapshots (W6) blocked**: subvolumes need a mounted bcachefs (`subvolume create`: "error reading
  superblock: EINVAL at sb/io.rs:1445"); bcw does not follow `DT_SUBVOL` yet. Plan in G6 (6-15 h).
- Sparse-file bomb (G7): `cat`/`export` stream holes as zeroes, so a file claiming exabytes fills the disk.
- Fuzz targets for btree nodes and the journal do not remake checksums; no ASan run.
- Old-version rows are empty images only.
- Not run here: anything on GitHub runners (the fuzz workflow has never run there) or real Windows.

## Verify
`cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 1`;
`actionlint`; fuzz: `python3 -I fuzz/seed.py /var/tmp/bcw/oracle-target/release/bcachefs`, then
`cd fuzz && cargo fuzz run --sanitizer none --features libfuzzer <target> -- -max_total_time=60`.

## Commits
c9171ef, 9ef558d, 537b32f, dcbeb39, b612639, 4b5cedd, 861cbce, and the scorecard/floors/handoff commits after.

## Next step
Hostile rerun and floors (in progress at the time of writing).

---

# HANDOFF: phase 1, first slice: the image reader under Wine (2026-12-06)

## Goal
Brief: prompts/phase1.md (commit b8ff7af). RCU, Win32 layer, read-only backend, codecs, the `bcw` front
end, a corpus generator with a differential test, floors, a hostile minimum.

## Done
- Commits fc5475e..82b5484 (see Commits): Rust RCU (`urcu.rs`); futex, clocks, sysinfo, mmap, gettid over
  `windows-sys`; module constructor from `.CRT$XCU`; read-only image backend; lz4 (own decoder), zlib
  (`miniz_oxide`), zstd (`ruzstd`) decompression; a Windows-safe exit; `crates/bcw` (+ `crates/bcw-core`):
  `show-super`, `list`, `cat`, `export`; `scripts/corpus/corpus.py` (generate, check, hostile);
  `scorecard/floors.toml` and a floors gate in `cargo xtask verify`.
- Decisions of 2026-12-06 recorded in docs/agents/decisions.md with the crate table (licences:
  windows-sys MIT/Apache-2.0, miniz_oxide MIT/Zlib/Apache-2.0, ruzstd MIT; releases 2026-03 and 2026-10
  checked by the manager on crates.io).
- Result (`scripts/verify.sh 1`, manager rerun after the session): engine tests natively 138 passed and
  under Wine 150 passed (the two `call_rcu` tests no longer skipped); `bcw.exe` under Wine versus the
  oracle (1.39.7) and the generator: 3 images, 195 of 195 checks; hostile: 96 truncated and bit-flipped
  variants, 0 crash, 0 hang.
- Upstream diff outside `os/windows_user`: still the 13 files of the accepted list; this session only
  added three Cargo tables (`fs/Cargo.toml`, `futex/Cargo.toml`, `Cargo.lock`), cfg(windows) only.

## Session note (manager)
The Claude session hit the 5-hour usage limit at about 09:36 UTC (48 minutes, USD 16.39) before it wrote
HANDOFF, devlog, ROADMAP and the scorecard. The manager wrote this section, the devlog entry, the
ROADMAP progress row and the scorecard flips from the verified results; the scorecard notes say what
each row covers.

## Open
- Corpus rows missing: `compress-lz4` and `compress-gzip` (the oracle itself panics when formatting with
  lz4 or gzip at 11c35f7, `fs/data/compress.rs:506`; see G6), `snapshots`, an old format version,
  `unclean`, `multi-*`, `casefold`, `big-dir`. So W5 (lz4, gzip), W6, W8 are not shown yet.
- Hostile: truncation and bit flips only; no future-version or unknown-feature images (SAFE-5), no
  allocation caps review (SAFE-3), no fuzz targets (SAFE-4/7).
- Release dates of the new crates were checked by the manager; the lz4 decoder is our own (40 lines) and
  has tests but no lz4-compressed image behind it yet.
- Percpu chunks are committed in full on Windows (no overcommit): measure in phase 2.
- Not run here: anything on a GitHub runner or real Windows.

## Verify
`cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 1`; `actionlint`.

## Commits
7fb3ba3..82b5484 (Claude), plus the manager's fix-up commit that follows.

## Next step
Phase 1 slice 2: find a way to get lz4 and gzip images (format with the oracle's `--compression` per file
via `bcachefs set-file-option`, or `image create`, or hand-written extents; the plain `format
--compression=lz4` panics), snapshots and an old `--version` row, a future-version row and SAFE-3/5,
`unclean`; then raise the floors and flip W1-W8 in ROADMAP.

---

# HANDOFF: CI green after the phase 0 push (2026-12-06)

## Goal
Brief: prompts/ci-green (commit f5801cf). Fix the four CI failures on 67a23db (cargo audit, native
port tests, Wine tests, windows-latest MSVC) without hiding unknown failures; small wording cleanup.

## Done
- **cargo audit** (`.github/workflows/audit.yml`): our workspace lockfile is still audited with no
  ignores. The upstream lockfile step passes `--ignore RUSTSEC-2026-0385` (ctutils) and
  `--ignore RUSTSEC-2026-0486` (rustix), each with a link in the workflow comment, a `::warning`
  and a job-summary line per ignore, and docs/gaps.md G17. chrono/paste/clipboard-win stay warnings.
  Locally (cargo-audit 0.22.2): upstream lockfile exits 0 with the two ignores, 1 without; ours 0.
  Note: locally rustix shows as "unsound" (warning), ctutils as the one vulnerability.
- **port-native** (`ci.yml`): `cargo test --locked -- --exact --skip backtrace_test::backtrace_current
  --skip backtrace_test::backtrace_other_thread`. Both panic "attempt to subtract with overflow" at
  `os/linux_user/stacktrace.rs:182:43` on a pure 11c35f7 checkout too (throwaway clone in
  /var/tmp/bcw/pure-11c35f7, `cargo +1.100.0 test --locked --bin bcachefs backtrace_test`: 2 failed).
  Upstream-issue candidate (G17); upstream code untouched.
- **port-wine** (`ci.yml`) and the Build Wine smoke: runner `wine` (Debian/Ubuntu ship no
  `/usr/bin/wine64`; the `wine` wrapper picks `/usr/lib/wine/wine64`), packages `wine wine64`, a
  fresh `WINEPREFIX=$RUNNER_TEMP/wineprefix` from `wine wineboot --init` (tried headless on this box
  with a temp prefix: works, one harmless syswow64 message). Exact skip list: `no_torn_reads`, the two
  `os::bio::iter` call_rcu stub tests (G3, G17); any other failure fails the job.
- **port-windows-msvc** (`ci.yml`): apply step now `shell: bash` (pwsh did not run the script), and
  `git config --global core.autocrlf false` before checkout so `UPSTREAM`, the scripts, patches and
  the upstream clone keep LF. Kept strict: a local `cargo check --target x86_64-pc-windows-msvc -p
  bcachefs-kernel` from Linux passes; the Windows runner itself was not available to me.
- **Build `port-windows`** (would turn red once audit passes, so in scope): the engine release cross
  build must pass; the `bcachefs.exe` build is `continue-on-error` (known 286 errors, G1/G5) and the
  Wine smoke and artifact run only when it builds; a warning says why otherwise (G17).
- Cleanup: fork/submodule wording in `Cargo.toml`, `deny.toml`, glossary "Port branch"; TOOL-11 done
  (first gated session ran, ~20 min); spike devlog and G1 actual corrected to ~20 min (06:25-06:45
  UTC; the box clock was Europe/Berlin). `docs/development.md` points at G17.

## Decisions (mine)
- Upstream ignores live as `--ignore` flags in the workflow, not in `deny.toml` (that is our workspace
  only) nor `.cargo/audit.toml` (would also apply to our own lockfile).
- Build's bcachefs.exe step is attempted and allowed to fail rather than removed, so it comes back
  by itself with G5.

## Open
- The previous section's owner questions (upstream diff width, compression/RCU dependencies,
  CLI shape) were answered by the owner on 2026-12-06 (docs/agents/decisions.md).
- If `port-windows-msvc` fails on the runner on real code, mark it `continue-on-error` and add it to
  G17 (not observed; no Windows here).
- Untested here: anything on GitHub runners. Only actionlint 1.7.12 and the local commands below ran.

## Verify
`actionlint`; `cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 0`.
Ran locally, in `bcachefs-tools/` with `CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target`: the CI
native command (`cargo build --locked`, then the test with the two skips): exit 0, bin tests 56
passed / 1 ignored / 2 filtered out, lib 138 passed. The CI Wine command (box prefix
/var/tmp/bcw/wineprefix, runner `wine`): exit 0, 131 passed / 3 filtered out, doctests 28 passed.

## Commits
946dbe1 (workflows), 3b624aa (G17), b756b5c (wording, TOOL-11), 46e4dbb (handoff, devlog), plus this SHA list.

## Next step
Push (manager), watch CI and Build on the new head; then phase 1 (the owner's answers are in the next section).

---

# HANDOFF: phase 0 cross-compile spike (2026-12-06)

## Questions (answered by the owner 2026-12-06; see docs/agents/decisions.md)
1. **Widening the upstream diff (AGENTS.md section 5).** The brief allowed "tiny" edits outside
   `os/windows_user`; the engine needed 12 upstream files, +57/-20 lines (+11 `Cargo.lock`): the
   two-line hook, Cargo tables, a `#[path]` in `futex/lib.rs`, a branch in the shim `build.rs`, and
   one- to ten-line `cfg(windows)` fixes in `fs/{mod,errcode}.rs`, `fs/util/{os_str,mod,prompt}.rs`,
   `fs/posix/dev.rs` (test only) and `os/linux_kernel/file.rs`. Listed in docs/gaps.md G1.
   Options: (a) accept as is, the series is local and reversible (**recommended**: none of it
   touches logic, every spot is a cfg); (b) have me shrink it, e.g. drop the `fs/util/prompt` and
   `plymouth` edits by moving them into a `cfg` in `os/` (not possible without editing `fs/`);
   (c) hold until Kent is asked what he accepts (phase 4, owner-led).
2. **Compression and RCU route (new dependencies, licence check).** Recommendation in
   docs/architecture.md open decisions 2 and 3: pure-Rust *decompressors* for lz4, zlib and zstd
   (read-only needs no compression) and a small Rust RCU. No dependency was added this session.
   Options: Rust crates (needs your licence/dependency OK per crate), MinGW-built C libraries (not on
   the box; liburcu has no Windows port), or stay stubbed.
3. **CLI shape** (architecture open decision 1): the `bcachefs` binary has 286 errors in `src/`, all
   fds/ioctls/FUSE. Carve a subset of upstream `src/`, or write a small front end over `fs/`.
   Recommendation: a small front end of our own (show-super, list, cat, export) in this repository,
   leaving `src/` untouched.

## Goal
Phase 0 spike (brief: prompts/phase0-spike.md): layout follow-through, then get bcachefs-tools
building for `x86_64-pc-windows-gnu` as far as reasonable and record what stops it.

## Done
- **Layout (commit 4309a10).** `UPSTREAM` (sha 11c35f7035c6becab6132aaeb0d829ade1ce0101, url),
  `patches/`, `scripts/apply-patches.sh` (shallow clone of the pin if `bcachefs-tools/` is missing,
  `git am` onto branch `windows-user`, refuses a dirty clone, idempotent) and
  `scripts/export-patches.sh`. `cargo xtask port-status` is true only with a valid `UPSTREAM` and at
  least one `patches/*.patch`; CI port jobs, CodeQL and audit run `scripts/apply-patches.sh` instead
  of `submodules: recursive`. Fork and submodule wording removed from layout, README, ROADMAP,
  architecture, development, gaps, AGENTS.md section 3 and the scorecard rows. decisions.md untouched.
  Tested: a fresh shallow clone at the pin plus the patches gave a tree identical to the working
  clone; a dirty clone is refused; a second run is a no-op. xtask tests added for the pin parser,
  patch counting and the status gate (all pass).
- **Port series** (in `bcachefs-tools/` on `windows-user`, exported to `patches/`): hook, `os/windows_user`
  skeleton (31 modules reused by path, 6 import-only copies, 4 stubs, plus `sys.rs`, `futex.rs`,
  `prompt.rs`, `shim_bindings.rs`), Cargo gating of Linux-only crates, a test gated off for Windows,
  a `gettid` counter.
- **Result.** `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel` passes; native Linux
  check still passes; the `bcachefs` binary does not build (286 errors in `src/`).
- **Under Wine** (engine test exe, `--skip no_torn_reads`): 131 passed, 2 failed (RCU stub), 134 listed.
  Linux oracle built from pure 11c35f7: `/var/tmp/bcw/oracle-target/release/bcachefs`, version 1.39.7.
- Scorecard PORT-0-1..0-4 done with evidence; ROADMAP phase 0 done; gaps G1-G4 updated; architecture
  open decisions 2 and 3 informed; spike report and session data in `log/devlog.md`.

## Decisions (mine, recorded)
- `port-status` gates on `UPSTREAM` + a patch, not on `bcachefs-tools/` existing.
- The Wine CI job skips `no_torn_reads` (stress test, minutes under Wine); the 2 RCU-stub failures
  stay red on purpose. The windows-msvc job was not run (no MSVC here) and may be red for other reasons.
- Six `linux_user` files are copied into `windows_user` (imports only) because `#[path]` files cannot
  be edited and rustix is Unix-only; asking upstream to route those calls through one module would
  remove the copies (phase 4).
- Not done: TOOL-10 (upstream-diff gate) stays missing; a gate that reads the diff against `UPSTREAM`
  should treat the 12 files above as the allowed list until the owner answers question 1.

## Verify
`cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 0`
(`scripts/verify.sh 0` runs the windows-gnu check of `bcachefs-kernel`: it passes). Rebuild the
clone: `scripts/apply-patches.sh`. Wine run: docs/development.md "The patch series and the Windows build".

## Next step
Answer the three questions above, then: Rust RCU and decompressors (G3), the read-only image backend
(G4), a small front end (G5), and the corpus and differential test against the oracle (G6).

---

# HANDOFF: progress documents adopted from another project (2026-12-05)

## Goal
Deep study of another project as the model for a large multi-week AI project; fold the parts
that fit into winbcachefs's rules and docs.

## Done
- Study notes and a took / where-it-lives table: `docs/agents/prior-art.md` (new last section).
- New: `ROADMAP.md` (phases 0-5, stage gates W1-W13, current focus), `docs/gaps.md` (G1-G16),
  `docs/parity.md`, `docs/architecture.md`, `docs/performance.md`, `docs/hardening.md`,
  `docs/development.md`, `docs/contracts/{README,os-backend,on-disk-format,test-images,windows-semantics}.md`,
  `scorecard/*.toml` (69 rows, 8 areas) and the generated `docs/scorecard.md`.
- `xtask`: `cargo xtask scorecard [--check]`, and `verify` now checks the status line and revision
  history of every progress doc, gap-list consistency, scorecard validity and that rows name real gaps.
  New dependencies: `toml`, `serde` (xtask only).
- `AGENTS.md` gained the orientation table, section 8 Picking work, 9 Code style, 10 Progress
  documents; six dated entries in `docs/agents/decisions.md`; glossary terms.

## Facts read from upstream at 11c35f7 (2026-12-04), now in the docs
- OS-port hook: `fs/mod.rs:222-224`; 41 modules in `os/linux_user/mod.rs`.
- `MetadataVersion::MIN` = 0.14, `CURRENT` = 1.40; `sb_compatible` in `fs/sb/io.rs` already refuses
  versions outside the range. `bcachefs format --version` and `--source` exist (corpus recipe).
- Linux-only dependencies: liburcu, lz4/zlib/zstd C libs through bindgen, io_uring, linux-keyutils,
  fuser, rsblkid. `crypto` is pure RustCrypto.

## Decisions
- Statuses live only in the scorecard; hand-written docs link row ids.
- Hours are uncalibrated estimates (summed in ROADMAP: alpha 150-415 h, read-only beta 320-855 h).

## Open questions (owner)
- WinFsp licence call, Windows machine, corpus repository name, any real-device test.
- Dependency review needs the repository's dependency graph enabled (it returned 403 on a
  Dependabot PR).
- The first Dependabot PR failed the commit-identity gate on its stale merge ref; it passes after a
  rebase onto current `main` (`@dependabot rebase`).
- The box still lacks the windows-gnu target, MinGW and Wine (phase 0 prerequisite).

## Verify
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`.

---

# HANDOFF: CI and tooling setup (2026-12-05)

Newest section on top; older sections stay below.

## Goal
Adopt the proposed rules into the repo and add all of another project's CI, adapted:
tooling crate, workflows, SonarCloud, badges, SECURITY.md.

## Done
- Rules adopted: `AGENTS.md`, `CLAUDE.md` (-> `@AGENTS.md`), `.claude/settings.json`
  (`includeCoAuthoredBy: false`), `docs/agents/{decisions,glossary,layout,claude-loop,prior-art}.md`,
  `scripts/{run-gated,verify}.sh`, `LICENSE` (GPL-2.0), `README.md`, `SECURITY.md`.
- `xtask` crate (std only, `unsafe`-free): `ci`, `verify`, `unsafe-report`, `port-status`,
  with 40 tests, ~96% line coverage.
- Workflows: `ci.yml`, `build.yml`, `audit.yml` (cargo audit + deny), `codeql.yml`
  (Rust + Actions, build-mode none), `dependency-review.yml`, `sonarcloud.yml`;
  `.github/dependabot.yml`; `sonar-project.properties`; `deny.toml`.
- The Claude session for this work was blocked by the usage gate (weekly 0.85 >= cap
  0.80), so the manager wrote it directly.

## Decisions
- Port jobs (native, windows-gnu, Wine, MSVC) are gated on `cargo xtask port-status`
  and say why they are skipped; no fake green.
- `cargo deny` checks only our workspace; the port lockfile gets `cargo audit` only.
- Dependency review runs on pull requests only (we push straight to main).

## Open questions
- SonarCloud scope when the submodule is added (`cargo xtask verify` fails until
  `sonar-project.properties` mentions `bcachefs-tools`).
- CodeQL checks out submodules recursively: it will also report on upstream code.
- Once the submodule exists the windows-gnu/Wine/MSVC jobs are expected red until the
  phase 0 spike lands. The port jobs were written from upstream's INSTALL.md but never
  run (no port tree yet): expect fixes (Wine binary name, apt packages).
- Dependabot cannot update the submodule; upstream rebases are manual sessions.

## Verify
`scripts/verify.sh 0`, `cargo xtask ci`, `cargo xtask verify`, `actionlint`,
`cargo deny check`, `cargo audit`, `cargo llvm-cov --summary-only`.

## Manual settings Thomas must make
SonarCloud: Automatic Analysis off; secret `SONAR_TOKEN`; repo variable
`SONAR_CI_ANALYSIS=true`. GitHub: CodeQL default setup off; private vulnerability
reporting on.

## Next step
Phase 0: create the bcachefs-tools fork and `windows-user` branch, add the submodule
(docs/agents/layout.md checklist), install mingw + the windows-gnu target, run the
spike and list what breaks.
