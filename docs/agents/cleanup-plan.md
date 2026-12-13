# Cleanup plan (proposal, 2026-12-13)

Step 1 of the cleanup: the 14 points of the outside review (made on 39194a3, 2026-12-07) checked against
the tree at b1e2b44, with a proposed fix for each. **Nothing here is implemented or decided.** Effort is
agent session size: S under 30 min, M one session, L several. "Upstream diff" means lines outside
`os/windows_user`, against the pin 11c35f7.

## Summary

| # | Verdict | Fix in one line | Effort | Upstream diff | Order |
|---|---|---|---|---|---|
| 1 | valid | No destructor takes a lock: percpu's and RCU's only set an atomic flag; then drop `process.rs` | M | about 12 lines in `percpu.rs`, a file already edited | B1 |
| 2 | valid | Grace-period core in its own file, a loom model of it, a stress test calibrated by mutations, `try_lock` gone | M | none | B2 |
| 3 | partly | The type is right, the gate and the name are wrong: select on `unix`, name the module for what it is | S | same 3 gate lines, plus about 3 | B4 |
| 4 | partly | A message is printed, then buried in a second panic and a backtrace: print one line, exit 1 | S | none | B3 |
| 5 | partly | 19 files, +121/-46 (without `Cargo.lock`); no clean way to shrink it: split 0001 into three reviewable patches | S | none | B5 |
| 6 | valid | `cargo xtask reused OLD NEW`: the reused and followed files that changed; run by the canary and on a pin bump | M | none | C2 |
| 7 | valid | D3-D13 all open, all ours; D2 stays, watched by point 6 | M (all) | none | B6, C1 |
| 8 | valid | CONTRIBUTING.md; process files under `docs/agents`; references and hour estimates out | M | none | D |
| 9 | valid | `windows-latest`: engine and `bcw` tests, and a corpus run from a Linux-made bundle | M-L | none | C3 |
| 10 | valid | README, SECURITY and parity are badly out of date in both directions; write support out | S-M | none | A3 |
| 11 | valid | AI section; identity in 11 files plus 10 patch headers. **`xtask verify` fails today** | S | none | A1 |
| 12 | valid | `bool(got) and ...`; an empty listing fails; `build` retries until the oracle sees files | S | none | A2 |
| 13 | valid | "The owner pushes", in the live documents | S | none | A1 |
| 14 | valid | One run after session B, 18 rows, 576 variants, all clean | S of work, 31 min or more of machine | none | end of B |

**Urgent, found on the way:** `cargo xtask verify --range origin/main..HEAD` fails now, because the gate still
demands the old identity (point 11). A push that starts the CI workflow will go red until A1 lands.

## 1. The exit path

**Verdict: valid.** What the code does:

- `bcw` (`crates/bcw/src/main.rs:10`) leaves by `os::process::exit()`, which flushes and calls `TerminateProcess()`
  (`os/windows_user/process.rs`). That protects `bcw` only. A program that returns from `main` (every test
  harness) or calls `std::process::exit` (`fuzz_targets/common.rs:40,172`) still goes through `ExitProcess()`.
- `ExitProcess()` kills the other threads, then runs this thread's thread-local destructors. Two take a lock:
  `Slot::drop` (`os/linux_user/percpu.rs`, `lock().free_slots.push(id)`) and, until patch 0008 made it a `try_lock`,
  `Local::drop` in `urcu.rs`. So the percpu half of the cause is untouched.
- 0008's message records a hang in about one exit of 25 under Wine.

Measured today with two small programs outside the repository (Wine 10, windows-gnu; four threads working under
a `Mutex`, `main` leaving):

| Destructor of the main thread | `process::exit` | return from `main` |
|---|---|---|
| takes the `Mutex` | 9 of 10 hang | 10 of 10 hang |
| stores a flag and frees memory, while the threads lock and allocate | 0 of 60 hang | 0 of 60 hang |

The first program on Linux: 0 of 10 both ways. Real Windows: not checked.

**Design.** A destructor never waits and never needs another thread's state.

- `percpu.rs`: `free_slots: Vec<usize>` becomes `static SLOT_FREE: [AtomicBool; MAX_CPUS]`. `Slot::drop` clears
  `MY_CHUNK`, then stores `true` (Release). `thread_init()`, already under the lock, takes the first slot whose
  `swap(false, Acquire)` gives `true`. At most 256 loads per new thread.
- `urcu.rs`: see point 2 (a `gone` flag, pruned by the grace period).
- Then `process.rs` and the `cfg(windows)` in `bcw`'s `main.rs` are deleted, if the test below agrees.

Rejected: keeping `TerminateProcess()` (every new program must remember it); joining all threads before exit (the
workqueue and RCU threads live as long as the process, by upstream's design); `try_lock` in `Slot::drop` (leaks
one of 256 slots); a Windows copy of `percpu.rs` (a fork).

- **Files:** `os/linux_user/percpu.rs`, `os/windows_user/{urcu,process,mod}.rs`, `crates/bcw/src/main.rs`.
- **Upstream diff:** about +8/-4 in one file the series already edits. Linux behaviour is the same. It needs a dated
  better-design entry (decision 1).
- **Proof:** a test that starts itself as a child: threads that come and go, allocate percpu memory and enter read
  sections while `main` returns. 200 exits, 10 s limit each. It must hang on today's tree with `main` returning,
  and pass after. Run under Wine and, after point 9, on Windows.
