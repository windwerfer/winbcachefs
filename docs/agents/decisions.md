# Decisions

Dated, append-only. New entries are appended at the bottom, oldest first. The entries
from the top down to the last 2026-12-05 entry were written newest first and keep that
order; from "the mount layer uses WinFsp" (2026-12-07) on, the file reads oldest first. Do not reopen an
entry without a new one that supersedes it. Agents may *propose* a decision; only the owner (Thomas) or the
manager recording the owner's answer may add an entry here.

Entries below were proposed in the 2026-12-05 research session and
adopted by Thomas the same day.

## 2026-12-07 (adopted under the phase 1 polish brief): one copy of the Win32 wait and clock calls

Audit D1, quality review M3/M4. The futex crate's port (`os/windows_user/futex.rs`) and
`os/windows_user/sys.rs` both called `WaitOnAddress`/`WakeByAddress*` and read the performance
counter. They live in two crates (futex is below `fs/`, as on Linux, where the same split is
`futex/user.rs`'s syscalls and rustix's), so the brief's candidate fix was a `pub mod sys` exported
from `futex/lib.rs`, one more upstream line and a public API on an upstream crate for Windows' sake.
Taken instead: `os/windows_user/win32.rs`, compiled into both crates by `#[path]` (the port's
existing reuse mechanism), with `wait`, `wake` and `monotonic`.

- Cost upstream: none; the better-design exception was not needed. Each crate carries its own
  copy of the compiled code (a few functions), which is what two crates calling Win32 means anyway.
- Why better: one place for the timeout clamp, the `GetLastError()` read and the counter scaling;
  the counter's frequency is read once (M4).
