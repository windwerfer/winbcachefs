# Quality review of the port

Step E of slice 3b, 2026-12-06. A read-only review: no code was changed for it. It judges style,
maintainability and elegance by what Kent Overstreet would take upstream (small, readable,
idiomatic to the code around it, no needless abstraction, clear errors and safety arguments), under
[code-quality](../contracts/code-quality.md). It reviews the series at the current pin, fresh-apply tree
`0b40ed3d`, after the shortcut-audit fixes (484760f). Line numbers refer to the applied clone
`bcachefs-tools/`. The upstream-facing part (patch 0001, and the `windows_user` files that change
or replace upstream behaviour) was read most closely. Our tooling has its own register
([shortcut-audit](shortcut-audit.md)) and appears here only where it affects the port's quality.

## Verdict

The engine-side work is small and disciplined. Patch 0001 is 19 upstream files of mostly
`cfg` gates and one `sys` shim. The `windows_user` files are short and match linux_user's
idiom (`@param` prose, `/* */` in bodies, loud stubs). Each workaround that is not obvious has its
reason in a module header or a commit message. Upstream would not take the series as it is:

- The Cargo patch leaves broken comments in `fs/Cargo.toml`.
- The series has one patch that a later patch undoes.
- Two `Path` ↔ bytes conversions are lossy and one is hard to read.
- Project words ("phase 3") appear in upstream-bound code.

None of this is design-level. About a day's work makes the series presentable, apart from the
two decisions it needs (D1 and D2 in the audit).

## Status (2026-12-07, phase 1 polish)

