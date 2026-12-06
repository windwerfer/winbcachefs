# Where winbcachefs falls short of the goal

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** minor (port is a patch series, not a submodule) · **Target:** bcachefs-tools at the pinned upstream SHA, readable on Windows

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
| G1 | `fs/` does not yet compile for Windows | port | phase 0 | 8–25 h | [parity](parity.md#port-surface) |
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

## Port gaps

### G1. `fs/` does not yet compile for Windows
- **Missing:** nothing has been built for `x86_64-pc-windows-gnu`. `bcachefs-tools/` is a gitignored
  clone; the port will be a patch series (`patches/`) on `UPSTREAM`, and CI's port jobs skip until it exists.
- **Evidence:** upstream selects its OS port with one line pair in `fs/mod.rs`
  (`#[cfg_attr(kernel, path = "../os/linux_kernel/mod.rs")]` and
  `#[cfg_attr(not(kernel), path = "../os/linux_user/mod.rs")]`, lines 222–224), so a third port is
  structurally possible. `fs/` is ~192k lines of Rust, `os/` ~169k (including the kernel port and
  vendored code), `src/` ~28k. `fs/mod.rs` also calls `std::os::unix::ffi::OsStrExt` in
  `path_to_cstr` (userspace only), which will not exist on Windows.
- **Done when:** the spike report (PORT-0-2) lists every error by module, the hook (PORT-0-3) is a
  handful of lines, and `fs/` compiles for the target with every stub listed (PORT-0-4).
- **Impact:** blocks everything. The spike's real output is a decision: is the port small enough to
  upstream, or does it need changes in `fs/` that Kent would have to accept first?

### G2. OS port: threads, time, memory, stubs
- **Missing:** `os/windows_user` does not exist. The modules `fs/` needs from an OS port are listed
  in [os-backend](contracts/os-backend.md) (about 40, counted from `os/linux_user/mod.rs`).
- **Evidence:** Linux userspace implements them with futex, `gettid`, signals, `/proc`, `mmap` and
  `rustix` (`sched`, `kernel`, `percpu`, `shrinker`, `stacktrace`). Windows needs equivalents
  (`WaitOnAddress`, threads, `VirtualAlloc`, `QueryPerformanceCounter`) or honest stubs. Much of the
  rest is already portable: `alloc`, `slab`, `crypto` (RustCrypto), `lockdep`, `jump_label`,
  `posix_acl` and `printk` are plain Rust or no-ops, so the real work is smaller than the module count.
- **Impact:** blocks phase 1. Stubs must fail loudly (an error naming the module), never silently
  succeed.

### G3. Sync primitives and C libraries
- **Missing:** replacements for `mutex`, `rwsem`, `spinlock`, `percpu_rwsem`, `rcu`, `srcu`, which
  upstream builds on pthreads, futexes and **liburcu**, and a Windows build of the C libraries the
  shim binds.
- **Evidence:** `os/linux_user/shim/build.rs` runs bindgen over `wrapper.h`, which includes
  `urcu.h`, `lz4.h`, `lz4hc.h`, `zlib.h`, `zstd.h` and `zstd_errors.h` (`RCU_MEMBARRIER` flavour,
  `_LGPL_SOURCE`). The compression code (`compress.rs`) and checksums (`checksum.rs`) sit on these.
  Options: build the C libraries with MinGW, use pure-Rust crates for compression, or implement RCU
  as a Rust library with the same API. Choosing is a decision for `decisions.md`.
- **Impact:** blocks phase 1. Compression is on the critical path of reading real filesystems
  (zstd and lz4 are common defaults).

### G4. Read-only block-device backend
- **Missing:** a `blkdev`/`bio` implementation for Windows. Upstream uses `io_uring`, `ioctl` and
  `rustix` (`os/linux_user/blkdev.rs`).
- **Evidence:** none yet; see the sector-size rule in [architecture](architecture.md#design-rules).
- **Done when:** images open through ordinary file I/O, raw devices through `CreateFileW` on
  `\\.\PhysicalDriveN` opened read-only with sector-aligned reads, and no write path is compiled in
  until phase 5 (SAFE-1).
- **Impact:** blocks phase 1 (images) and phase 3 (devices).

## Front-end gaps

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