- **Effort M, risk medium:** percpu is under everything, so the full engine tests on Linux and Wine are the gate.
  Another lock in some dependency's destructor would show up in the test; then `process.rs` stays.
- **Depends on:** point 2 shares the RCU half. Do it first.

## 2. The RCU

**Verdict: valid.** Six tests (`rcu_tests.rs`) cover behaviour, none covers interleavings. `Local::drop`'s `try_lock`
leaves a dead `Reader` in `READERS` for good when the lock is busy. It is harmless to correctness (its `snap` is 0)
but the list grows, and every grace period copies and walks it (quality review L8).

**Is loom usable on the code as it is? No.** `urcu.rs` uses `static` std mutexes (loom's are not `const`),
`std::thread_local!`, `OnceLock` and `thread::sleep`, and it is `include!`d into upstream's shim crate. Loom can model
the algorithm, though. I wrote the grace-period core over loom's types by hand, outside the repository
(loom 0.7.3, at most 3 preemptions, one reader and one updater):

| Model | One section | Two sections | Reader registers late |
|---|---|---|---|
| as written | passes | passes | passes |
| the reader's `SeqCst` fence removed | fails | fails | fails |
| the updater does not wait | fails | fails | fails |

Each run took under 2 s. This says the idea holds and that loom catches its two likeliest mistakes. It is a
hand copy: it does not cover nesting, `ORPHANS`, the callback thread, polling or thread exit.

**Design.**

1. `Reader` gets `gone: AtomicBool`. `Local::drop` stores `snap = 0` and `gone = true`. `Local::new` and
   `synchronize_rcu()`, which hold `READERS` anyway, drop the `gone` ones. No `try_lock`, no leak.
2. Move the core (reader, `GP`, `READERS`, `ORPHANS`, lock, unlock, synchronize) into
   `os/windows_user/urcu_core.rs` as a struct with no statics, its sync types imported by the including file.
   `urcu.rs` keeps the statics, the thread-local, the callbacks and liburcu's names.
3. A small crate of ours, outside upstream's workspace (so no line in upstream's `Cargo.lock`), includes
   `urcu_core.rs` by `#[path]` over loom's types. Models: the three above, two readers, a reader that exits
   during a grace period, an orphan, two updaters.
4. A stress test in `rcu_tests.rs`, `#[ignore]`d, run in release mode: readers follow a shared pointer and check a
   canary; writers swap it and poison the old object by `call_rcu()` and after `synchronize()`; threads are
   created and end all the time; the reader list must stay bounded.

**How long must stress run to mean something?** A fixed time means nothing by itself. Calibrate: break the code
(no reader fence; `synchronize` returns at once; callbacks run early), measure the time until the test notices,
and run at least 100 times the slowest of those. If a mutation is never noticed, the test does not cover it, and
the record must say so. On x86 only store-load reordering can show, so stress cannot replace loom for the rest.

Rejected: a crates.io epoch library (not liburcu's interface, a new dependency in `fs/`); Miri (needs nightly,
not installed here).

- **Files:** `os/windows_user/{urcu,urcu_core,rcu_tests,shim_bindings}.rs`, `os/linux_user/shim/build.rs` only if the
  `include!` path needs it, a new `crates/rcu-model/`, `ci.yml`. **Upstream diff:** none intended.