- D2 (`prompt.rs`'s copies of `fs_name`, `Given`, `without_line_ending`) stays open: moving them
  into `fs/util/prompt.rs` is about 30 upstream lines moved across two files, and `prompt.rs` is
  also built for the kernel, so the move needs new `cfg(not(kernel))` gates there. Not "slightly
  larger"; left for the manager (docs/agents/shortcut-audit.md).

## 2026-12-06 (adopted): an output limit for cat and export, sparse export

Review finding 14. `cat` and `export` refuse to write more than an output limit, counted in logical
bytes (holes included), checked before anything is written: `export` sums every file of the plan.
Default 64 GiB: above any test image and most single exports from a removable disk, below the free
space of a typical system disk; `--max-output BYTES` and `--no-limit` raise it. The refusal is
exit code 8 (`Class::TooBig`), stable like the others. `export` skips zero blocks (4 KiB) and sets
the length at the end, so holes stay holes on Linux. On Windows the same code writes correct but
allocated files: NTFS makes a file sparse only through `FSCTL_SET_SPARSE` (`DeviceIoControl`), FFI
that our crates, being `unsafe`-free (AGENTS.md 1.9), do not do. Open in G7 until a safe binding
or the owner's leave for one FFI call in the front end.

## 2026-12-06 (adopted): doc bookkeeping cut

Review finding 9 (brief phase1-slice3, item 7). Revision tables are dropped from every progress
document except the contracts (and this file's dated entries); a status line stays on each. The
ROADMAP stage-gate table is generated from `scorecard/stage-gates.toml` by `cargo xtask roadmap`
(checked by `cargo xtask verify`). Bookkeeping per session is capped at one HANDOFF section and one
devlog entry. Partly supersedes "progress-documents standard" (2026-12-05) below.

## 2026-12-06 (adopted): the `sys` shim replaces the copied linux_user modules

A better-design exception under the code-quality contract (rule 2). `os/windows_user` carried
copies of six linux_user modules (`kernel`, `percpu`, `sched`, `shrinker`, `spinlock`,
`workqueue`, about 2,050 lines) that differed only in their rustix imports, kept honest by a drift
check. Instead, patch 0001 now edits those six upstream files to name their OS calls through
`super::sys` (one import line each, two `gettid()` calls), adds an inline `mod sys` of rustix
re-exports and a `gettid()` to `os/linux_user/mod.rs` (13 lines), and gives `workqueue.rs`'s
`mod queues` a `#[path]` (a file reused by path resolves its submodules from its own directory).
`os/windows_user/sys.rs` provides the same names; windows_user reuses the six files by `#[path]`.

- Cost upstream: about 23 added and 9 changed lines in seven existing files; Linux builds and
  behaviour unchanged (the shim is re-exports).
- Why better: no copy to fall behind upstream, so an upstream fix reaches Windows on the next
  rebase; a new rustix call in a reused file breaks the windows-gnu build (and the nightly canary)
  instead of silently diverging; the OS boundary of these modules is one visible list.
- The inline module rather than a new `os/linux_user/sys.rs` keeps patch 0001 "edits to existing
  files only" (the three-kind series of slice 3) and keeps the whole shim in one hunk.
- The drift check (`cargo xtask drift`, row TOOL-12) is removed: nothing is left to drift.
- Same day, same reasoning: percpu's chunk mmap goes through `sys::mm::reserve()` and the arena's
  growth through `sys::mm::commit()` (13 more lines in the inline module, about 10 in percpu.rs).
  On Linux they are the NORESERVE mmap it was and a no-op; on Windows a reservation and a commit of
  what is used. The alternative, a vectored exception handler committing pages on first touch,
  needs no upstream edit but hides a page-fault handler behind every percpu access; the explicit
  commit under the allocator's lock is the design upstream can read.

## 2026-12-06 (adopted): the code-quality contract

The owner's direction of 2026-12-06 (brief prompts/phase1-slice3b.md), recorded by the session:
"We prefer good code, no shortcuts. Upstream (Kent Overstreet) is an experienced low-level
programmer and will reject sloppy work. Keep the upstream diff minimal and easy to maintain as a
fork. But when a slightly larger upstream change gives a clearly better design that is easy to
watch, take the better design. Rewriting something beats keeping messy code."

1. [docs/contracts/code-quality.md](../contracts/code-quality.md) (frozen) turns it into rules:
   what a shortcut is, the comment rule, and how the minimal-diff rule is weighed against a better
   design.
2. Each better-design exception to the minimal upstream diff gets its own dated entry here, saying
   what it adds upstream and why it is better than the smaller edit.
3. The comment rule covers our own code and the files the series adds, never upstream files.
   Rationale removed from code comments moves to this file or the topic document in docs/agents.
4. It supersedes the narrower 1. of the 2026-12-06 entry below only where a better-design
   exception is recorded; "small and cfg-only" stays the default.

## 2026-12-06 (adopted): upstream diff, compression and RCU route, CLI shape

Thomas's answers to the three phase 0 questions (HANDOFF 2026-12-06), recorded by the manager.

1. **Upstream diff.** The spike's 12-file diff (+57/-20: the hook, the Cargo tables and the
   `cfg(windows)` fixes listed in docs/gaps.md G1) is accepted as is. Further edits outside
   `os/windows_user` are allowed only if they are small and cfg-only, and each is listed in G1 and
   here. Anything bigger is a `NEED_MANAGER` question.
2. **Compression and RCU.** Pure-Rust *decompressors* for lz4, zlib (deflate) and zstd, and a small
   Rust RCU of our own. A new crate is allowed when its licence is permissive (MIT, Apache-2.0,
   BSD, Zlib, ISC or similar) and it is maintained (a release within about the last 18 months, no
   unmaintained advisory); each is checked with `cargo deny` and listed below with name, version,
   licence, last release and reason. A copyleft licence, a build script that downloads, C code built
   with a compiler we do not have, or `unsafe`-heavy code from an unknown author is a `NEED_MANAGER`
   question and the crate is not added. Compression itself stays a loud stub until phase 5.
3. **CLI.** A small front end of our own in this repository (a workspace crate under `crates/`)
   with `show-super`, `list`, `cat` and `export` over `fs/`; upstream `src/` stays untouched. It
   builds for `x86_64-pc-windows-gnu` and for Linux (development convenience).

Crates added under this decision (updated in the commit that adds each):

| Crate | Version | Licence | Last release | Where | Why |
|---|---|---|---|---|---|
| `windows-sys` | 0.61.2 | MIT OR Apache-2.0 | already in upstream's `Cargo.lock` (pulled in by `anstyle-wincon`, `errno` and others); newest 0.61.x | `fs/`, `futex/` (`cfg(windows)` only) | Microsoft's raw Win32 bindings: `WaitOnAddress`/`WakeByAddress*` (futex), `QueryPerformanceCounter` (clock, jiffies), `GlobalMemoryStatusEx` (sysinfo), `VirtualAlloc` (percpu chunks), `GetCurrentThreadId` (gettid), `GetLastError`. No build script; `raw-dylib` imports through `windows-link`, so nothing to link against |
| `miniz_oxide` | 0.9.1 | MIT OR Zlib OR Apache-2.0 | newest on crates.io per `cargo info` on 2026-12-06; its date could not be read without a web tool (0.8.9 is already in upstream's lock) | `fs/` (`cfg(windows)`), `default-features = false` | raw-deflate and zlib inflate for `compress.rs`; `#![forbid(unsafe_code)]`, no build script, one dependency (`adler2`, 0BSD OR MIT OR Apache-2.0, already in upstream's lock) |
| `ruzstd` | 0.9.1 | MIT | newest on crates.io per `cargo info` on 2026-12-06; date not readable offline | `fs/` (`cfg(windows)`) | zstd frame decoder for `compress.rs`, window capped at 8 MiB; no build script; `unsafe` confined to its ring buffer (about 15 sites); widely used (by `zip` and `object`); one dependency (`twox-hash`, MIT, already in upstream's lock) |

The lz4 decompressor is not a crate: `lz4_flex` (MIT) decodes only a whole block, while upstream
relies on `LZ4_decompress_safe_partial()` stopping at the target size, because an extent's sector
padding follows the block. A 40-line safe decoder in `os/windows_user/compress.rs` does that. All
four checked: `cargo deny check` on the front end's graph (all targets) passes with its
`crates/bcw/deny.toml`; `cargo audit` on both lockfiles passes with the two upstream ignores of G17.
Release dates: the manager is asked to confirm both are within 18 months (answered: see 2026-12-19).

## 2026-12-05 (adopted): Claude Code does the programming; the manager pushes to main

Claude Code writes the code in headless sessions (see
`docs/agents/claude-loop.md`) and may commit locally with the identity in
AGENTS.md. The manager pushes over HTTPS with
`env -u GITHUB_TOKEN git push origin HEAD:main`. Thomas decided: push
straight to `main`, no pull requests. No force-push, no rewritten pushed
history, no tags or releases from an agent session. Repository:
https://github.com/windwerfer/winbcachefs.

## 2026-12-05 (adopted): image files until phase 2

Phases 0–1 use disposable `*.img` files only. A real USB / SSD and the
devcontainer udev rule wait for a read-only WinFsp mount on a dedicated
scratch drive, on Thomas's machine, with an explicit go-ahead.

## 2026-12-05 (adopted): GPL-2.0, no clean-room

The project is derived from bcachefs-tools and is GPL-2.0 (not
or-later, matching upstream SPDX). Reading upstream is required.
Another project's clean-room rule does not apply here.

## 2026-12-05 (adopted): userspace port, not a kernel driver

The Windows work is a userspace OS port (`os/windows_user`) plus, in
phase 2, a FUSE-style mount (WinFsp or a licence-compatible
equivalent). No IFS/kernel driver, no Disk Management integration as a
goal.

## 2026-12-05 (superseded below): two-tree layout, bcachefs-tools fork branch for port code

Control plane in this repo (winbcachefs). Port code on a `windows-user`
branch of a bcachefs-tools fork (submodule or sibling clone at
`bcachefs-tools/`). The upstream hook is a `cfg` path in `fs/mod.rs`
plus target-specific Cargo deps. See `LAYOUT.md`.

## 2026-12-05 (adopted): read-only first; write support later and experimental

Write support is out of scope until the read-only image reader and a
read-only mount are useful. When it starts, it is experimental and only
on scratch images or owner-named scratch devices.

## 2026-12-05 (adopted): Wine for phase 1, real Windows VM for phase 2

`cargo test --target x86_64-pc-windows-gnu` may run through Wine on this
box. WinFsp is a Windows kernel driver; Wine cannot host it. Phase 2
needs a headless Windows VM (QEMU + KVM, SSH, disk or image passed
through) on a machine with enough disk.

## 2026-12-05 (adopted): WinFsp licence must be checked before phase 2

WinFsp is commonly GPLv3-licensed, and this tree is GPL-2.0-only.
Linking them may be incompatible. Before writing a mount layer, confirm
the licence (or use a Windows-native API such as ProjFS / Cloud Filter,
or a process boundary). If unclear, `NEED_MANAGER`.

## 2026-12-05 (adopted): commit identity and no AI attribution

Author: `Thomas Grok Bot Barth <windwerfer@gmail.com>`. No
`Co-Authored-By` AI trailers, no "Generated with" lines.
`.claude/settings.json` sets `includeCoAuthoredBy: false` and empty
attribution strings.

## 2026-12-05 (adopted): progress-documents standard, taken from another project

On the owner's request after a study of another project: `ROADMAP.md`, `docs/gaps.md`, `docs/parity.md`,
`docs/architecture.md`, `docs/performance.md`, `docs/hardening.md` and `docs/contracts/*` carry a
dated status line and a revision history, checked by `cargo xtask verify`. Reason: a project worked
by many fresh sessions needs documents whose staleness is visible and whose gaps are ranked, or each
session re-derives the plan.

## 2026-12-05 (adopted): statuses live only in the generated scorecard

Row statuses are kept in `scorecard/*.toml`; `docs/scorecard.md` is generated and CI checks it is
current. Hand-written documents link row ids and never copy a status. A `done` row names its
evidence. Reason: another project's parity documents and its scorecard disagreed in places; one source
cannot.

## 2026-12-05 (adopted): no invented numbers; estimates are labelled

Performance figures need a recorded method (`docs/performance.md`). An unmeasurable scenario is
`not measurable yet`. Hour estimates are agent wall-clock hours, labelled uncalibrated until phase 0
supplies real session data.

## 2026-12-05 (adopted): two oracles, corpus outside the repository, floors only rise

The Linux build of the same engine and a seeded generator are the oracles
(`docs/contracts/test-images.md`). Images live in a separate corpus repository pinned by commit with
a sha256 manifest, never here. Corpus floors never go down.

## 2026-12-05 (adopted): phases renumbered 0-5

0 spike, 1 image reader (Wine), 2 read-only mount (Windows VM), 3 real devices and hard features,
4 upstream (#983), 5 write support. Earlier text listed upstream as phase 3 and write as phase 4;
real-device and encryption work now has its own phase.

## 2026-12-05 (adopted): contracts and coding style

Contracts (`docs/contracts/`) change only with a decision entry. Style: upstream-bound code follows
upstream; our own code follows the workspace lints (AGENTS.md §9). Stubs in the OS port fail loudly.

## 2026-12-05 (adopted): the port is a patch series in this repository, not a fork

On the owner's decision (via the manager): the port stays a patch series inside winbcachefs, applied
on top of a pinned upstream `koverstreet/bcachefs-tools` commit (today `11c35f7`, recorded in
`UPSTREAM`). `bcachefs-tools/` stays a gitignored clone of upstream; patches are exported with
`git format-patch` into `patches/` and are the tracked source of truth. No fork and no submodule for
now. This supersedes "two-tree layout, bcachefs-tools fork branch for port code" and the fork and
submodule sections of `docs/agents/layout.md`. Reason: it is the cheapest shape to start with and it
converts to a fork or an upstream PR series later without loss. Revisit when the patch series gets
hard to rebase, or when we offer it upstream (phase 4).


## 2026-12-07 (adopted): the mount layer uses WinFsp under its FLOSS exception

On the owner's decision: phase 2 mounts through WinFsp (`winfsp-x64.dll`, linked dynamically) under
the FLOSS exception in WinFsp's `License.txt` (v2.2, blob `372164f9`), which GPL-2.0-only satisfies
(`docs/winfsp-licence.md`). Conditions we keep: the notice "WinFsp - Windows File System Proxy,
Copyright (C) Bill Zissimopoulos" and a link to the WinFsp repository in the UI and in user-facing
documentation; the unmodified WinFsp installer with `License.txt` next to it; nothing proprietary
linked or shipped with it. We write our own FFI in a front-end crate and do not use the `winfsp` or
`winfsp-sys` crates (GPL-3.0, no exception). The owner considers the exception sufficient and asks no
written confirmation from the author. A WinFsp replacement of our own (a signed kernel driver) is out
of scope unless WinFsp stops being maintained.

## 2026-12-13 (adopted): a weekly usage cap

On the owner's decision (via the manager): the session launcher keeps a weekly usage cap. The numbers were removed on
2026-12-22 on the owner's instruction (last entry of that date).

## 2026-12-13 (adopted): real-device tests on the dedicated test partitions

On the owner's explicit approval (Thomas, 2026-12-13): real-device tests may run on the dedicated,
whitelisted test partitions only (`/dev/bcachefs-test2`, `-test3`, `-test4`, partitions of a 256 GB SD card
in a USB reader on his host, passed into the dev container; the reader does not pass discard). Destructive
I/O on those partitions is allowed (format, fill with test content, wipe); nothing else is. The
partitions are taken only from `.devcontainer/testdrive.sh path [N]`, never from a hand-typed
`/dev/sdX`, and only through `scripts/realdev.sh`, which refuses any other device. Our reader stays
read-only (SAFE-1) and every real-device read run records device write counters and hashes before
and after. The VM folder `/vm`, the host disks and every other device stay out of bounds. Reason: the
first real-device evidence for phase 3, with a Linux oracle and a read-only Windows reader, before a
real USB SSD is used next week. AGENTS.md section 1.1 names this exception.

## 2026-12-13 (adopted): a device's size is where its reads end, until raw devices come

Measured with a small read-only Windows program under Wine 10.0 on a whitelisted partition
(`Z:\dev\bcachefs-test4`) and on an image file. Wine opens a Linux block device as an ordinary disk
file; `ReadFile` works at any offset and length, aligned or not, and stops exactly at the last byte
(`ERROR_HANDLE_EOF` from there on). But `GetFileInformationByHandle` fails with
`ERROR_INVALID_PARAMETER`, `GetFileSizeEx` and a seek to the end say 0, and
`IOCTL_DISK_GET_LENGTH_INFO` and the geometry ioctls fail with `ERROR_NOT_SUPPORTED`. So
`os/windows_user/blkdev.rs` takes a file's size from its metadata as before, and when there is no file
information finds the last readable sector by doubling and bisection (about 50 reads of 512 bytes);
nothing readable is `ENOTBLK`. The logical block size stays 512: these reads are buffered, so the
device's own sector size does not constrain them. This is no raw-device support: `\\.\` paths stay
refused, and on real Windows `IOCTL_DISK_GET_LENGTH_INFO` and sector-aligned reads take this function's
place (G4). Cost upstream: none, the change is inside the series' own `blkdev.rs`.

## 2026-12-13 (adopted): `scripts/realdev.sh` hands out device paths, nothing else does

Test partitions are named by number. `scripts/realdev.sh` turns a number into a path through
`.devcontainer/testdrive.sh` and refuses it unless it is listed there, is named `/dev/bcachefs-testN`, is
the node itself and not a symlink, is a block device, and is a partition on USB (a node keeps its
number when the card is pulled, and another disk may then answer to it). The runner
(`scripts/corpus/realdev.py`) accepts no path: it asks `realdev.sh path N`, so the guard also holds
when it is started directly. The case rows live in `corpus.py` beside the image rows and share its
comparisons.

## 2026-12-13 (adopted under the G11 brief): unlocking on Windows asks each time and keeps nothing

What upstream does at the pin: `request_key()` (`fs/data/checksum.rs`) looks in the kernel keyring, then
asks for the passphrase through `fs/util/prompt`: a terminal with echo off, asked again after a wrong
one; a pipe or file on stdin, one line, one go; stdin on `/dev/null`, systemd's agents or nobody. The
only file option of a command that reads a filesystem is `mount --passphrase-file`; there is no
environment variable. `bcachefs unlock` fills the keyring ahead of time.

1. **Prompt.** `os/windows_user/prompt.rs` does the same without the agents. Reading stays std's (it calls
   `ReadConsoleW` and gives UTF-8, so a passphrase has the bytes it has on Linux); the port adds only the
   console mode and `GetFileType`. As upstream's, the line passes through std's stdin buffer, which
   nobody wipes; every buffer of ours is `Zeroizing`.
2. **No keyring.** `keyring.rs` never finds a key, which is how fs/ comes to ask. A per-process store
   would have no reader: a process opens its filesystem once, and the key is then the filesystem's.
   Credential Manager or DPAPI would keep a secret on disk for convenience alone. So each `bcw` asks
   again; a mount (phase 2) asks once. Supersedes "in-process key store" in the os-backend contract.
3. **`bcw --passphrase-file FILE`** mirrors mount's, and is the way for scripts on Windows, where shells
   re-encode what they pipe. `bcw` derives the key itself and hands it to the open, as mount does.
4. **scrypt's cost is bounded in `bcw`** (1 GiB, 32 times upstream's work): the superblock gives the
   parameters, upstream only refuses N of 2^64 and up, and an allocation that fails aborts. The bound
   belongs in `derive_passphrase()`; an upstream issue candidate, not raised (AGENTS.md 7).

Cost upstream: none. The series gains one patch of its own files and a `windows-sys` feature.

## 2026-12-13 (adopted under the G11 brief): locked test filesystems are filled first, then locked

Upstream's `format --encrypted` with a passphrase leaves `--source` out (`cfg.initialize = false`). The
corpus formats with `--encrypted --no_passphrase --source`, then the oracle's `set-passphrase` on the
unmounted image or partition puts the key under a passphrase, given on stdin. Only the superblock changes:
data and metadata are already encrypted with the same key. Both steps are the pure oracle's, so no
writer of our own is involved. The passphrase is a constant in `scripts/corpus/corpus.py`; it protects
a generated tree.

## 2026-12-13 (adopted): the cleanup plan, agreed by the manager for the owner

The plan is [cleanup-plan.md](cleanup-plan.md). Its nine owner decisions:

1. Percpu's destructor takes no lock (about 12 lines in upstream's `percpu.rs`): yes, session B.
2. loom as a test-only dependency of a crate of ours: yes, session B.
3. Patch 0001 is split into three: yes, session B.
4. D2 stays as it is, watched by a list of followed upstream files: yes.
5. The document move (point 8): yes, session D. `docs/agents/prior-art.md` is deleted,
   `scripts/run-gated.sh` may be edited, hour estimates leave `docs/gaps.md` as well as the ROADMAP.
   **Append-only history files** (this one, `log/devlog.md`, `HANDOFF.md`, `prompts/*.md`): only the
   names of the owner's other projects, and paths that only point at one, are replaced with a neutral
   word. Nothing else in an old entry changes.
