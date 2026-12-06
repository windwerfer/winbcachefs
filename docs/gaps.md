# Where winbcachefs falls short of the goal

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** minor (G17 known CI exceptions; G1 actual corrected) · **Target:** bcachefs-tools at the pinned upstream SHA, readable on Windows

Every known shortfall between this repository and "a Windows user can read a bcachefs filesystem", one
entry each, ranked by what blocks the next phase. This is the work list agents pick from: take the
highest-ranked entry that nobody is working on. When you close part of one, update its evidence and
estimate here, flip the matching rows in `scorecard/*.toml` (and regenerate
[scorecard.md](scorecard.md)), and add a revision-history row. `cargo xtask verify` checks that the
table and the entries agree and that every scorecard row names a gap that exists here.

Estimates are agent wall-clock hours for one agent working sequentially, including tests. They are
**uncalibrated guesses**: PhotoCraft calibrated its hours against 1,004 merged PRs, and we have none.
Recalibrate after phase 0 from `log/devlog.md` and the commit history, and say so in the revision
history. **Human** marks what an agent cannot finish alone.

Phases are defined in [ROADMAP.md](../ROADMAP.md#phases). Upstream facts below were read from
bcachefs-tools at 11c35f7 (2026-12-04) and must be re-checked after a rebase.

## Summary

| # | Gap | Kind | Blocks | Estimate | Parity |
|---|---|---|---|---:|---|
| G1 | `fs/` does not yet compile for Windows | port | phase 0 | ≈20 min (actual, spike) | [parity](parity.md#port-surface) |
| G2 | OS port: threads, time, memory, stubs | port | phase 1 | 30–80 h | [os-backend](contracts/os-backend.md) |
| G3 | Sync primitives and C libraries (liburcu, lz4, zlib, zstd) | port | phase 1 | 30–90 h | [os-backend](contracts/os-backend.md) |
| G4 | Read-only block-device backend | port | phase 1 | 15–40 h | [os-backend](contracts/os-backend.md) |
| G5 | Image reader (list, cat, export, show-super) | front end | phase 1 | 25–70 h | [parity](parity.md#read-path) |
| G6 | Image corpus and the Linux oracle | testing | phase 1 | 20–50 h | [test-images](contracts/test-images.md) |
| G7 | Hostile images: limits, fuzzing, future versions | safety | phase 1 | 25–60 h | [hardening](hardening.md) |
| G8 | Windows semantics: names, case, time, attributes, links | front end | phase 2 | 30–70 h | [windows-semantics](contracts/windows-semantics.md) |
| G9 | Read-only WinFsp mount and its licence | front end | phase 2 | 40–100 h + human | [parity](parity.md#mount) |
| G10 | Windows VM rig and real hardware | testing | phases 2–3 | 10–30 h + human | [parity](parity.md#mount) |
| G11 | Encryption: unlock and decrypt | feature | phase 3 | 20–60 h | [parity](parity.md#encryption) |
| G12 | Multi-device, tiers, erasure coding, degraded reads | feature | phase 3 | 30–80 h | [parity](parity.md#multi-device) |
| G13 | Upstream churn and upstreaming (#983) | process | phase 4 | 30–80 h + human | [layout](agents/layout.md) |
| G14 | Write support | feature | phase 5 | 300–800 h | [parity](parity.md#write-path) |
| G15 | Distribution: build, installer, WinFsp dependency | release | phase 2 | 15–40 h + human | [parity](parity.md#mount) |
| G16 | Performance: throughput, mount latency, big directories | performance | phase 2 | 20–60 h | [performance](performance.md) |
| G17 | Known CI exceptions: upstream advisories, upstream test bugs, stub failures | process | none (CI green) | 1–3 h per rebase | [layout](agents/layout.md) |

## Port gaps

### G1. `fs/` does not yet compile for Windows
- **Status:** the spike (2026-12-06) is done for `fs/`: `cargo check --target x86_64-pc-windows-gnu -p
  bcachefs-kernel` passes at 11c35f7 with the patch series in `patches/`, with stubs. The CLI crate
  (`bcachefs`, `src/`) does not build: 286 errors, below. Spike report: `log/devlog.md`.
- **What the series changes outside `os/windows_user/`:** 12 upstream files, +57/−20 lines (plus 11
  lines of `Cargo.lock`): the hook (`fs/mod.rs`, two `cfg_attr` lines), target-specific dependency
  tables (`Cargo.toml`, `fs/Cargo.toml`, `futex/Cargo.toml`), `futex/lib.rs` (a `#[path]` to
  `os/windows_user/futex.rs`), `os/linux_user/shim/build.rs` (on Windows, copy
  `os/windows_user/shim_bindings.rs` instead of running bindgen), and five `fs/` spots that name
  unix-only std or `rustix` (`util/os_str.rs`, `errcode.rs`, `mod.rs` `path_to_cstr`,
  `util/mod.rs` plymouth, `util/prompt.rs`) plus one shared file (`os/linux_kernel/file.rs`) and one
  test (`posix/dev.rs`). That is wider than "a hook and Cargo tables": the owner may want the
  `fs/` spots reviewed (TOOL-10 gate wording).
- **Errors met, in order** (exact counts from `cargo check --keep-going`):
  1. Dependencies that never reach `fs/`: `bcachefs-futex` 6 (`rustix::thread`, `rustix::time`,
     `libc::syscall`, `SYS_futex`), `linux-keyutils` 13 (`libc::EKEYREVOKED`, `ENOKEY` ...),
     `io-uring` 53, and the `bcachefs-shim` build script (`pkg-config has not been configured to
     support cross-compilation`: liburcu, zlib, lz4, zstd). Fixed by dependency gating and the shim
     branch.
  2. `bcachefs-kernel`: 177 errors, by module: `os/linux_user/compress.rs` 46 and `fs/data/compress.rs`
     34 (C codec constants), `blkdev.rs` 34, `rcu.rs` 11, `stacktrace.rs` 10, `util/prompt/userspace.rs`
     9, `sched.rs` 7, `srcu.rs` 5, `kernel.rs`/`alloc.rs` 3 each, `plymouth.rs`, `errcode.rs`,
     `shrinker.rs` 2 each, one each in `os_str.rs`, `mod.rs`, `util/rcu.rs`, `util/rcu_pending.rs`,
     `btree/trans.rs`, `spinlock.rs`, `percpu.rs`, `keyring.rs`, `file.rs`. All cleared; `fs/` itself
     needed no logic change, only the five spots above.
  3. The `bcachefs` binary: 286 errors in 36 files of `src/`, all Linux-isms: `rustix` (273 mentions),
     `libc` (46), `std::os::fd` (29), `fuser` (28), `fiemap` (18), `rsblkid` (6). Worst files:
     `commands/fusemount.rs` 44, `copy_fs.rs` 34, `wrappers/handle.rs` 26, `wrappers/bdev.rs` 17,
     `util.rs` 17, `commands/migrate.rs` 17, `commands/damage.rs` 16, `commands/mount.rs` 13.
     `crossterm` needs its `windows` feature; `fiemap` and `rsblkid-sys` and `fuser` do not build.
- **Done when:** PORT-0-1 to PORT-0-4 are done (they are; see the scorecard). The remaining question
  is the CLI: carve a subset or write a front end (G5, architecture open decision 1).
- **Impact:** phase 0's real output: the engine is small to port (+57/−20 lines in 12 upstream files,
  everything else a new directory); the CLI is where the work is.

### G2. OS port: threads, time, memory, stubs
- **Status:** `os/windows_user` exists (2,721 lines, 15 files). Of its 42 module declarations (one is `sys`), 31 are
  `#[path]` reuses of `linux_user` / `linux_kernel` / shared files that compile unchanged on Windows
  (`alloc`, `slab`, `crypto`, `checksum`, `lockdep`, `jump_label`, `posix_acl`, `printk`, `mutex`,
  `rwsem` ...). Six are copies of `linux_user` files that differ only in their imports
  (`kernel`, `percpu`, `sched`, `spinlock`, `shrinker`, `workqueue`: 2,052 of the 2,721 lines, because
  rustix is Unix-only and a `#[path]` file cannot be edited); they route through `sys.rs`.
  `sys.rs` is the one layer over Windows: futex wait/wake, `sysinfo`, `clock_gettime`, `mmap_anonymous`
  fail loudly (`unimplemented!` naming the Win32 call); `gettid` is a per-thread counter.
- **Ask for upstream:** the six copies would not exist if `linux_user` named its rustix calls through
  one small module; that is a patch to propose, not to make silently (phase 4).
- **Impact:** blocks phase 1. Stubs fail loudly (an error naming the module), never silently succeed.
- **Estimate:** unchanged (30–80 h); the skeleton took about half an hour, the remaining work is the
  Win32 bindings and their tests.

### G3. Sync primitives and C libraries
- **Status:** Windows needs no liburcu or C codecs to compile: the shim's `build.rs` copies
  `os/windows_user/shim_bindings.rs` (hand-written `rcu_head`, `urcu_gp_poll_state`, the RCU entry
  points as loud stubs, zlib/zstd constants) instead of running bindgen; `compress.rs` is a loud stub
  of the lz4/zlib/zstd surface. `mutex`, `rwsem`, `percpu_rwsem` reuse linux_user's parking_lot-based
  files unchanged. What is not done: RCU itself, and all three codecs.
- **Why the C route is expensive:** there is no cross `pkg-config` for the windows-gnu target on the
  box, and no MinGW build of liburcu (liburcu has no Windows port), zlib, lz4 or zstd.
  Pure-Rust decompressors are enough for the read-only phases (compression is write-side), so the
  recommendation is Rust crates for decompression and a Rust RCU; see
  [architecture](architecture.md#open-decisions).
- **Tests that hit the RCU stub today:** `os::bio::iter::tests::{ranges_and_chunks,
  remapping_ends_with_its_borrow}` (`call_rcu`), under Wine.
- **Impact:** blocks phase 1. Compression is on the critical path of reading real filesystems.

### G4. Read-only block-device backend
- **Status:** `os/windows_user/blkdev.rs` has the surface `fs/` uses (21 items, from the compile
  errors) as stubs: `open_by_path`, `submit_bio` and the size queries fail loudly. `fs/` never names
  `BlockDevice::fd()`; only `src/` does, so the backend can use a Windows handle internally.
- **Done when:** images open through ordinary file I/O, raw devices through `CreateFileW` on
  `\\.\PhysicalDriveN` opened read-only with sector-aligned reads, and no write path is compiled in
  until phase 5 (SAFE-1).
- **Impact:** blocks phase 1 (images) and phase 3 (devices).

### G5. Image reader
- **Missing:** the first user-visible program: `show-super`, list, stat, cat, export a tree, on an
  image file, under Wine.
- **Evidence:** upstream already has the commands this is modelled on in `src/commands/`
  (`list.rs`, `data_read.rs`, `image.rs`, `fusemount.rs`, `copy_fs.rs`); `src/` pulls in
  `libc`, `rustix`, `linux-keyutils`, `fuser` and `rsblkid`, so reuse of the upstream binary as is
  is unlikely. Whether to carve out a subset or write a small front end is an open decision in
  [architecture](architecture.md#open-decisions).
- **Impact:** the phase 1 gate. Everything after builds on it.

### G6. Image corpus and the Linux oracle
- **Missing:** no images, no generator, no oracle hashes, no differential test.
- **Evidence:** upstream can format with a chosen on-disk version (`bcachefs format --version`,
  `src/commands/format.rs`), which makes an old-version corpus possible. The design is in
  [test-images](contracts/test-images.md).
- **Impact:** without a corpus, "works" cannot be measured. This is PhotoCraft's PSD-oracle idea
  applied here: the Linux build of the same engine is the oracle, and the Windows build must agree
  with it byte for byte.

### G7. Hostile images
- **Missing:** every control in [hardening](hardening.md) is a plan: size and count limits, checked
  arithmetic review, a hostile corpus, fuzz targets, refusal of future versions and unknown
  incompatible features.
- **Follow-up (not yet):** once the image reader has on-disk parsing code and the SAFE-4 fuzz targets
  exist, add a fuzz CI workflow (`cargo-fuzz`, nightly) modelled on MirrorWire's fuzz workflow
  (scorecard row SAFE-7). Building it earlier would fuzz nothing.
- **Evidence:** upstream's `fs/` is written for the kernel, where a damaged filesystem is something
  fsck repairs. A Windows user opening an image from someone else makes the image untrusted input.
- **Impact:** an agent rule ("never panic on hostile input") with nothing yet enforcing it. Phase 1
  cannot pass its gate without SAFE-2.

### G8. Windows semantics
- **Missing:** the mapping from byte-string POSIX names and metadata to Windows is only drafted in
  [windows-semantics](contracts/windows-semantics.md).
- **Evidence:** bcachefs names are byte strings; Windows needs UTF-16 and forbids `<>:"|?*\`, device
  names such as `CON`, and trailing dots or spaces. Format 1.24 adds casefolded directories.
- **Impact:** a wrong mapping loses files or makes two files collide. Owner review needed before
  the contract is frozen.

### G9. Read-only WinFsp mount and its licence
- **Missing:** the mount, and the licence decision. WinFsp's licence terms for a GPL-2.0-only
  program must be read and recorded before any code links to it.
- **Evidence:** WinFsp is a kernel driver; it cannot run under Wine, so only a real Windows VM can
  test this (G10).
- **Human:** the licence call, and the VM.
- **Impact:** the phase 2 gate. The alternative front ends (ProjFS, Dokan) share most of the work in
  G8.

### G10. Windows VM rig and real hardware
- **Missing:** no Windows machine is available to agents yet. A 2017-class machine may follow, but
  later.
- **Evidence:** Wine runs a Windows `.exe` and proves nothing about WinFsp, raw disks or Explorer.
- **Human:** the machine, a Windows licence for the VM, and explicit approval of any scratch device.
- **Impact:** phases 2 and 3 cannot be claimed without it.

## Feature gaps

### G11. Encryption
- **Missing:** unlocking and decrypting. Upstream unlocks through the Linux keyring
  (`os/linux_user/keyring.rs`, `linux-keyutils`) with a passphrase; data uses ChaCha20-Poly1305
  (`CsumType::chacha20_poly1305_80` / `_128`, `fs/format.rs`).
- **Impact:** encrypted filesystems are unreadable until a Windows replacement for the keyring
  exists. The passphrase must never reach logs or the repository.

### G12. Multi-device, tiers, erasure coding, degraded reads
- **Missing:** discovering member devices on Windows (upstream scans with udev and blkid), reading
  across replicas, targets and stripes, and a degraded read with a device missing.
- **Impact:** a multi-device filesystem on Windows is unreadable until then.

## Process gaps

### G13. Upstream churn and upstreaming
- **Missing:** the upstream-diff gate (TOOL-10), a rebase routine proven on a real upstream move, and
  the conversation on #983.
- **Evidence:** upstream commits daily (the pinned SHA is from 2026-12-04). A tiny hook and an
  isolated `os/windows_user` are the strategy; nothing proves it holds until the first rebase.
- **Human:** contacting upstream is the owner's call (AGENTS.md §7).

### G17. Known CI exceptions
Every place CI skips or ignores something in the port, why, and when it goes away. Each one is
named in the workflow next to the skip; any *other* failure still fails the job. Re-check all of
them after every upstream rebase and drop the ones that no longer apply.
- **Upstream lockfile advisories** (`.github/workflows/audit.yml`, step "cargo audit
  (bcachefs-tools lockfile)", `--ignore` flags, each printed as a warning and in the job summary).
  Our own workspace lockfile is audited with no ignores.
  - `RUSTSEC-2026-0385` ctutils 0.4.2 (non-constant-time mask generation), fixed in ≥ 0.4.4:
    <https://rustsec.org/advisories/RUSTSEC-2026-0385>. Pulled in by upstream's RustCrypto pins.
  - `RUSTSEC-2026-0486` rustix 1.1.4 (xattr functions with a zero-length buffer), fixed in
    ≥ 1.1.6: <https://rustsec.org/advisories/RUSTSEC-2026-0486>. Reported as a vulnerability on the
    CI runner; cargo-audit 0.22.2 on the box lists it as "unsound" (a warning). Ignored either way.
  - Not ignored, only warnings: chrono and paste (unmaintained), clipboard-win (yanked).
  - Goes away: when a rebase moves upstream's `Cargo.lock` past the fixed versions. Not bumped in
    `patches/`: a lockfile bump is upstream's call and would widen the series.
- **Upstream test bug** (`.github/workflows/ci.yml`, job `port-native`, `--exact --skip`):
  `backtrace_test::backtrace_current` and `backtrace_test::backtrace_other_thread` panic with
  "attempt to subtract with overflow" at `os/linux_user/stacktrace.rs:182:43` in a debug build.
  Reproduced on a pure 11c35f7 checkout with no patches (2026-12-06, Rust 1.100.0,
  `cargo test --locked --bin bcachefs backtrace_test`), so it is upstream's. Not fixed here (no
  upstream logic edits). Upstream-issue candidate, to raise with results when the owner opens
  contact (AGENTS.md §7).
- **Stub failures under Wine** (`.github/workflows/ci.yml`, job `port-wine`, `--exact --skip`):
  `os::bio::iter::tests::ranges_and_chunks` and
  `os::bio::iter::tests::remapping_ends_with_its_borrow` reach `call_rcu`, a stub that panics until
  the Rust RCU lands (G3; drop both skips then). `locking::seqlock::tests::no_torn_reads` is a
  400k-iteration stress test that runs for minutes under Wine in a debug build (skipped since the
  spike; could return in a release-mode run).
- **No `bcachefs.exe` yet** (`.github/workflows/build.yml`, job `port-windows`): the CLI build step
  is `continue-on-error` because `src/` does not build for Windows (G1, 286 errors; G5). The engine
  cross build in the same job must pass. The Wine smoke test and the artifact run only when the exe
  builds, and the job prints a warning when it does not. Goes away with G5.
- **Not an exception:** the windows-latest MSVC check (`port-windows-msvc`) is strict. It never ran
  before (the patch step ran under pwsh and did nothing); a local `cargo check --target
  x86_64-pc-windows-msvc -p bcachefs-kernel` from Linux passes, which does not prove the Windows
  runner. If it fails there on real code, mark it `continue-on-error` and list it here.

### G14. Write support
- **Missing:** all of it, by decision: read-only first, write last and experimental.
- **Impact:** none until phases 1–3 pass. Opening it needs the owner (AGENTS.md §5).

### G15. Distribution
- **Missing:** a release build in CI, a portable zip or installer, and documentation of the WinFsp
  dependency.
- **Human:** signing certificates, if ever wanted.

### G16. Performance
- **Missing:** no measurement exists. [performance](performance.md) fixes how to measure before a
  number may appear.
- **Impact:** a read-only mount that stalls Explorer on a large directory is a failed mount even if
  every byte is correct.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: 16 gaps, ranked by the phase they block, with upstream facts read at 11c35f7 |
| 2026-12-05 | minor | G7: fuzz CI workflow follow-up, deferred until parsing code exists |
| 2026-12-06 | minor | Port is a patch series, not a submodule (decision 2026-12-05) |
| 2026-12-06 | major | Phase 0 spike results: G1 closed for `fs/`, G2–G4 evidence from the skeleton, CLI blockers counted |
| 2026-12-06 | minor | G17: known CI exceptions (upstream advisories, upstream backtrace test bug, Wine stub skips, no bcachefs.exe); G1 actual corrected to ≈20 min |