- **Proof:** the models pass, and each listed mutation fails at least one of them; a test that starts and ends 10,000
  threads beside a busy `READERS` leaves the list empty after a grace period (today's `try_lock` should not).
- **Effort M, risk low to medium.** loom is MIT and a test-only dependency of our own crate (decision 2).
- **Not settled:** a reader's plain store of a new `snap` can hide its earlier Release of 0 from the updater under a
  strict reading of the C++20 rules. Loom accepts it. Making that store Release costs nothing on x86; decide it
  when the core is moved.

## 3. `fs/util/os_str.rs`

**Verdict: partly.** The type is not wrong. The file's header says names are "bytes, not UTF-8". On Windows std's
`OsStr` is WTF-8, and building one from arbitrary disk bytes is undefined behaviour, so a byte type of its own is
the correct choice there. What misleads is the form: `any(not(feature = "std"), windows)` selecting a module called
`no_std` reads as a stand-in.

**Design.** Say what is true: std's `OsStr` is bytes on unix only.

- gates become `all(feature = "std", unix)` and `not(all(feature = "std", unix))`;
- the module is called `bytes`;
- the header says "std's OsStr on unix; elsewhere, the kernel build and Windows, a copy of the part we use".

Rejected: std's `OsStr` on Windows with a trait of ours (unsound for names that are not WTF-8); a byte type for every
build (cleanest in the end, but it changes Linux and many callers, so it is not ours to start).

- **Files:** `fs/util/os_str.rs` in patch 0001. **Upstream diff:** the 3 gate lines stay 3; plus the module name, the
  `pub use` and one or two header lines.
- **Proof:** Linux and windows-gnu `cargo check`. The kernel build must select the same module as before: `unix` is a
  property of the kernel's target that I did not check, but it has no `std` feature, so the result is the same.
  A Windows test that a name holding `0xff` survives `from_bytes`/`as_bytes`.
- **Effort S, risk low.** No dependencies.

## 4. The constructor

**Verdict: partly.** `os/windows_user/module.rs` panics inside an `extern "C" fn`, but it is line for line what
`os/linux_user/module.rs` does, and a message does come out. Measured under Wine with a small program using the
same section and the same panic: `bcachefs_init: ENOMEM` is printed, followed by "panic in a function that cannot
unwind", a backtrace and an abort: 56 lines, exit code 9. Printing one line and calling `std::process::exit(1)` from
the same place: one line, exit 1. `main` did not run in either case.

**Design.** In the Windows file only: after `bcachefs_exit()`, `eprintln!("bcachefs: starting up failed: {e}")` and
`std::process::exit(1)`. Exit 1 is not one of `bcw`'s codes (0, 2-8), so the corpus and the hostile run still count it as
a crash. Linux keeps its panic.

Rejected: storing the error for the front end to ask for (every front end must remember); calling
`bcachefs_init()` from `main` (tests and other programs would need it too).

- **Files:** `os/windows_user/module.rs`. **Upstream diff:** none.
- **Proof:** the failing call needs a fault: build once with an `Err` put in by hand, record output and exit code before
  and after. No permanent fault-injection hook for one line.
- **Effort S, risk low.** After point 1, so that this early exit cannot hang either.

## 5. The size of patch 0001

**Verdict: partly.** The numbers now (`git apply --numstat` over 0001 and 0010; no other patch touches an upstream file):

| | Files | Lines |
|---|---:|---|
| 0001, all in `fs/`, `futex/`, `os/` | 16 | +85 / -28 |
| 0010, three `Cargo.toml` | 3 | +36 / -18 |
| **together** | **19** | **+121 / -46** |
| 0010, `Cargo.lock` | 1 | +47 / -14 |

Inside 0001, the `sys` module is +30 (`linux_user/mod.rs`), percpu +13/-8, the shim's build script +10, and 13 files
change 1 to 6 lines each.

**Can it be smaller?** Not cleanly, as far as I can find:

- *A Windows crate named `rustix`*, so linux_user needs no `sys`. Cargo refuses it (tried): "Dependency 'rustix' has
  different source paths depending on the build target". An `extern crate ... as rustix` might get past that and
  save about 40 lines, but it is a disguise no reviewer would thank us for.
- *Without percpu's reserve and commit* (-13): Windows would commit 256 MiB per thread again (docs/performance.md).
- *Copies of the six files:* 2,050 duplicated lines, rejected on 2026-12-06.
- *No `#[path]` in `workqueue.rs`, no `cfg(test)` gate in `posix/dev.rs`:* one line each, both needed.

**Design.** Make it easy to review instead: split 0001 into (a) `linux_user: name the OS calls in one module`, (b)
`percpu: reserve address space, commit what is used`, both valid on Linux alone, and (c) the `cfg` hooks. The final
tree is identical.

- **Files:** `patches/`, the "all live in patch 0001" sentence in the code-quality contract, `docs/agents/layout.md`.
- **Proof:** the tree hash of a fresh apply is unchanged; Linux checks after (a) and after (b).
- **Effort S, risk low.** Last of the series work, so the patches are regenerated once. Decision 3.

## 6. Reused Linux files

**Verdict: valid.** `os/windows_user/mod.rs` has 36 `#[path]` lines. The compiler's own list (the `.d` file of the
windows-gnu build) is longer, because those files pull in others: **56 files under `os/`, 15,824 lines**. 245 upstream
commits touched them from 2026-11-04 to the pin.

The canary (`canary.yml`, nightly, upstream master) already catches a changed file that no longer *compiles*. It does
not say which files changed and runs no test, so a change of behaviour passes unseen. Nor does anything watch
the files we *follow* without reusing: ours mirror `linux_user/{blkdev,compress,keyring,stacktrace,module}.rs`,
`futex/user.rs` and `fs/util/prompt/userspace.rs` (D2).

**Design.** `cargo xtask reused OLD NEW`, run on the clone:

- *reused*: read from the `.d` file, so nested modules are included and no list is kept by hand;
- *followed*: a short table in xtask, each file with our counterpart;
- output: every such file changed between the two commits, with commit count, lines and subjects, as Markdown.

It runs in the canary (pin to master, in the job summary; informational) and in a pin bump, where the list goes into
HANDOFF and each file gets a word. The canary also runs the Wine engine tests on master: a list alone does not
find a break. The canary's clone is shallow, so it must fetch the pin and the history between.

Rejected: a hash per file that fails CI (changes only on a pin bump, when everybody knows); parsing `#[path]`
(misses about 20 of the 56).

- **Files:** `xtask/src/` (new module, `cli.rs`), `scripts/canary.sh`, `canary.yml`, `docs/agents/layout.md`. **Upstream diff:** none.
- **Proof:** unit tests on a sample `.d` file and a two-commit git fixture: a changed nested file is listed, an unrelated
  one is not.
- **Effort M, risk low.**

## 7. Duplicates D2-D13

**D2, re-assessed: leave it, and let point 6 watch it.** Identical today are `fs_name`, `without_line_ending` and the
`Given` enum: about 25 lines. `read_passphrase` (about 25) has the same loop, but upstream's has a second arm for
systemd's agents, and `read_secret_line` shares only its pipe half. Sharing the identical part means a new upstream file
of about 35 moved lines plus two or three lines in `prompt.rs`, to save 25 of ours; sharing the loop would need an
abstraction over agents that Windows does not have. Upstream changed this module often before the pin, so a
moved block would conflict on rebases. The real risk is drift, and that is what the "followed" list is for.

