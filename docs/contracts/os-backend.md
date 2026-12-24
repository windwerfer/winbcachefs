# OS backend contract

> **Last reviewed:** 2026-12-13 · **Last updated:** 2026-12-24 · **Change:** minor (rule 2: an empty stack trace is no stub) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** draft

What `fs/` needs from an OS port. Upstream selects the port in `fs/mod.rs` (lines 222–224):

```text
#[cfg_attr(kernel, path = "../os/linux_kernel/mod.rs")]
#[cfg_attr(not(kernel), path = "../os/linux_user/mod.rs")]
pub mod os;
```

`os/windows_user` must provide the same module tree under `crate::os`. The tree below is what
`os/linux_user/mod.rs` declares at the pinned SHA (41 modules). It is the interface; the Windows
column is a plan, to be confirmed or replaced by the spike (PORT-0-2).

## Rules

1. **Everything Windows-specific lives under `os/windows_user`.** The only edit outside it is the
   hook above (one more `cfg_attr` pair, or an equivalent of a few lines), and possibly
   target-specific dependency tables in `Cargo.toml`.
2. **A stub fails loudly.** It returns an error or logs once at `error` level naming the module
   and the call; it never reports success for work it did not do. Every stub is listed in the
   *Windows status* table below when it lands.
   A stack trace is the exception: it is empty, since `fs/` prints one in its message about a damaged btree node.
3. **The block backend is read-only** (SAFE-1). No module here may open a device for writing; write
   support is not planned.
4. **No `unsafe` outside FFI.** Every `unsafe` site shows in the CI unsafe report.
5. **Windows APIs are reached through one thin layer** inside `os/windows_user` so a later crate
   swap (`windows-sys` versus `windows`) touches one place.

## Module table

"Shared" modules are pulled in by `#[path]` from `os/` and carry no OS code of their own; the
Windows port includes them the same way. Linux dependencies were read from each file's imports.

