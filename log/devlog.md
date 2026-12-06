# Dev log (append-only)

- 2026-12-05: Rules adopted, xtask tooling crate and full CI added (CI, Build, Audit, CodeQL, dependency review, SonarCloud skeleton). No port code yet.
- 2026-12-05: PhotoCraft study folded in: ROADMAP, gaps (G1-G16), parity, architecture, contracts (os-backend, on-disk-format, test-images, windows-semantics), performance method, hardening, generated scorecard (69 rows) and `cargo xtask scorecard`; verify now checks progress docs. Open: the spike itself (G1), toolchain missing on the box.

- 2026-12-06: Phase 0 spike (one session, ~20 min wall-clock, 06:25-06:45 UTC; layout step ended 06:27, cross-build 06:27-06:44 UTC; corrected 2026-12-06: the box clock was Europe/Berlin, not UTC). Port is now a patch series: `UPSTREAM` (11c35f7), `patches/` (4), `scripts/{apply,export}-patches.sh`; xtask `port-status` and CI port jobs gate on them. `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel` passes (stubs); the `bcachefs` CLI does not (286 errors in `src/`). Wine: engine test exe 131 pass / 2 fail (RCU stub `call_rcu`) / 1 skipped (`no_torn_reads`, minutes under Wine). Linux oracle (pure 11c35f7) 1.39.7 at /var/tmp/bcw/oracle-target/release/bcachefs. Report below; open: CLI shape, RCU, codecs, real stubs.

## Phase 0 spike report (2026-12-06)

Upstream 11c35f7 (bcachefs-tools 1.39.7, on-disk 1.40), Rust 1.100.0, `cargo check --keep-going --message-format short`, target `x86_64-pc-windows-gnu`, mingw-w64 gcc, Wine 10. Raw logs were in /var/tmp/bcw (not kept).

**Order of failure at the start** (`-p bcachefs-kernel`, nothing changed):
1. `bcachefs-futex` (futex/user.rs): 6 errors: unresolved `rustix::thread`, `rustix::time`, `libc::syscall`, `libc::SYS_futex`, `libc::FUTEX_WAKE`, `libc::FUTEX_PRIVATE_FLAG`.
2. `linux-keyutils 0.2.5`: 13 errors (`libc::EKEYREVOKED`, `EKEYREJECTED`, `ENOKEY` ... do not exist in libc for Windows).
3. `io-uring 0.7.16`: 53 errors (Linux syscalls and types).
4. `bcachefs-shim` build script (os/linux_user/shim/build.rs:46): `pkg-config has not been configured to support cross-compilation` (probes liburcu, zlib, liblz4, libzstd). No MinGW build of these exists on the box; liburcu has no Windows port at all.

**After gating those dependencies** (`fs/Cargo.toml`, `futex/Cargo.toml`: `cfg(not(windows))` tables; shim build.rs copies `os/windows_user/shim_bindings.rs` on Windows): `bcachefs-kernel` 177 errors, all from `os/linux_user` pulled in by the old hook line or from `fs/` naming unix things:

| Module | Errors | Cause |
|---|---:|---|
| os/linux_user/compress.rs | 46 | C codec bindings (lz4, zlib, zstd) |
| fs/data/compress.rs | 34 | `c::ZSTD_ErrorCode_*`, `Z_*`, `MAX_WBITS` (bindgen constants) |
| os/linux_user/blkdev.rs | 34 | io_uring, rustix fs/ioctl/fd |
| os/linux_user/rcu.rs | 11 | liburcu bindings (`c::rcu_*`, `rcu_head`) |
| os/linux_user/stacktrace.rs | 10 | libc signals, dladdr |
| fs/util/prompt/userspace.rs | 9 | rustix termios and poll, `std::os::fd`, systemd ask-password, plymouth |
| os/linux_user/sched.rs | 7 | rustix futex, gettid, `rcu_*` |
| os/linux_user/srcu.rs | 5 | `c::rcu_head` |
| os/linux_user/kernel.rs, alloc.rs | 3 each | rustix clocks and sysinfo; `c::rcu_head` |
| fs/util/plymouth.rs, fs/errcode.rs, os/linux_user/shrinker.rs | 2 each | `std::os::unix::net`, `std::os::linux`; `From<rustix::io::Errno>`; sysinfo |
| one each | 1 | fs/util/os_str.rs and fs/mod.rs `std::os::unix::ffi::OsStrExt`; os/linux_kernel/file.rs `std::os::unix`; util/rcu.rs, util/rcu_pending.rs, btree/trans.rs `c::rcu_head`; spinlock.rs, percpu.rs rustix; keyring.rs `linux_keyutils` |