| Id | Still open? | Fix in one line | Effort |
|---|---|---|---|
| D3 | yes, `CLEAN_CODES` plus bare 4/6/7/8 | `EXIT` names in `corpus.py`, and a test comparing them with `Class::CODES` | S |
| D4 | yes, and the console test is now in both too | `scripts/port-tests.sh native\|wine\|bcw\|corpus`, called by CI and `verify.sh` | M |
| D5 | yes (`seed.py` `format_image`, `corpus.py` `build`) | one `make_image()` in `trees.py`, with point 12's retry | S |
| D6 | yes (`seed.py` still has 124 and 752) | named offsets in `superblock.py`; constants in `common.rs` pointing there | S |
| D7 | yes; the identity is in 4 places | `scripts/lib.sh` with `upstream_field` and the identity | S, with point 11 |
| D8 | yes (`roadmap.rs:73`, `scorecard.rs:277`; `cli.rs:224`, `port.rs:101`) | `write_or_check()` and one `append()` | S |
| D9 | yes (`check_refusals`, `check_limits`) | `run_both(cmd, base)` | S |
| D10 | yes (`lib.rs:99,117,123,139`; `207,234,273`) | `mode(bi)` and `leaf(path)`; mask once | S |
| D11 | yes; toolchain `1.100.0` is written 17 times in 6 workflows | composite action `setup-port`, version from `rust-toolchain.toml` | M |
| D12 | yes (`fuzz.yml:54`, `Cargo.toml`, `seed.py`) | `cargo fuzz list` in the workflow | S |
| D13 | yes (`audit.yml`, `codeql.yml`) | drop the guard; `apply-patches.sh` handles it | S |

- **Upstream diff:** none. **Proof:** existing tests, the corpus subset, actionlint, and one green CI run for D4, D11-D13.
- **Order:** D10 changes `bcw.exe`, so it goes before the hostile run (and E7 with it, the slow directory lookup, if
  wanted). D4 and D11 before point 9, which would otherwise add a sixth copy of the setup.

## 8. Documents

**Verdict: valid.** Measured with `git ls-files -- PATTERN | xargs cat | wc -l` (`*.lock`, `LICENSE`, `patches/` and
test data left out; `os/windows_user` from the applied clone):

| Code | Lines | | Documents | Lines |
|---|---:|---|---|---:|
| `crates/` Rust | 1,897 | | `HANDOFF.md` | 698 |
| `os/windows_user` Rust | 2,049 | | `prompts/*.md` (12) | 1,247 |
| `xtask/` Rust | 3,424 | | `docs/agents/*.md` (8) | 1,296 |
| `fuzz/` Rust, Python | 420 | | `AGENTS.md`, `log/devlog.md` | 318 |
| `scripts/` | 2,169 | | **process, together** | **3,559** |
| workflows | 923 | | all other Markdown | 2,177 |
| **all** | **10,882** | | **all Markdown** | **5,736** |

(Before this session's files. `scorecard/*.toml` is another 963.) So there are fewer document lines than the review
counted, but 62% of them are agent process, and they are what a visitor meets first.

**Design.** The root keeps what a person needs; the process moves under `docs/agents`.

| File | New place |
|---|---|
| (new) | `CONTRIBUTING.md`, about 2 pages: what the port is, set-up, build and test, patch-series workflow, code rules, how a change is checked, device safety |
| `HANDOFF.md` | `docs/agents/HANDOFF.md`, newest 3 sections; the rest to `docs/agents/handoff-archive.md` |
| `log/devlog.md` | `docs/agents/devlog.md` |
| `prompts/*.md` | `docs/agents/prompts/` |
| `docs/agents/prior-art.md` | deleted (git keeps it): 288 lines, nearly all about other projects |
| `docs/agents/cleanup-plan.md`, `quality-review.md` | deleted or archived when done |
| `docs/upstream-style-check.md`, `docs/design/` | `docs/agents/` |
| `AGENTS.md`, `CLAUDE.md` | stay in the root (tools look there); AGENTS.md shrinks by what CONTRIBUTING.md says |
| `docs/gaps.md`, `scorecard.md`, `scorecard/` | stay: evidence, not process |

**What breaks and must change with it:**

- `xtask/src/hygiene.rs`: `REQUIRED_FILES` names HANDOFF.md (line 21); `check_handoff` and its messages.
- `xtask/src/verify.rs:43` reads `HANDOFF.md`; `xtask/src/unsafe_scan.rs:330` names it; tests in
  `xtask/tests/{verify,hygiene}.rs` and `tests/common/mod.rs:112`.
- `scripts/run-gated.sh:69` (`OUT=$ROOT/prompts`), `:311` (greps HANDOFF.md for NEED_MANAGER), `:321-322` (wrap-up text). The
  brief of this session forbids touching that script, so the owner must allow it (decision 5).
- `.gitignore`'s `/prompts/*` patterns: miss one and session output becomes committable.
- The link check finds every broken link, not names in plain text: `ci.yml`, `SECURITY.md`, `scorecard/port.toml`, AGENTS.md.
- `roadmap`, `scorecard` and the floors do not break: their paths stay. No xtask code reads hour estimates, so that column
  can go without a code change. `PROGRESS_DOCS` does not change.

**Hour estimates to remove:** `ROADMAP.md:3,13-16,68,71,73,78-86`. The brief names only the ROADMAP; the same figures are in
`docs/gaps.md:12-13,22-40,100,205,209`, `AGENTS.md:212` and `decisions.md:209` (history, stays). I recommend gaps.md
too, or the ROADMAP links to what it dropped.

**References to the owner's other projects** (case-insensitive grep for the five names; not repeated here, so that this
file is not a hit itself):