6. The project is **read-only; write support is not planned**. Supersedes "read-only first; write
   support later and experimental" (2026-12-05). Documents give it no phase, gate or time.
7. The README says how AI is used: the owner "reviews the results and the plans, but not every line
   of code".
8. **Identity and roles.** Agents commit as `Thomas Barth <windwerfer@gmail.com>`; the owner's commits
   by hand may be `windwerfer <windwerfer@gmail.com>`. `Thomas Grok Bot Barth <windwerfer@gmail.com>`
   stays valid for the history that has it, not for new commits. Supersedes the author line of "commit
   identity and no AI attribution" (2026-12-05); no AI attribution stands. The manager is the owner's
   assistant (Proto): it writes briefs and verifies sessions. Thomas is the owner, and **he pushes**.
   Supersedes "the manager pushes to main" (2026-12-05); straight to `main`, no force-push stand.
9. Nothing is pushed before the identity gate knows the new names.

## 2026-12-13 (adopted): AI work is marked by Assisted-by trailers

13 Dec 2026, owner: all commits authored Thomas Barth; AI work marked only by the two Assisted-by
trailers; history rewritten to match. The trailers, at the end of every commit an agent makes:

```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```

Supersedes "commit identity and no AI attribution" (2026-12-05) and, in point 8 of the cleanup plan's
decisions above, "no AI attribution stands". `Co-Authored-By` AI trailers and "Generated with" lines
stay refused by `cargo xtask verify`; it does not require the new trailers.