| Id | State | Commit |
|---|---|---|
| H1 | fixed: each Cargo comment moves with its dependency; linux-keyutils stays optional behind `std` as upstream has it | 6d3ab9f |
| H2, M6 | fixed: the counter `gettid` folded into the futex patch; messages rewrapped; nine patches | 6d3ab9f |
| H3 | fixed, lossless rather than an error: `path_to_cstr()` takes `as_encoded_bytes()` (Unix: the same bytes, upstream's two lines become one, no `cfg`; Windows: WTF-8), and `os/windows_user/path.rs` turns WTF-8 back into the same path for `read_file()` and blkdev's open; non-WTF-8 bytes are `EINVAL`. Lossless costs no wider upstream edit than the error would have, so it is taken | fac09bf |
| M1 | fixed in blkdev.rs's header, its raw-device message and patch messages; keyring.rs's "until one is chosen" states the behaviour and stays | 6c2e2b3 |
| M3, M4 | fixed: `os/windows_user/win32.rs` (audit D1), frequency read once; `GetTickCount64()` for the coarse clock not taken (it would change the clock's resolution, not only its cost) | 6c2e2b3 |
| M7 | fixed: also `libc` (fs and futex) was unused on Windows; the Windows build has no unused-dependency warning | 6d3ab9f, 6c2e2b3 |
| M8 | fixed: `read_at()` returns `io::Result<()>` with `UnexpectedEof` | 6c2e2b3 |
| L1, L2, L3, L5, L6, L10 | fixed as suggested (L10: only the ZSTD codes `fs/errcode.rs` names and `compress.rs` returns are kept) | 6c2e2b3 |
| M2 | open: audit D2, needs the manager (decisions.md 2026-12-07) | |
| M5, L4, L7, L8, L9, L11 | open, as judged above (no change needed now, or only on a measurement) | |

## High

| # | Where | What | Why it matters | Suggested fix |
|---|---|---|---|---|
| H1 | `fs/Cargo.toml:64-67,71,89-90` (patch 0010) | Moving `rustix`, `io-uring` and `linux-keyutils` under `[target.'cfg(not(windows))']` left their comments behind. Lines 64-67 describe rustix above `libc`. Line 71 ("os/linux_user/blkdev.rs's IO.") now sits above `backtrace`. Lines 89-90 describe a keyring dependency that is gone, followed by a blank line | It is the first hunk a reviewer reads in the dependency patch, and the file now misdescribes itself. Upstream's Cargo.toml comments are deliberate (one per dependency) | Move each comment with its dependency into the target tables. Drop the old keyring comment, or move it above `linux-keyutils` |
| H2 | patches 0003 and 0005 | 0003 ("a thread's id from a counter until GetCurrentThreadId is bound") has no body, and 0005 replaces it with `GetCurrentThreadId()` | A patch that a later patch undoes is noise to review and to bisect. Upstream reviewers read series patch by patch | Fold 0003 into 0005 (fixup and autosquash in the clone, re-export), so the skeleton's `gettid` goes straight to the real one |
| H3 | `fs/mod.rs:427-431`, `os/linux_kernel/file.rs:393-396` (patch 0001) | On Windows, `path_to_cstr` and `read_file` go `Path` → `to_string_lossy` → bytes. A path with unpaired UTF-16 surrogates silently becomes a different path (U+FFFD). `file.rs:394` is a 131-column fully qualified `<OsStr as OsStrExt>::from_bytes(..).to_owned()`, which also adds an allocation on Linux that upstream did not have | A silent wrong path is the kind of shortcut the contract forbids, and the Linux line is now harder to read than upstream's two lines | On Windows, fail with an error instead of substituting: `p.to_str()` → `EINVAL`, as `blkdev.rs:56` already does for the `CStr` side. On Linux, keep upstream's `use std::os::unix::ffi::OsStrExt;` under `#[cfg(not(windows))]` and leave its two lines as they were |

## Medium

| # | Where | What | Why | Suggested fix |
|---|---|---|---|---|
| M1 | `os/windows_user/blkdev.rs:6-7`, also commit messages of 0006 | "phase 5 adds one", "refused until phase 3" | Upstream does not know our roadmap. Comments should state the behaviour and the reason, not our plan | "No write path: a write bio fails." "A raw device (`\\.\…`) is refused: only image files are read." |
| M2 | `os/windows_user/prompt.rs` | Copies `fs_name`, `Given` and `without_line_ending` from `fs/util/prompt/userspace.rs` (audit D2) | Copy-paste of upstream; it drifts when upstream changes those | Move the OS-independent items up into `fs/util/prompt.rs` (better-design exception, needs a decision) |
| M3 | `os/windows_user/futex.rs` and `sys.rs:10-46,134-147` | `WaitOnAddress`/`WakeByAddress*` and the QPC conversion are written twice (audit D1) | Two places to fix one Win32 subtlety (timeout rounding, `ERROR_TIMEOUT`) | Have `futex` export a `cfg(windows)` `sys` module that `sys.rs` reuses, or accept the split and say why in `sys.rs`'s header: Linux has the same split through rustix |
| M4 | `os/windows_user/sys.rs:134-147`, `futex.rs:27-34` | `QueryPerformanceFrequency()` is called on every clock read and every `jiffies()`. `MonotonicCoarse` uses the precise counter | The frequency is fixed at boot. "Coarse" exists upstream to be cheap. Not a bug, but a reviewer will ask | Read the frequency once (`OnceLock`/`static`). Consider `GetTickCount64()` for the coarse clock and jiffies, which is what coarse means |
| M5 | `os/windows_user/compress.rs:12-19` | Every decompression allocates and copies twice (input out of the volatile buffer, output in) | The reason is stated in the header (volatile buffers). Still, it costs two allocations of up to an extent each per read | Fine for the read-only phase. Note it in performance.md as a known cost; reuse a per-thread scratch buffer if a measurement ever shows it |
| M6 | patch 0005 message | One paragraph is mis-wrapped ("gettid. Win32 errors map to errnos in / one function, … percpu_tests.rs measures the") | Upstream's AGENTS.md asks for a clean commit shape | Rewrap the message when H2 folds 0003 into it |
| M7 | Windows build of `bcachefs-kernel` | Cargo warns "unused dependency `backtrace`, `log`, `owo-colors`" (manifest lint) | The Windows build is not warning-clean. Upstream will see this as soon as it builds Windows | Check whether the Linux build warns the same. If only Windows does, move these under `cfg(not(windows))` in patch 0010 or find the Windows code path that should use them |
| M8 | `os/windows_user/blkdev.rs:165-179` | `read_bio` matches on a `(Result, len)` tuple built inside `with_mapped`. `read_at`'s `Err(None)` is an EOF marker | Hard to read compared with linux_user's synchronous path | `read_at` returns `io::Result<()>` with `ErrorKind::UnexpectedEof` for a short read. `read_bio` prints only when the kind is not EOF |

## Low

| # | Where | What | Suggested fix |
|---|---|---|---|
| L1 | `fs/util/mod.rs:23-24` | `#[cfg(not(kernel))]` and `#[cfg(not(windows))]` are stacked, while every other edit uses `all(...)` | `#[cfg(all(not(kernel), not(windows)))]` |
| L2 | `os/linux_user/percpu.rs:312` | "chunk mmap failed" is now printed on Windows too, where it is VirtualAlloc | "chunk reserve failed" |
| L3 | `os/linux_user/percpu.rs:353` | "Every chunk: a new one is published under the lock we hold" is hard to parse | "Commit in every thread's chunk: chunks are published under this lock, so none is missed" |
| L4 | `os/linux_user/mod.rs:3-31` | The `sys` block mixes a `//` header with `/* */` comments inside | Fine by upstream's habits (headers `//`, bodies `/* */`). Leave it |
| L5 | `os/linux_user/shim/build.rs:28-37` | The Windows branch reads `CARGO_MANIFEST_DIR` itself, and upstream reads it again a few lines below as `top_dir` | Read it once, above the branch, and use it in both |
| L6 | `os/windows_user/mod.rs:82-94` | The module list stops being alphabetical after `workqueue` (the tests, then `ops`, `tracepoint`, `unicode`, `vfs_inode`) | Sort it, with the `cfg(test)` modules last |
| L7 | `os/windows_user/sys.rs:103-110` | `sysinfo()` panics if `GlobalMemoryStatusEx()` fails | It cannot fail with a correct `dwLength`. Acceptable, but rustix's is infallible, so say "cannot fail" or return zeros |
| L8 | `os/windows_user/urcu.rs:57-67` (`Drop for Local`) | A thread that exits while `READERS` is contended leaves its `Reader` in the list forever (`snap` = 0, so it is harmless but grows) | Prune readers whose `Arc::strong_count` is 1 at the next `synchronize_rcu()` |
| L9 | `os/windows_user/compress.rs:83-86` | The lz4 match copy goes byte by byte even when the source and target do not overlap | `copy_within` when `offset >= len`. Only if a profile shows it |
| L10 | `os/windows_user/shim_bindings.rs:42-83` | Every ZSTD error code is listed, though only the ones `fs/data/compress.rs` maps are needed | Keep only the codes `fs/` names, so the list says what is used |
| L11 | `os/windows_user/blkdev.rs:43-45` | `is_raw_device` checks three prefixes. A `\\?\Volume{…}` path falls through to the `is_file()` check | The backstop is correct. Name the backstop in the doc comment so nobody "fixes" the prefix list |

## What is good and should stay

- Patch 0001's `sys` shim: six one-line `use` changes in linux_user instead of six copied
  files. Linux behaviour is identical (`reserve` is the old mmap, `commit` a no-op).
- `os/windows_user/process.rs` and `module.rs`: short headers that explain a real Windows
  difference (ExitProcess and thread-local destructors; `.CRT$XCU` for `.init_array`), the kind
  of comment the contract wants.
- `compress.rs`: the lz4 decoder stops at its target as `LZ4_decompress_safe_partial` does, with
  checked arithmetic throughout. ruzstd's window is capped against hostile images.
- `blkdev.rs` refuses writes at open and per bio, so a read-only claim does not rest on one check.
- `sys::errno()` is the one Win32 → errno mapping, as the os-backend contract asks.

## Order of work

Do H1-H3 first: they are each small and they are what a first reader of the series sees. Then
M1, M6 (with H2), M7 and M8. M2 and M3 wait for the manager's decision on widening the upstream
edit (better-design exception).