| File | Lines |
|---|---|
| `AGENTS.md` | 37 |
| `HANDOFF.md` | 609, 612, 656 |
| `ROADMAP.md` | 15, 36, 100 |
| `docs/agents/claude-loop.md` | 3, 35, 77 |
| `docs/agents/decisions.md` | 148, 191, 193, 203 |
| `docs/agents/prior-art.md` | 10, 28, 42, 43, 62, 68, 69, 77, 91, 109, 180, 194, 206, 208, 256 |
| `docs/architecture.md` | 55, 70, 76 |
| `docs/contracts/README.md` | 6 |
| `docs/contracts/on-disk-format.md` | 7 |
| `docs/contracts/test-images.md` | 5, 159 |
| `docs/gaps.md` | 13 |
| `docs/hardening.md` | 6, 20, 57 |
| `docs/performance.md` | 6 |
| `docs/scorecard.md` (generated) | 141, from `scorecard/safety.toml:55` |
| `log/devlog.md` | 4 |
| `prompts/cleanup-review.md` | 62 |
| `prompts/phase1-slice2.md` | 76 |

Three of the five names have no hit outside this session's brief. Not in the owner's
list but the same kind: two more project names and `/workspace/...`, `/home/box/...` paths in `claude-loop.md`,
`prior-art.md` and `.devcontainer/devcontainer.json:2`. Each reference goes by rewording: the rule stays, its origin
goes. In append-only files (decisions, devlog, HANDOFF, prompts) that edits history: decision 5. Old commits keep the
names in any case.

- **Proof:** `cargo xtask verify`; the grep returns nothing; an xtask test that a moved HANDOFF is still read; one
  `run-gated.sh` start with a trivial brief.
- **Effort M, risk medium** (the session tooling). Last, so it does not collide with the other sessions' records.

## 9. Windows CI

**Verdict: valid.** On real Windows today: `port-windows-msvc` in `ci.yml` (`cargo check -p bcachefs-kernel`, no test, no
link) and our own tooling in `build.yml`'s matrix. **No port code has ever run on Windows.** Everything that runs is
windows-gnu under Wine. I did not look at GitHub, so whether the MSVC check passes there is unchecked.

| | On `windows-latest` |
|---|---|
| Can | engine tests and `bcw` tests, windows-gnu first (what Wine tests and what we ship), then MSVC; a corpus run on images made elsewhere |
| Cannot | make images (the oracle is Linux-only); `console-test.sh` and the typed-passphrase checks (they use a Unix `pty`); raw disks; `bcw` on Linux as the second reader |
| Unknown | whether MSVC links and passes; whether the runner's MinGW fits Rust's windows-gnu std; whether bindgen's crate builds there without libclang (our build script returns before using it) |

`corpus.py` itself does not start on Windows: it imports `pty` and `termios`, and calls `wine`.

**Design.**

1. Job `port-windows`: matrix windows-gnu and windows-msvc, `cargo test -p bcachefs-kernel` with the same skips as Wine,
   then `crates/bcw`'s tests. It replaces the check-only job.
2. `port-corpus` (Linux) gains a step `corpus.py bundle DIR`: for each subset row the images, the manifest, and what the
   oracle and `bcw` on Linux said (listing, `show-super`, hashes, exit codes), plus the refusal images. Uploaded as an
   artifact, kept a few days.
3. A Windows step runs `corpus.py check-bundle DIR bcw.exe RESULTS`: same comparisons, recorded answers in place of
   the live second reader, no `wine` prefix, image hashes before and after. The Unix-only imports move into the
   console functions.

Size: the images of the CI subset plus `unclean` (16 files here, some of them refusal copies) come to 23 MB with gzip.
Committed images are ruled out by the hygiene gate (no `*.img`); committed manifests already exist but do not
replace the images. A second oracle on the Windows runner (WSL) would be slower and prove nothing more.

- **Files:** `ci.yml`, `scripts/corpus/corpus.py`, docs/development.md, the test-images contract. **Upstream diff:** none.
- **Proof:** the job is green with the row count it claims, and a bundle with one changed byte in a manifest fails.
  Compare its check count with the Wine run's for the same rows.
- **What it may claim:** "reads the test images on the Windows Server of GitHub's runner". Not desktop Windows, not
  disks, not a mount. It should get its own result file, separate from the Wine counts.
- **Effort M-L, risk medium:** the first real Windows run will probably find something, and each try needs a push by the
  owner. Start with `continue-on-error`, as gap G17 already allows for, and record it there.
- **Depends on:** point 1 (a test harness returns from `main`, so it can hang at exit), point 12, D4, D11.

## 10. What the documents promise