## 2026-12-13 (adopted): no destructor of the port takes a lock; percpu's is a better-design exception

Decision 1 of the cleanup plan, done. Windows ends a process by killing the other threads wherever they
are and then running the last thread's thread-local destructors. `Slot::drop` in upstream's `percpu.rs` took
`STATE`'s lock there, and the process hung when a killed thread had held it. The list of free slots is now an
array of flags, `SLOT_FREE`, which the destructor sets and `thread_init()` takes. Our RCU does the
same: a reader's destructor sets `gone`, and whoever next holds the list drops it. `os/windows_user/process.rs`
(`TerminateProcess()`), which every program had to remember to call, is gone; `bcw` leaves by
`std::process::exit()`.

- **Cost upstream:** one patch of its own, `percpu: a thread gives its slot back without the lock`, one
  file, +14/-12. Linux behaves the same, except that the lowest free slot is reused, not the last one freed, and
  that an exiting thread no longer waits for an allocation in progress.
- **Why better:** it removes the cause for every program, test harnesses and fuzz targets included.
- **Proof:** `os/windows_user/exit_tests.rs`: a child process returns from `main` while threads allocate percpu
  memory, read under RCU, come and go; 200 times, 10 s each. Under Wine 10 the tree before hung 99 times of
  200, this one never. Real Windows: not run.

## 2026-12-13 (adopted): the RCU is checked by models; a reader's store is Release; loom is ours alone

Decision 2 of the cleanup plan, done. The grace periods are in `os/windows_user/urcu_core.rs`, a struct without
statics whose atomics and locks come from the including file. `urcu.rs` includes it over std's;
`crates/rcu-model/`, outside upstream's workspace and lockfile, over loom's (MIT, a dev-dependency).

**Models** (loom 0.7, at most 3 preemptions, about 20 s for all nine): one, two and nested sections; a reader that
registers during the grace period; two readers; a reader that exits during it; an orphan; two updaters; a polled
grace period. Each mistake put into the core by hand, and how many models fail:

| Mistake | Models that fail |
|---|---|
| no fence after a reader's store | 8: all but the orphan |
| the updater does not wait for readers | 8: all but the orphan |
| no fences around the count's increment, itself relaxed | 9 |
| the store that ends a section relaxed | 8 |
| `gone` and the store before it relaxed | 8 |
| `gone` never set | 2: exits, registers late |
| orphans not waited for, or no fence after an orphan's count | 1: the orphan |
| two grace periods at once | 1: two updaters |
| `next()` names the running grace period, or `is_done()` relaxed | 1: polled |
| the store that begins a section relaxed | **none** |