**Fix shape.** Hook: two `cfg_attr` lines in fs/mod.rs. `os/windows_user` (15 files, 2,721 lines): 31 of 42 module declarations are `#[path]` reuses of linux_user/shared files unchanged; 6 are import-only copies (kernel, percpu, sched, spinlock, shrinker, workqueue = 2,052 lines, because `#[path]` files cannot be edited and rustix is Unix-only); 4 are real stubs (blkdev, compress, keyring, stacktrace); `sys.rs` (the one layer over Windows APIs), `futex.rs` (loaded by the futex crate through a `#[path]`), `prompt.rs` (loaded by fs/util/prompt.rs through a `#[path]`), `shim_bindings.rs` (hand-written `rcu_head` and RCU stubs, zlib/zstd constants). Outside `os/windows_user`: 12 upstream files, +57/-20 lines (+11 Cargo.lock). Result: `bcachefs-kernel` checks clean; native Linux `cargo check -p bcachefs-kernel` still clean. A new `cargo test --no-run` build needed one more edit (`fs/posix/dev.rs` test uses `rustix::fs::makedev`).

**Whole workspace** (`cargo check --target x86_64-pc-windows-gnu`, the `bcachefs` binary): 286 errors in 36 files of `src/`, after gating rsblkid, linux-keyutils, fiemap, fuser to `cfg(not(windows))` and giving crossterm its `windows` feature. Mentions: rustix 273, libc 46, `std::os::fd` 29, fuser 28, fiemap 18, rsblkid 6, linux_keyutils 2. By file: commands/fusemount.rs 44, copy_fs.rs 34, wrappers/handle.rs 26, wrappers/bdev.rs 17, util.rs 17, commands/migrate.rs 17, commands/damage.rs 16, commands/mount.rs 13, commands/image.rs 9, bcachefs.rs 9, wrappers/sysfs.rs 8, commands/format_util.rs 8, http.rs 7, rest 1-5 each. Not fixable by cfg alone: the CLI is built on fds, ioctls and FUSE. Conclusion: carve a subset or write a front end (architecture open decision 1).

**Stubs (all fail loudly, `unimplemented!` naming the Win32 call):** futex wait/wake and byte variants, sysinfo, clock_gettime, mmap_anonymous (sys.rs / futex.rs); open_by_path, submit_bio, capacity, logical_block_size (blkdev.rs); every codec (compress.rs); every RCU entry point (shim_bindings.rs); stack walking (stacktrace.rs, save_tsk; symbol names are printed as addresses); answering a prompt (prompt.rs: `detect()` is `None`, "no console prompt on Windows yet"); keyring (never finds a key). Not stubs: `gettid` is a per-thread counter (no Win32 call yet), `issue_discard` and `invalidate` do nothing as on Linux userspace.

**What ran.** Native Linux `cargo check -p bcachefs-kernel`: ok. `cargo test --target x86_64-pc-windows-gnu -p bcachefs-kernel --no-run`: linked a 190 MB debug .exe (about 50 s). Under Wine 10 (`wine <exe> --test-threads=1 --skip no_torn_reads`, 17 s): 131 passed, 2 failed (`os::bio::iter::tests::{ranges_and_chunks,remapping_ends_with_its_borrow}`, panic `windows_user: call_rcu is not implemented`), 134 tests listed, 1 skipped by me (`locking::seqlock::tests::no_torn_reads`: 400k seqlock writes, still running after 7 CPU-minutes under Wine in a debug build; killed). Before `gettid` was a counter, 5 failed (3 on `gettid`). Wine proves the Rust compiles and links and that the pure-logic tests of the engine pass on Windows' std; it proves nothing about devices, WinFsp, or the CLI. The `bcachefs` binary was not built for Windows, so no `--version` ran. Linux oracle: pure upstream 11c35f7 built in a git worktree, `/var/tmp/bcw/oracle-target/release/bcachefs`, `version` prints 1.39.7, sha256 be8338174357e921160ba927b5d6b3e2027a28118d3027f9941f6055c9e99e36; `format --force` of a 256 MiB scratch image in /var/tmp/bcw/images and `show-super` work (version inline_data_csum 1.40). No image committed.

**Session data for recalibration.** G1 estimate was 8-25 h; actual ~20 min agent wall-clock (06:25-06:45 UTC, corrected 2026-12-06 from "about 1 h"; an earlier ~15 min figure for the layout step does not fit that window and is withdrawn), of which ~17 min the cross-build iterations (each `cargo check` of bcachefs-kernel 35-55 s; 7 iterations), and the rest docs. What took long: the first Wine run (7 min lost to the stress test), the oracle release build (1 m 38 s, background). What was cheap: the engine is far more portable than feared (rustix and libc are the whole story); `fs/` needed five one-line cfg fixes and no logic change. The estimates for G2-G4 are not revised: the skeleton says where the work is, not how long the Win32 bindings, the RCU and the I/O backend take.
- 2026-12-06: CI green after phase 0 push: upstream-lockfile audit ignores RUSTSEC-2026-0385/0486 (documented, G17), own lockfile strict; port-native skips 2 upstream backtrace tests (overflow at stacktrace.rs:182, reproduced on pure 11c35f7); port-wine uses `wine` + fresh prefix, exact skip of 2 call_rcu stub tests and no_torn_reads (local: 131 pass, exit 0); msvc apply step under bash with autocrlf off (strict, untested on Windows); Build bcachefs.exe step continue-on-error (G1/G5). TOOL-11 done; spike time corrected to ~20 min. Open: msvc on the real runner, earlier NEED_MANAGER questions.