**Verdict: valid, and worse than the review says:** the README both overpromises and denies what exists. Proposed
wording is a recommendation; the owner decides (decision 6).

| Where | Claim now | Proposed |
|---|---|---|
| `README.md:13` | "Use bcachefs volumes on Windows." | "A read-only reader for bcachefs filesystems, for Windows. Experimental." |
| `README.md:18-22` | the engine can read images "and, later, disks"; a mount "comes after that"; "the aim is to offer the work upstream" | "Today it is a command-line program, `bcw.exe`, that lists and copies files out of bcachefs images. It never writes to the filesystem it reads. A read-only mount is a goal; there is none yet." No upstream sentence until there is something to say |
| `README.md:27-28` | "Phase 0 has not started ... no filesystem code yet" | what is tested, with the scorecard link: "Tested under Wine on Linux, against the Linux tools: 18 test images and partitions of one SD card. **Not tested on real Windows.**" |
| `README.md:30-37` | phase table, 0 and 1 "not started", and 5 "Write support (experimental)" | a short list: works under Wine / not there yet (mount, raw disks on Windows, snapshots). Write row removed |
| `README.md:45-46` | "Nothing here touches a real disk" | "The reader opens everything read-only. Our test script formats partitions of one dedicated test card; nothing else in this repository writes to a disk." Then: "Do not rely on it as your only way to your data." |
| `README.md:95-99` | port jobs "skipped until the port is added" | list the jobs that run; after point 9 add Windows |
| `README.md:39-40`, `ROADMAP.md:3` | alpha and beta, "~150-415 agent-hours away" | keep the gates as facts, drop the distance; phase 0's "the CLI does not build" is no longer the stage |
| `ROADMAP.md:26` | "cloud box"; "slice 2" | current state, plain words |
| `ROADMAP.md:27,50` | Explorer lists a volume, as phase 2's definition of done | fine as a gate; add "a goal, not a promise" once above the table |
| `ROADMAP.md:30,86` | phase 5 and "+300-800 h, experimental" | one line: "Later, not planned: write support." No phase, no gate, no time |
| `ROADMAP.md:88` | waits on "the WinFsp licence call" | decided 2026-12-07; remove. Same stale wording in `docs/gaps.md:259`, `AGENTS.md:98` and scorecard row MNT-1 ("missing") |
| `SECURITY.md:45-46` | "image files only. No code in this repository writes to a real block device" | **false since 2026-12-13**: `scripts/realdev.sh` formats test partitions. Say so, as in the README |
| `SECURITY.md:50-55` | "no filesystem code ... nothing to be vulnerable"; fuzzing "not yet in place" | what exists: hostile run (480 variants of 15 rows, before phase 3 and G11), five fuzz targets, no audit |
| `SECURITY.md:60` | "Write support comes last and will be experimental" | "The program is read-only." |
| `docs/parity.md:14` | "No Windows capability exists yet (phase 0 has not started)" | point at the scorecard; "under Wine" where true |
| `docs/parity.md:97` (write path) | "experimental when it comes; opt-in feature" | "not planned" |
| `docs/architecture.md:34` | linux_user is "never edited" | "edited only by patch 0001" |
| `docs/architecture.md:63` | "a cargo feature that stays off until phase 5" | "no write path". No such feature exists |
| `AGENTS.md:25`, `docs/gaps.md:37,123,367-370`, `docs/agents/layout.md:142`, `docs/contracts/os-backend.md:25,81`, `docs/design/*.md` | "phase 5", write support as a coming stage | "not planned"; `docs/design/write-gate.md` goes to `docs/agents` or is deleted |

No speed claim was found: `docs/performance.md` says there are no numbers and forbids inventing one. No document claims a
tested Windows version; `docs/winfsp-licence.md:91` names one only as ProjFS's requirement. "Safe" is used with
evidence, except as listed.

One limit belongs next to "it never writes": the evidence is SAFE-1, image hashes, and unchanged counters and
hashes on the SD card, all on Linux. Real Windows may touch a disk by itself (for example, offer to format a
partition it does not know); nothing of ours has tested that. The README should warn about it.

- **Files:** README, ROADMAP, SECURITY, the docs above, `scorecard/mount.toml` (then regenerate). **Upstream diff:** none.
- **Proof:** `cargo xtask verify`; each README claim carries a scorecard link. Making phase 5 disappear touches
  decision "read-only first; write support later" (2026-12-05): a new entry must supersede it.
- **Effort S-M, risk low.** First session: it is what users read.

## 11. AI section and commit identity

**Verdict: valid.** The README has a paragraph (`README.md:61-68`). It says there is "no human code review in the loop". The
brief asks for "under the owner's direction and review". Both cannot stand. Proposed text, with the sentence to choose
marked:

> ## How AI is used
>
> Almost all code and documentation here is written by AI agents (Claude Code). Thomas Barth directs the work: he
> decides what is built, sets the rules, and makes every release and every push. **[A: He reviews the results and
> the plans, but not every line of code.] [B: He reviews every change before it is pushed.]**
>
> Because of that, we rely on checks anyone can repeat: every claim of "works" links to a test result, the output
> is compared with the Linux tools byte for byte, and the rules the agents follow are in [AGENTS.md](AGENTS.md).
> This is not a substitute for an audit, and there has not been one.

I recommend A unless B is true in practice (decision 7).