- **Found:** an orphan's count (a read section on a thread whose thread-locals are gone) had no fence after it. On
  x86 the locked increment is one; on a weaker machine the updater could miss the reader. It has one now.
- **The store that begins a section is Release.** An updater may see only this store, not the 0 that ended the
  section before. By C++20's rules a relaxed store would then not order that earlier section before the updater;
  loom is more lenient and accepts it (last row). So the choice rests on the rules, not on a test. Free on x86.

**Stress** (`rcu_tests.rs`, ignored, release mode, under Wine on 4 cores of x86). Time until a mistake was noticed, ten runs
each: the updater does not wait, 8 to 18 ms; callbacks run early, 17 to 35 ms; no reader fence, 0.4 to 7.5 s. So it
runs 800 s, more than 100 times the slowest. It covers those three and the length of the reader list; it says nothing
of weaker machines, where more reorderings are possible: that is loom's part.

**Threads that exit:** 10,000 threads beside back-to-back grace periods leave the reader list empty. With the former
`try_lock` in the destructor, 6,319 of them stayed.

## 2026-12-13 (adopted): upstream's files are edited by four patches, not one

Decision 3 of the cleanup plan, done. Patch 0001 is split: `linux_user: name the OS calls in one module`,
`percpu: reserve address space, commit what is used`, and the `cfg` hooks (`Select os/windows_user on Windows`).
Percpu's free slots (entry above) stay a patch of their own between them, as a change of behaviour
should. The first three need nothing of the port and can be judged, or taken, without it. The tree is the
same before and after the split. Rule 2 of the code-quality contract says "the patches that open the
series" instead of "patch 0001"; [layout](layout.md#the-shape-of-the-series) lists them.

## 2026-12-13 (adopted under the cleanup B brief): one agent identity, without a past

The history was rewritten to `Thomas Barth`, and no patch or commit has the agents' former name. Its row in
`xtask/src/hygiene.rs`, the time limit only it had, and their test are gone. Supersedes the sentence in point 8 of the
cleanup plan's decisions that kept it valid.

## 2026-12-14 (adopted): a second, hot-pluggable test drive for speed and TRIM

On the owner's decision (Thomas, 2026-12-14): the Samsung PM981 256 GB (MZVLB256HAHQ) in a JMicron JMS583 USB
enclosure is a whitelisted second test drive, for speed comparisons and TRIM tests. He runs
`.devcontainer/host/install-nvme-testdrive.sh`, which wipes it. Destructive I/O is allowed on its test
partitions only (`/dev/bcw-hot/nvmeN`), taken from `.devcontainer/testdrive.sh path nvme` and through
`scripts/realdev.sh`, which uses them only when they are named. The SD card remains the correctness drive:
its setup, its numbering and what `realdev.sh run` does by default are unchanged. The container must
start without the NVMe drive. Mechanism and open proofs: nvme-testdrive.md. Extends
"real-device tests on the dedicated test partitions" and "`scripts/realdev.sh` hands out device paths"
(both 2026-12-13): a partition is now named by `N` or `nvmeN`.

## 2026-12-14 (done): the names of other projects are gone from the old entries

Point 5 of the cleanup plan's decisions (2026-12-13), finished. In the append-only files (this one,
`log/devlog.md`, `HANDOFF.md`, `prompts/*.md`) the names of the owner's other projects, and paths that only
pointed at one, were replaced by a neutral word, and nothing else in an old entry was changed. The
briefs that asked for the search, `prompts/cleanup-a.md` and `prompts/cleanup-review.md`, keep the list. Old
commits keep the names.

## 2026-12-14 (adopted under the C3 brief): images reach Windows as a bundle with recorded answers