| Module | Linux userspace implementation (verified from each file's header and imports) | Windows plan | Scorecard |
|---|---|---|---|
| `alloc`, `alloc_tag`, `slab` | Kmalloc/Vmalloc over std's allocator; no allocation profiling; slab caches are plain allocations | portable; compile as is, spike confirms | PORT-1-3 |
| `bio` | shared (`os/bio/mod.rs` through `#[path]`) | shared | PORT-1-4 |
| `blkdev` | a block device is a file descriptor, bios by io_uring or syscall (io_uring, ioctl, rustix, futex) | file I/O on images; read-only `CreateFileW` on devices | PORT-1-4 |
| `c` | what the shim headers named (task, work, bio, block-layer constants); nothing in C uses it | portable; spike confirms | PORT-1-6 |
| `checksum` | crc32c | crc32c crate or own table | PORT-1-5 |
| `compress` | flate, lz4, zstd through the C shim | MinGW-built C libraries or Rust crates (G3) | PORT-1-5 |
| `crypto` | ChaCha20, Poly1305 and SHA-256 from RustCrypto | pure Rust; reuse as is | PORT-1-5 |
| `debugfs` (only `CONFIG_DEBUG_FS`), `kobject`, `sysfs` | an in-process tree that `src/http.rs` serves; `kobject` and `sysfs` also mention `/sys` | portable apart from the HTTP side; stub or omit | PORT-1-6 |
| `file`, `ops`, `module_param`, `power_supply`, `unicode`, `vfs_inode` | shared with the kernel port through `#[path]` | shared | PORT-1-6 |
| `fs` | the VFS's types as far as both builds share names | portable; spike confirms | PORT-1-6 |
| `jump_label`, `lockdep`, `tracepoint` | static keys never enabled; no lockdep; tracepoints | no-op | PORT-1-6 |
| `kernel` | backtrace, futex, getrandom, rustix, signals, sched | reimplement (`BCryptGenRandom`, QPC, …) | PORT-1-2 |
| `keyring` | `linux-keyutils` | none: a key is never found, so `fs/` asks for the passphrase (decision 2026-12-13) | FEAT-8 |
| `kthread`, `sched`, `workqueue`, `timer` | threads, futex, `gettid`, signals; timers run by threads of their own | Windows threads and `WaitOnAddress` | PORT-1-2 |
| `module` | `bcachefs_init()` run as a constructor | a startup call in the front end | PORT-1-6 |
| `mutex`, `rwsem`, `spinlock`, `percpu_rwsem` | pthread, futex | Windows primitives or Rust implementations | PORT-1-1 |
| `percpu` | `/proc`, `mmap`, urcu | per-thread or per-CPU arrays via `GetCurrentProcessorNumber` | PORT-1-3 |
| `posix_acl` | none: an ACL is always `None` | same | PORT-1-6 |
| `printk` | stderr, so data on stdout stays clean | same, or map to `log` | PORT-1-6 |
| `rcu`, `srcu` | liburcu (memb flavour), futex | Rust RCU with the same API, or MinGW liburcu (G3) | PORT-1-1 |
| `shrinker` | a shrinker interface over rustix | stub (no memory-pressure callbacks) | PORT-1-3 |
| `simd` | vector registers always usable | same | PORT-1-6 |
| `stacktrace` | backtrace, gettid, signals | `backtrace` crate | PORT-1-6 |

Most of the table is portable already or a no-op; the real work is blocking I/O, threads and time,
RCU, the C compression libraries, and the keyring. The spike should measure that, not assume it.

## Windows status

What `os/windows_user` does at the pin plus `patches/` (2026-12-06), by what a read-only open and
read reach. Real: implemented and tested under Wine. Loud: fails with a message naming itself.

| Area | Status | Where |
|---|---|---|
| futex wait/wake (words and bytes) | real: `WaitOnAddress`, `WakeByAddress*` | `futex.rs`, `sys.rs` |
| clocks, jiffies | real: `QueryPerformanceCounter`; realtime from std | `sys.rs`, `futex.rs` |
| `sysinfo`, `mmap_anonymous`, `gettid` | real: `GlobalMemoryStatusEx`, `VirtualAlloc` (committed: no overcommit on Windows), `GetCurrentThreadId` | `sys.rs` |
| RCU (`rcu_read_lock` ... `call_rcu`, polling) | real: our own | `urcu.rs` via `shim_bindings.rs` |
| module init (`bcachefs_init`) | real: `.CRT$XCU` constructor | `module.rs` |
| block devices: image files | real, read-only by construction | `blkdev.rs` |
| block devices: a Linux partition by its Wine path (`Z:\dev\...`) | real under Wine, read-only; the size is where reads end (decision 2026-12-13) | `blkdev.rs` |
| block devices: raw `\\.\` devices | refused with `EOPNOTSUPP` and a message (phase 3) | `blkdev.rs` |
| decompression (lz4, zlib, zstd) | real | `compress.rs` |
| compression | loud stub (write support is not planned) | `compress.rs` |
| write and discard bios | fail (`BLK_STS_IOERR`, `EROFS`) | `blkdev.rs` |
| stack traces (`save_tsk`) | none taken: a trace is empty, not an error; symbols print as addresses | `stacktrace.rs` |
| passphrase prompt | real: the console with echo off, or a line from a pipe or file | `prompt.rs`, `sys.rs` |
| questions (`Prompt::put`, `answer_record`), a watch on a prompt | fail with `Unsupported`; only upstream's `src/` uses them | `prompt.rs` |
| keyring | none by design: never finds a key | `keyring.rs` |

Not reached by the image reader's read path (checked by running the corpus, G6): compression,
writes, discards, questions.

## Not part of the contract

Everything in upstream `src/` (the `bcachefs` command line: udev, FUSE through `fuser`, `rsblkid`,
`linux-keyutils`, `rustix`). Phase 1 either carves a subset out of it or writes a small front end;
that decision is in [architecture](../architecture.md#open-decisions).

## How to refresh after a rebase

```sh
diff <(git -C bcachefs-tools show OLD:os/linux_user/mod.rs | grep -E '^\s*(pub )?mod ') \
     <(git -C bcachefs-tools show NEW:os/linux_user/mod.rs | grep -E '^\s*(pub )?mod ')
```

A new or removed module is a row here and a decision entry. A changed signature shows up as a
compile error in `os/windows_user`; fix the port, never `fs/`.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: module table read from `os/linux_user` at 11c35f7 |
| 2026-12-06 | minor | Windows status: which entry points are real, which stay loud (decision 2026-12-06) |
| 2026-12-13 | minor | Block devices that Wine opens as files (decision 2026-12-13) |
| 2026-12-13 | minor | The passphrase prompt is real; no keyring (decision 2026-12-13) |
| 2026-12-13 | minor | Rule 3: read-only without an end date; write support is not planned (decision 2026-12-13, the cleanup plan) |
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-19 | minor | Rule 2: the *Windows status* table is the one list of stubs (decision 2026-12-19) |
| 2026-12-24 | minor | Rule 2: stack traces are empty instead of loud; the loud stub was a panic on a damaged image (AGENTS rule 1.4, choices 2026-12-24) |