**The identity.** The gate compares with one exact string, so the owner's decision of today already breaks it:

```text
$ cargo xtask verify --range origin/main..HEAD
verify: FAIL commit b1e2b44f86: author is 'windwerfer <...>', expected 'Thomas Grok Bot Barth <...>'
verify: FAIL commit 4c99875e17: author is 'Thomas Barth <...>', expected 'Thomas Grok Bot Barth <...>'
```

| Where | Change |
|---|---|
| `xtask/src/hygiene.rs:7` | the new identity (see below) |
| `xtask/tests/cli.rs:221`, `xtask/tests/common/mod.rs:49,51` | use the constant, or the new name |
| `AGENTS.md:143` | new identity |
| `docs/agents/decisions.md:186` | stays; a new dated entry supersedes it |
| `scripts/apply-patches.sh:54`, `scripts/regen-lock-patch.sh:15` | new name, from `scripts/lib.sh` (D7) |
| `scripts/run-gated.sh:320` | new name; needs the owner's leave (decision 5) |
| `patches/0001`-`0010`, line 2 (`From:`) | rewritten when session B exports the series; the tree does not change |
| `docs/agents/prior-art.md:39,157` | goes with the file (point 8) |
| `prompts/*.md` (9 old briefs) | **leave**: they record what was asked then, and are not read as rules |
| `/var/tmp/bcw/env.sh`, outside the repository | exports the old name: a session that sources it commits under it |

`docs/contracts/` has no hit. For the gate I recommend: required is `Thomas Barth <windwerfer@gmail.com>`; a second
list allows `windwerfer <windwerfer@gmail.com>`, the owner's own commits by hand (b1e2b44 is one, and history is not
rewritten). The old name is not needed: `origin/main` here is at 79001d7, so no old-name commit is unpushed.
The alternative is that the owner sets `git config user.name "Thomas Barth"`; b1e2b44 still needs the exception.

- **Proof:** the command above passes; a hygiene test accepts the new name and refuses the old.
- **Effort S, risk low. First of all.**

## 12. `compare_generator` and the empty listing

**Verdict: valid, confirmed.** `scripts/corpus/corpus.py:294`: `got and got <= want` is the empty *set* when `got` is
empty, `Tally.check` returns it, and `bool &= set` raises. Called directly with an empty listing, and with only
`lost+found`: `TypeError: unsupported operand type(s) for &=: 'bool' and 'set'`, after the failure was counted but before
anything was reported. The same error is in the owner's two logs (`/var/tmp/g11-corpus.out:26`, `g11-corpus2.out:26`).

**What should an empty listing be?** For the comparison: a **failure**. The row tests that written files come out, so
"nothing came out" must never pass. But the usual cause is the set-up: the kill landed before the first file. I formatted
the row's tree 14 times here, killed after 0.05 to 2 s, and compared `bcw` with the oracle's own
`list -b dirents`:

| Killed after | Paths listed by `bcw` | Dirents seen by the oracle |
|---|---:|---:|
| 0.05 to 0.12 s (five times) | 1, only `lost+found` | 1 |
| 0.2 s | 93 | 93 |
| 0.4 s (three times) | 432, 380, 199 | the same |
| 2.0 s | 640 | 640 |

An early kill is exactly the state that raises. So the oracle can tell the two causes apart without `bcw`.

**Design.** `bool(got) and got <= want` in the check. In `build`, for unclean rows: after the kill, if the oracle sees no
dirent besides `lost+found`, build again with twice the delay, at most 5 times, then raise the existing `RuntimeError`
(the row fails as "could not build the image"). A retry only ever repeats the *set-up*. Once the image holds files, an
empty `bcw` listing fails.

Rejected: only a longer delay (a guess about the machine); retrying the comparison (hides reader bugs).

- **Files:** `scripts/corpus/corpus.py`, a new `scripts/corpus/test_corpus.py`, `ci.yml` (stdlib `unittest` in the tooling job,
  which runs no Python test today). **Upstream diff:** none.
- **Proof:** unit tests with a hand-made manifest, no device, no format. `compare_generator` on the unclean row: empty gives
  `False` and one failure (raises today); only `lost+found` the same; a subset passes; an extra path fails. The retry: a
  stand-in oracle that reports nothing twice, then something.
- **Effort S, risk low.** The number of checks does not change, so the floors stay.

## 13. Who pushes

**Verdict: valid.** Live text to change to "the owner (Thomas) pushes":