Point 9 of the cleanup plan. The Windows runner cannot make the images (the oracle is Linux-only) and git may not hold
them, so the Linux job `port-corpus` hands them over as an artifact, with what the oracle and bcw on Linux answered:
[test-images](../contracts/test-images.md#the-bundle). One set of comparisons serves both: `corpus.py` asks
"programs", which run or are read from the recording. The results stay out of `scorecard/corpus-results.toml`, whose
counts are Wine's. The Windows jobs do not gate until they have run ([G17](../gaps.md#g17-known-ci-exceptions)).

## 2026-12-16 (adopted, owner): alpha needs a real Windows PC; the second VM is a spare

On the owner's decision (Thomas, 2026-12-16, brief `prompts/r1.md`): a workflow reaches **alpha** only once it
was tested on a real Windows system, a PC and not a VM. The Windows 11 VM is no evidence for alpha or beta, nor is
Wine; they show a row is ready for that test. So the stage gates W1-W8, which pass under Wine and in the VM, are
`partial` until the run on a real PC ([ROADMAP](../../ROADMAP.md#stage-gates)). Supersedes "Alpha = W1-W8 under
Wine against the corpus". `/vm/winvm-msi` (the same install with the pinned OpenSSH, port 2223) stays as a spare
VM ([winvm](winvm.md)).

## 2026-12-16 (adopted, owner): W13 partial; old versions and an unclean image in the self-test; the kit's harness in git

On the owner's decisions (Thomas, 2026-12-16 22:03 CET, brief `prompts/r3.md`):

1. **W13 is `partial`** on the real-PC run of 2026-12-16: bcw.exe read SD-card partitions through a USB SD reader,
   and the hashes taken on Linux afterwards show those reads left the card unchanged
   ([results](../real-windows-results.md)). Only the first and last GiB of each partition were hashed, and only
   512-byte sectors were read, so not `done`.
2. **The kit's self-test also ships `v1.37-empty` and `unclean`** (images and the generator's manifests), so an old
   on-disk version (W1) and an unclean filesystem (W8) are read on a real PC. The self-test still needs no
   administrator and no disk.
3. **The harness that runs `test-real.ps1` on Linux PowerShell, with bcw.exe under Wine, is in git**
   (`scripts/real/harness/`), PowerShell for Linux is pinned (version and sha256) in the dev container, and the
   harness runs in `cargo xtask verify`, which says why when it skips. Its stubs and what stays untested:
   [real-windows-test](../real-windows-test.md), "How the kit is tested here".

## 2026-12-18 (adopted, owner): pin 66f0d49, format unchanged 0.14..1.40

On the owner's decision (Thomas, 2026-12-18 20:42 CET, brief `prompts/targets1.md`): this entry and the update of
the status lines' Target to the new pin are approved. `UPSTREAM` moved from `11c35f7` (2026-12-04) to `66f0d49`
(66f0d4964a367d006e91e6a592eef4785eec3de5, upstream v1.40.2, 2026-12-15) with the merge of `upstream-trial` (session
merge1, 70ed7d9). The supported on-disk range stays **0.14 to 1.40**: `MetadataVersion::MIN` is still
`btree_ptr_sectors_written` and `CURRENT` still `inline_data_csum` at both pins
([upstream-update](upstream-update.md#measured-effort-11c35f7-to-66f0d49), row "Format"), so the
[on-disk-format](../contracts/on-disk-format.md) contract's numbers and milestone table do not change. The status
lines of ROADMAP, architecture, parity, hardening, performance and the contracts say "Target: bcachefs-tools at
66f0d49 (2026-12-15)"; dated records that name 11c35f7 keep it. The pin of the 2026-12-05 entry ("today `11c35f7`")
is the one `UPSTREAM` records.

## 2026-12-19 (adopted, owner): HANDOFF.md is a session baton, not a reference

On the owner's decisions (Thomas, 2026-12-19, on the audit `docs-handoff-audit` of the same day):

1. **`HANDOFF.md` carries only what the next session needs**: state, half-done work, the exact next step,
   `NEED_MANAGER`. Durable decisions go to this file, a session's own choices to [choices.md](choices.md), open
   work and known issues to [gaps](../gaps.md), findings to the topic document in `docs/`. `HANDOFF.md` keeps
   only its newest three `# HANDOFF:` sections; git history is the archive. Supersedes the "append-only" label
   for `HANDOFF.md` in point 5 of "the cleanup plan" (2026-12-13); `log/devlog.md` stays append-only.
2. **Unsafe inventory**: each `unsafe` site carries its safety comment, and the CI `Unsafe report` job (and
   `cargo xtask unsafe-report` for the full list) lists the sites. Nothing claims they are listed in
   `HANDOFF.md`. A generated `docs/unsafe.md`, checked by `cargo xtask verify`, follows in its own session.
3. **"Measured sessions"** moves verbatim from the ROADMAP to `docs/agents/sessions.md`; the ROADMAP keeps a
   one-line link.
4. **Contract edit**: rule 2 of the [os-backend](../contracts/os-backend.md) contract no longer sends stubs to
   the devlog and `HANDOFF.md`; the contract's *Windows status* table is the list of stubs.
5. **A `cargo xtask verify` check** that fails when the public documents, the contracts, the scorecard or
   `xtask/src/unsafe_scan.rs` name `HANDOFF` is approved, for the same later session as `docs/unsafe.md`.

The open question of the phase 1 decision's crate table ("Release dates: ... (HANDOFF, Open)") was answered in
2026-12-06's first phase 1 session: the manager checked them; [dependencies](dependencies.md) records it.

## 2026-12-19 (adopted, owner): run-gated.sh reads the newest HANDOFF section to the next heading

On the owner's approval (Thomas, 2026-12-19, brief docs-handoff2, item d): `scripts/run-gated.sh` changes in two
places, and nowhere else. The `NEED_MANAGER` pause check reads the newest `HANDOFF.md` section up to the second
`# HANDOFF:` heading, not up to the first `---` line (after the cut to three sections a section without `---` was
read together with the older ones). The watchdog's wrap-up text says to keep the newest three `# HANDOFF:` sections
instead of "Older sections stay" (point 1 of the entry above). `claude-loop.md` (removed 2026-12-22) says the same.

## 2026-12-19 (adopted, owner): W6, a fixture writer for subvolume and snapshot images, and how bcw shows them

On the owner's approval (Thomas, 2026-12-19, recorded by the manager in brief w6-s1), on the decisions D1 to D8 of
the plan `w6-snapshots` (planning session w6-plan, the same day):

1. **D1, option (a): `crates/bcw-fixture` is approved.** A tool of ours that writes bcachefs *image files* (AGENTS.md
   §5, "anything that writes to a filesystem"): Linux only, `unsafe`-free, regular image files only (never a device,
   §1.1), namespace operations only (subvolume, snapshot, mkdir, empty file, rename, unlink) through fs/'s public
   transactions, no new external crate. It stays out of `crates/bcw`, which stays read-only. Its results are to be
   cross-checked against real kernel bcachefs once such a box exists. The fallback, a writer-only upstream patch
   under `scripts/corpus/`, is not needed: the S1 spike found every function it calls public.
2. **D2 to D8 follow the plan's recommendations**: (D2) `list -R` and `export` descend into subvolumes and
   snapshots, as a Linux mount shows them, with no flag; (D3) a `bcw subvolumes IMAGE` listing comes in S3, with a
   golden; (D4) `--subvol ID` is deferred; (D5) one later dated entry here will carry the contract text for the
   `snapshots` test-image row and the Windows semantics of subvolumes; (D6) W6 is `done` at alpha on Wine plus Linux
   evidence, as the other W rows, with the real-PC bundle when G10 allows; (D7) the `snapshots` row joins the CI
   `SUBSET` after S2, `snapshots-deep` does not; (D8) in the later WinFsp mount (G9) subvolumes and snapshots are
   plain directories where they live, to be revisited in G9.

## 2026-12-20 (adopted, owner): D5 contract text for subvolumes and snapshots; W6 stays partial; realdev.sh's testdrive.sh

On the owner's decisions (Thomas, 2026-12-20, on NEED_MANAGER 1 to 3 of session w6-s4, recorded in brief w6-s5):

1. **D5, the contract text** (point D5 of the 2026-12-19 W6 entry). The
   [test-images](../contracts/test-images.md) contract's blocked `snapshots` row becomes the rows `snapshots` and
   `snapshots-deep`: default format, then `crates/bcw-fixture` with the ops of `scripts/corpus/trees.py`; they hold
   subvolumes, rw and ro snapshots, a snapshot of a non-root subvolume, and 72 chained ro snapshots; expected:
   `list -R`, `cat` and `export` equal to `trees.model()` and to bcw on Linux, `bcw subvolumes` equal to
   `manifests/ROW.subvolumes`, the oracle's subvolume and snapshot keys present and its `fsck -n` exit 0, the image
   unchanged. Plus the damaged rows `dangling-subvol`, `subvol-loop` and `drop-subvol`, with the exit codes and
   messages of `corpus.py`'s `DAMAGED`. The command lines become `check … [WRITER [FIXTURE]]` and
   `bundle WORK ORACLE NATIVE DIR FIXTURE`, and the bundle's rows include `snapshots` and its damaged copies. The
   [windows-semantics](../contracts/windows-semantics.md) row "subvolumes and snapshots" reads: a subvolume or
   snapshot appears as a directory at its dirent; a snapshot hides the subvolumes nested in its source (replaces
   "open question"; D8 still holds for the mount).
2. **W6 stays `partial`** (gap G10) until the bundle has run on a real Windows PC, as the stage-gate rule of
   2026-12-16 says for every W row. This supersedes D6's "`done` at alpha on Wine plus Linux evidence".
3. **`scripts/realdev.sh`** takes the whitelist from `${BCW_DEVCONTAINER:-$ROOT/../.devcontainer}/testdrive.sh`, as
   `scripts/verify.sh` does, since `.devcontainer/` left the repository (88dd981). Nothing else in the guard changes.

## 2026-12-21 (adopted, owner): the generator moves to `bcachefs-test-images`, pinned by `CORPUS`

On the owner's answers (Thomas, 2026-12-21, to Q1 to Q3 and Q7 of
[plan-shared-corpus.md](plan-shared-corpus.md), recorded by the manager in brief bti-s3):

1. **Q1: amends "two oracles, corpus outside the repository, floors only rise" (2026-12-05).** What lives in the
   separate repository `bcachefs-test-images` is the **generator** (trees, rows, image makers, the fixture, the
   writer's build) and the **committed manifests**, not images. Images are still built on each run, outside every
   repository. This repository pins it by commit in a `CORPUS` file at its root (the shape of `UPSTREAM`), and uses
   the checkout at `${BCW_CORPUS:-../bcachefs-test-images}`, cloned at the pin by `scripts/corpus-fetch.sh` where it
   is missing (CI). The committed manifest (or its sha256) takes the place of the image sha256:
   `xtask/src/corpus_pins.rs` and `xtask/images.sha256` are not written. The two oracles and "floors only rise" are
   unchanged. The [test-images](../contracts/test-images.md) contract follows ("Making images", "The corpus today",
   "Storing and pinning", the goldens' place).
2. **Q2: `bcachefs-test-images` is public, `GPL-2.0-only`.** CI fetches it without a secret.
3. **Q3: naming.** androidbcachefs is named in `docs/agents/` and `docs/future_ideas_testing_*.md` only; the
   contracts say "another consumer".
4. **Q7: the fixture crate is `bc-fixture`** (binary `bc-fixture`), in `bcachefs-test-images/fixture/`; it replaces
   `crates/bcw-fixture` (decision 2026-12-19, D1: the same tool, the same limits, now built by that repository's
   `fixture/build.sh` against this repository's patched `bcachefs-tools/`).
5. The stray `scripts/corpus/manifests/dev-encrypted.tsv` (no row's tree) is deleted with the other moved manifests.

## 2026-12-22 (adopted, owner): a manager session runs the project, subagents do the work

On the owner's direction (Thomas, 2026-12-22): set up the workflow as in macosbcachefs, so that a session told "you
are the manager" knows its role, the state and the next step by itself.

1. **Two roles**, [manager](manager.md) and [worker](worker.md). The owner talks only to the manager; workers are its
   subagents, each with one brief and a fresh context. This is the owner's standing request to use subagents here.
   It replaces the loop of headless sessions (`claude-loop.md`, removed; `scripts/run-gated.sh`, unused) and with it
   the usage caps of 2026-12-13, which only that script applied, and the manager "Proto" of the cleanup plan.
2. **`HANDOFF.md` holds the current state only**: four fixed parts, at most 60 lines, rewritten by the manager
   (`cargo xtask verify` checks both). Supersedes "newest three sections" (2026-12-19); it stays a baton, not a
   reference.
3. **Commit trailers name the tool and model that did the work**, one `Assisted-by` line each. Supersedes the two
   fixed lines of 2026-12-13: Grok no longer takes part, and the model changes. Co-author, "Generated with" and
   session-link lines are refused by a commit hook and by `cargo xtask verify`.
4. **Everything an agent needs is in this repository.** Briefs are not kept as files.
5. Unchanged: the owner pushes; code is made in a worktree; read-only; the device rules; the scorecard, the gaps,
   the contracts and their checks.

## 2026-12-22 (adopted, owner): the old session launcher leaves the repository

On the owner's decision (Thomas, 2026-12-22): `scripts/run-gated.sh`, its scorecard row TOOL-11 and its SonarCloud
exception e9 are removed. It is kept outside this repository. Point 1 of the entry above called it unused.

## 2026-12-22 (adopted, owner): a manager pauses at its usage limit

On the owner's wish (Thomas, 2026-12-22): a manager pauses all work here at its limit and resumes once the next usage
window opens.

## 2026-12-22 (adopted, owner): two managers on two accounts take turns

On the owner's decision (Thomas, 2026-12-22), adding to the entry above:

1. Two manager sessions, each on its own Claude account, may be open in this checkout. Only the one that holds the turn
   changes files, commits or starts workers. The turn is kept in a small file outside git, with a sign of life and a log
   of handovers. The other one waits, may answer the owner, and takes over when the turn is free, or when the holder has
   given no sign of life for 20 minutes and leftovers were looked at.
2. The holder gives up the turn at its limit, see its own notes.

## 2026-12-22 (adopted, owner): the alpha kit may bring Python, and the test-images contract may follow it

On the owner's decision (Thomas, 2026-12-22), for the [kit plan](plan-alpha-kit.md): the kit may contain the unmodified,
pinned Python from python.org, used only inside the kit's folder. The test-images contract may be changed to match the
kit once the owner has decided what makes W7 `yes`; that question is still open.

## 2026-12-22 (adopted, owner): usage limits stay out of the repository

On the owner's instruction (Thomas, 2026-12-22): no usage percentages or numbers, account names or email addresses of
the Claude accounts in this repository. Each manager keeps its limit in its own private notes; the repository says only
how the turn works and that a manager stops at its limit. The numbers in older entries here, in the devlog and in the
session table were removed for this, an exception to "superseded, never edited". Git history is not rewritten.

## 2026-12-22 (adopted, owner): W7 is `yes` when all 640 hostile variants pass on the real PC

On the owner's decision (Thomas, 2026-12-22), for the [kit plan](plan-alpha-kit.md):

1. W7 becomes `yes` when all 640 variants run clean on the owner's real Windows PC, by the plan's definition of clean.
   The row says that this covers these variants, not every damaged image.
2. The search for other crashes goes on separately, with random damage in CI, and does not hold up W7. The 640
   variants are fixed (a set seed), so repeating them finds nothing new; the random part is the scheduled fuzz workflow
   ([G7](../gaps.md#g7-hostile-images)). A crash it finds is fixed with a regression test.
   That workflow is improved now, ahead of the queue (checksums repaired after the damage, longer runs), and the known
   debug-build panic on `v1.24-empty`, `flip-05-block16128` is checked in the release build.
3. The test-images contract may now be changed to match the kit, as the entry on Python in the kit foresaw.

## 2026-12-22 (adopted, owner): W7 also asks that damage never looks like success

On the owner's decision (Thomas, 2026-12-22), adding to the W7 entry above: a variant is clean only if it also never ends
with exit 0 and an answer that differs from the undamaged image's. Equal to Linux is not enough: Linux gave the same
wrong answer. Reason: one flipped bit hid two entries of `snapshots` while `bcw` reported success, and the 640 "clean"
variants did not show it ([G7](../gaps.md#g7-hostile-images)).

## 2026-12-22 (adopted, owner): the nightly canary goes red when a stage fails

On the owner's decision (Thomas, 2026-12-22): each canary job fails if one of its stages failed, so that GitHub can mail
the owner about it, every night until it is fixed. All stages still run first. No issue is opened by a job and no
workflow gets write permission. A manager still runs `scripts/ci-findings.py` daily: a schedule that stopped sends no mail.

## 2026-12-22 (adopted, owner): engine bugs are shared through one file in bcachefs-test-images

On the owner's decision (Thomas, 2026-12-22): `docs/engine-findings.md` in `bcachefs-test-images` lists engine bugs that one
port found and the others share, with each port's status. No separate folder and no messages between managers: a list of
facts does not go stale unseen. Fuzzing of the engine stays here; the other ports copy the patches.

## 2026-12-22 (adopted, owner): export saves what can be read, and ends with a summary

On the owner's decision (Thomas, 2026-12-22): `bcw export` from a damaged image copies everything that can still be read
instead of stopping at the first error, ends with an error code, and at the end summarises what could not be copied. The
draft contract [test-images](../contracts/test-images.md), which said that a failed export writes nothing, changes to match.

## 2026-12-22 (adopted, owner): Claude Code writes the Assisted-by line

On the owner's decision (Thomas, 2026-12-22): `.claude/settings.json` sets the line of AGENTS.md section 4 as Claude Code's
commit attribution, so that a session is not told to leave it out. No email address, no `Co-Authored-By`: the owner is the
only author GitHub counts. The model's name in it is changed when the model changes.

## 2026-12-22 (adopted, owner): damaged files are copied only on request, in two steps

On the owner's decision (Thomas, 2026-12-22), adding to the export entry above:

1. **Without a flag** `bcw export` does not copy a file that is damaged, not even its beginning. The summary names it and
   says that `--rescue` exists.
2. **`--rescue`** copies what can be read of such a file. Gaps are filled with zeroes at their place, so that everything
   else keeps its position (a video often still plays). The summary says how much is missing.
3. **`--rescue --ignore-checksums`** also copies data whose checksum is wrong: often only a bit of it is, but nothing
   vouches for it. Only if the engine gives such data out without a change in `fs/`; otherwise back to the owner.
4. A file saved by either flag is always called `NAME.incomplete`, never by its real name. The exit code stays an error.
5. Where in doubt, do what users of `rsync`, `ddrescue`, `robocopy` and btrfs' `rescue` options know. The guide says that a
   dying disk is first copied with `ddrescue`, and that `bcw` repairs nothing.

## 2026-12-22 (adopted, owner): work on the owner's computer runs at the lowest priority, one heavy job at a time

On the owner's decision (Thomas, 2026-12-22): every build, test, fuzz run and Wine gate runs with `nice` 19 and idle disk
priority, and only one heavy job at a time across all worktrees, so that the owner can use the computer meanwhile. Set in
one place, `scripts/env.sh`, with `scripts/heavy.sh`. A test that then fails only because of a timeout is reported, not weakened.

## 2026-12-22 (adopted, owner): long jobs may run on a cloud computer

On the owner's decision (Thomas, 2026-12-22): long jobs on pushed code may go to a cloud session that the owner creates,
by the rules in cloud-jobs.md. It never pushes and has no login; its answer is a report to check. Until a full run
there has matched one here, the local run counts. Reports to upstream are prepared in the separate folder
`../bcachefs-upstream-reports`; nothing goes to upstream without the owner's yes.

## 2026-12-22 (adopted, owner): nothing encoded, only what a person can read

On the owner's decision (Thomas, 2026-12-22), a hard rule: no encrypted or encoded code, base64 included; only what a
person can read, above all in the repository. It holds for what a cloud session sends back too. Checksums are fine.
**Exception, a last resort:** encoded data that is part of a test, needs the encoding, and has a valid reason that is well
explained beside it. It is a smell to whoever stumbles across it, who must be able to turn it into plain text or to make exactly
the same bytes again. Three such samples exist, in the decompression patch: `scripts/codec-samples.py` does both.

## 2026-12-23 (adopted, owner): damaged files, the same on Windows, Android and macOS

On the owner's decision (Thomas, 2026-12-23). The rules R1 to R8 and their wording are in `reader-behaviour.md`, the design in
`rescue-design.md`, both in `../bcachefs-shared`, a local repository that all three managers read. For `bcw`:

- **Strict by default:** a file is copied under its own name only if it and the index that leads to it pass their checksums.
- **Two kinds, counted apart:** *damaged* (the file's own data) and *cannot be verified* (only the index that leads to it).
- **`--rescue`** saves only what a normal export skips; `--rescue --all` adds the good files. `--ignore-checksums` stays a
  second, separate choice (2026-12-22).
- **Names:** `photo.jpg.incomplete` (damaged), `photo.unverified.jpg` (cannot be verified), `photo.recovered-DATE.jpg` (a previous version).
- **The end of an export** is short: numbers, "skipped", where the list is; no names again and no vague warning.
- **A disk that was not removed safely** is not damaged: a note says so, and up to when everything is there.
- **`bcw check`** reads all, copies nothing and gives both numbers and the list.
- **Order:** `--rescue`, the torn write, `bcw check`, `--ignore-checksums`; later a previous version and undelete.

## 2026-12-24 (adopted, owner): general documents here, our own set-up outside

On the owner's decision (Thomas, 2026-12-24). What is specific to the owner's computer, accounts and way of organising agents is kept
outside this repository, in `../bcachefs-shared/windows-setup/`. The documents here are for anybody who works on the project.

## 2026-12-24 (adopted, owner): the manager pushes to GitHub

On the owner's decision (Thomas, 2026-12-24). The managers push their projects themselves, `main` included, with a separate GitHub account for
agents; the checks run on GitHub, so this is simpler. For this project: `winbcachefs` and `bcachefs-test-images`; any other repository only
after asking. Workers and cloud sessions do not push. Tags, releases and settings stay the owner's. Supersedes "the owner pushes" in
every earlier entry.

## 2026-12-24 (adopted, owner): findings in the engine are reported first

On the owner's decision (Thomas, 2026-12-24). The shared list of findings in upstream's engine is no longer kept in `bcachefs-test-images`, which is public:
upstream hears of a finding from us first, not by chance. One report at a time, sent by the owner. The fixes stay in `patches/`. Our public
texts say what we did and saw, without judging upstream's work. Supersedes the place named in "engine bugs are shared through one file" (2026-12-22).

## 2026-12-26 (adopted, owner): a file whose recorded space does not fit its data is damaged

On the owner's decision (Thomas, 2026-12-26). The inode counts the sectors its file uses. If the extents hold another number, the file is damaged, also on an
image with no other damage: an error (exit 6) **and** a message to the user. By default it is not copied; `--rescue` gives what is there. Upstream's `fsck`
calls the difference an error too. An inode marked as having an unsure count (`i_sectors_dirty`) is excepted. Changes the row "8 sectors too many" in the
[test-images contract](../contracts/test-images.md), which said exit 0; the contract changes in the commit that changes `bcw`.