| Where | Text |
|---|---|
| `AGENTS.md:154-155` | "Claude commits; the manager pushes" and the next sentence |
| `README.md:68` | "A manager pushes to `main`" (goes with point 11's section) |
| `docs/agents/claude-loop.md:11-12,118` | "starts the run, verifies, and pushes"; "Only the manager pushes" |
| `docs/agents/glossary.md:47-49` | Manager: "The supervising Grok Bot agent ... Pushes git" |
| `docs/agents/decisions.md:128,132` | frozen: a new entry supersedes it |
| `docs/agents/prior-art.md:41,75,158` | goes with the file |
| `HANDOFF.md:61,181,231` | old sections: history, stay; this session's section says it right |
| `prompts/` | old briefs stay; this session's brief is right |

The glossary needs more than a word: who *is* the manager now? The brief says "the owner's own Claude" reviewed and "the
manager" commits briefs. Proposed: "Manager: the agent that writes briefs and checks sessions for the owner. It commits;
it does not push, contact upstream or open devices." Decision 8.

- **Proof:** `git grep -niE 'manager.{0,30}push'` finds only history. **Effort S, risk none.** Same commit as point 11.

## 14. The hostile rerun

**Verdict: valid.** The last full run (480 variants, 15 rows, all clean) predates phase 3 and G11. Since then the superblock is
read once more before the open, the passphrase path exists, and there are three locked rows.

- **When:** once, at the end of session B, after points 1-4, D10 and E7: results count only for the exact `bcw.exe`
  and images (`shard_key`). Point 12 must be in, so that `check` can rebuild all images first. Points 6, 8, 9, 10, 11, 13 do
  not change the program, so they need no rerun. Anything later that changes `bcw.exe` needs its own decision.
- **Command**, after a full `corpus.py check` in the same WORK directory:

```sh
export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
H=/var/tmp/bcw/hostile6; mkdir -p $H
cp /var/tmp/bcachefs-windows-target/x86_64-pc-windows-gnu/release/bcw.exe $H/
python3 -I -u scripts/corpus/corpus.py hostile /var/tmp/bcw/images/corpus $H/bcw.exe \
  $H/hostile-results.toml $H/state.jsonl > $H/hostile.log 2>&1
```

- **Cost:** the last run took 26 min for 480 variants, so about 31 min for 576 at the same rate. The 96 new ones also pay
  for scrypt at each open, which has not been measured. It costs machine time, hardly any agent use: run it in the
  background. It resumes by row after a stop. Nothing else heavy beside it: the one unexplained hang came under load.
- **Needed:** `hostile_rows = 18` (a missing writer row is skipped without a word, so check the number), 576 variants, 576 clean,
  0 crash, 0 hang. A crash gets a fix and a regression test before anything else. A hang is run again with
  `--rerun ROW` on an idle machine and reported either way. Then the results go to `scorecard/hostile-results.toml` and the
  two floors rise from 480 to 576.

## Proposed sessions

| Session | Points, in order | Gates | Cost |
|---|---|---|---|
| **A. True and green** | A1: 11 (gate, identity, D7) and 13. A2: 12. A3: 10 and 11's README text | `cargo xtask ci`, `verify --range origin/main..HEAD`, the new Python tests, one corpus `check` | one session; check about 20 min |
| **B. The port's roots** | B1: 1. B2: 2. B3: 4. B4: 3. B5: 5 (one export, new `From:` lines). B6: D10, E7. Then 14 | fresh apply; engine tests native and Wine; console test; loom; stress; full corpus `check`; hostile | one to two sessions; check 20 min, hostile 31 min or more |
| **C. Checks** | C1: D3-D6, D8, D9, D11-D13. C2: 6. C3: 9 | `cargo xtask ci`, actionlint, corpus subset, then CI after the owner's push | two sessions: C3 needs pushes in between |
| **D. Documents** | 8 | `cargo xtask verify`, the greps, one trivial `run-gated.sh` start | one session |

A comes first because `verify` fails now and the README and SECURITY.md state false things. No device is needed
anywhere. After B, one read-only repeat on the SD card would be good, but `realdev.sh run` erases partitions, so that
is the owner's call.

## Decisions needed from the owner

1. **Percpu destructor without a lock** (point 1): about 12 more changed lines in upstream's `percpu.rs`, as a better-design
   exception. *Recommended: yes.*
2. **loom as a test-only dependency** of a small crate of ours, never in upstream's lockfile (point 2). *Recommended: yes.*
3. **Split patch 0001 in three** (point 5), changing one sentence of the code-quality contract. *Recommended: yes.*
4. **D2 stays**, watched by the "followed files" list (points 6, 7). *Recommended: yes.*
5. **The document move** (point 8): the move list; deleting `prior-art.md`; leave to edit `run-gated.sh`; hour estimates out of
   gaps.md too; and whether project references also leave the append-only history files. *Recommended: yes to all; in history
   files, replace only the names and say so in a decision entry.*
6. **The wording of README, ROADMAP and SECURITY** (point 10), and a decision entry turning "write support later" into "read-only;
   write support not planned". *Recommended: as in the table.*
7. **The AI section: sentence A or B** (point 11). *Recommended: A, unless every change really is read before a push.*
8. **Who the manager is** (point 13), and **which identities the gate accepts** (point 11). *Recommended: the glossary text above; "Thomas
   Barth" required, "windwerfer" allowed for the owner's own commits.*
9. **Do not push before A1**, or accept one red CI run. *Recommended: wait for A1.*

## Not checked

- Anything on real Windows: the exit hang, the fix for it, `bcw.exe`, the tests. No Windows machine here.
- The state of CI on GitHub, so also whether the MSVC check passes there. Not queried.
- The exit fix inside the real engine: shown with small stand-in programs only; no port code was changed.
- The loom result is for a hand-written copy of the core, not for `urcu.rs` itself. No stress test was written or timed.
- The kernel build of `os_str.rs` (point 3): reasoned, not built.
- The empty `unclean` listing came only from kills at 0.12 s or earlier here; at 0.4 s it did not happen in three tries, so the
  owner's two cases are explained by a slower start, not reproduced.
- The time of the hostile run on the three locked rows. `actionlint`, `cargo audit` and `cargo deny` were not run.
