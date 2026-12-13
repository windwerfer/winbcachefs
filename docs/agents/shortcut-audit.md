# Shortcut audit

The register that [code-quality](../contracts/code-quality.md) rules 3 and 6 refer to: every
shortcut found in our own code and the patch series, fixed or open. Audit of 2026-12-06 (slice 3b,
step D) over `crates/`, `xtask/`, `fuzz/`, `scripts/` (not `run-gated.sh`), `.github/workflows/`,
`os/windows_user/` and `patches/`. Line numbers are at commit 49df22b. Size: S under 30 min,
M up to half a day, L more.

## Fixed

| Commit | What |
|---|---|
| 08ae8b7 | `os/windows_user/prompt.rs` ended in a blank line (`git diff --check`, `git am` warning); `blkdev.rs` spelled `FILE_SHARE_*` as the literals 1 and 7 (now windows-sys's names, feature `Win32_Storage_FileSystem`); `sys.rs` `errno()` had an `ERROR_HANDLE_EOF` arm equal to the catch-all |
| 484760f | `compress.rs`: the copy-in, decode, copy-out sequence was written out three times (lz4, zlib, zstd); now `copied()` |
| 8309abd | `crates/bcw` export: `UNIX_EPOCH + Duration` panicked on Windows for an mtime past FILETIME's end (a hostile inode); negative mtimes were clamped to the epoch. `host_time()`, regression test |
| 6a5c5e0 | `crates/bcw`: a copy of upstream's root inode (`SubvolInum::ROOT`); `kind()` computed twice per exported entry, the first error swallowed by `matches!`; two unexplained literals in `engine.rs` |
| de21fbb | `fuzz/fuzz_targets/common.rs`: its own copy of bcw's exit codes missed 8 (`TooBig`), so an export over the output cap counted as a crash; now `Class::CODES` |
| 49df22b | CI workarounds with no recorded reason (ubuntu-26.04 for `port-corpus`, Wine 10's `wineserver` PATH entry, the posix MinGW alternative, `+crt-static`): now in [gaps](../gaps.md) G17; comments that restated or narrated history in the workflows and `corpus.py` removed |
| 4b81665 | U1: the CI `unsafe` job applies the series at HEAD and, in a worktree, at the base (`scripts/unsafe-report.sh`), and `unsafe-report --base-dir` compares the two checkouts; the gitlink baseline is gone. The upstream-file edits of patch 0001 are not scanned (one `unsafe`, upstream's percpu mmap, moved into `linux_user/mod.rs`'s `sys::mm`) |
| 3852afa | U2: a failing `git log` over an explicit range fails the commit-identity gate. U3: floors "only go up" fails on any error reading the base floors and skips only when the file is absent there; tests for both |
| b9d54f7 | U4: `verify.sh` phase 0 fails on a failed windows-gnu check. U5: a bad fuzz iteration count exits 2 with a usage line. E1: `corpus.py` ignores only `FileNotFoundError`. E2: the fuzz harness ignores only `NotFound` from `remove_dir_all`. E3: `scorecard --check` reports a read error instead of "stale". W1, W2: `ORACLE_HOST_WARNING` (upstream `src/bcachefs.rs`'s CONFIG_RUST warning, about the host) and `MIN_SUPER_LINES` named. W4: the writer build's output is no longer hidden, and its fetch runs only when the commit is missing, without `\|\| true` |
| 6c2e2b3 | D1: `os/windows_user/win32.rs`, compiled into the futex crate and bcachefs-kernel by `#[path]`, holds the `WaitOnAddress`/`WakeByAddress*` and performance-counter calls once (decisions.md, 2026-12-07; no upstream edit) |

## Open

### Duplicated logic

| Id | Where | Why | Proposed fix | Size |
|---|---|---|---|---|
| D2 | `os/windows_user/prompt.rs:13-21,54-60,70-73` | `fs_name`, `Given` and `without_line_ending` are copies of `fs/util/prompt/userspace.rs`'s | Move the three OS-independent items from `userspace.rs` into `fs/util/prompt.rs` (upstream edit, better-design exception); `prompt.rs` keeps only the OS parts. Left open 2026-12-07: about 30 upstream lines moved across two files, plus new `cfg(not(kernel))` gates because `prompt.rs` is also the kernel's; not "slightly larger" (decisions.md 2026-12-07). Since 2026-12-13 `read_passphrase` and the pipe half of `read_secret_line` follow `userspace.rs` too (about 25 lines, without agents and watches): the same move would let one copy serve both | M, needs the manager |
| D3 | `crates/bcw-core/src/error.rs:44`, `scripts/corpus/corpus.py:47` (`CLEAN_CODES`), the literals 4/6/7/8 in `corpus.py:96-107,289,406,512` | bcw's exit codes in two languages, partly as bare literals | Name them once in `corpus.py` (`EXIT = dict(usage=2, ...)`) with a pointer to `error.rs`; a bcw test could print them for the script | S |
| D4 | `.github/workflows/ci.yml` (`port-native`, `port-wine`, `port-corpus`) and `scripts/verify.sh:40-55` | The port test commands and their skip lists exist twice ("the same skips as CI") | One `scripts/port-tests.sh native\|wine\|bcw\|corpus`, called by both | M |
| D5 | `fuzz/seed.py:71-85,105` and `scripts/corpus/corpus.py:122-144` | Making an unclean image (format, SIGKILL after 0.4 s, 64 MiB) twice | One `make_image()` in `trees.py` | S |
| D6 | `scripts/corpus/superblock.py` (offsets 16/124/144/184/208/240/752 inline), `fuzz/seed.py:108,111`, `fuzz/fuzz_targets/common.rs:95-124` (offsets and a third CRC-32C) | Superblock layout in three places | Named offsets in `superblock.py`, imported by `seed.py`; in Rust, `bcachefs_kernel`'s layout and crc32c if exported, else named constants pointing at `superblock.py` | S (Python), M (Rust) |
| D7 | `scripts/apply-patches.sh:13-14`, `export-patches.sh:10`, `corpus/build-writer.sh:10-11` (and Rust: `xtask/src/port.rs:29`, `crates/bcw/src/lib.rs:23-30`) | `UPSTREAM` parsed five ways; the commit identity in `apply-patches.sh:54-55`, `regen-lock-patch.sh:15-16`, `xtask/src/hygiene.rs:7` | `scripts/lib.sh` with `upstream_field` and the identity, sourced by the scripts | S |
| D8 | `xtask/src/roadmap.rs:79-90`, `scorecard.rs:273-287`, `cli.rs:87-107`; `cli.rs:224-232` and `port.rs:101-107` | "Generate, then check or write" and "append to a GitHub file" each written twice | `write_or_check()` and one `append()` helper | S |
| D9 | `scripts/corpus/corpus.py:360-410` (`check_refusals`, `check_limits`) | The run-under-Wine-and-native pair written twice | `run_both(cmd, base)` | S |
| D10 | `crates/bcw/src/lib.rs:98,116,138` (`bi.bi_mode.0 as u32`), `138` and `bcw-core/src/listing.rs:68` (`& 0o7777` twice), `206,233,272` (`path.last().cloned().unwrap_or_default()`) | Small repeats | `fn mode(bi)`, mask in one place, `fn leaf(path)` | S |
| D11 | Workflows: apt package lists (5 copies), the Wine-prefix step (3), the `detect` job (`ci.yml`, `build.yml`), toolchain `1.100.0` (18 times, though `rust-toolchain.toml` has it) | CI boilerplate | A composite action `.github/actions/setup-port`; read the toolchain from the file | M |
| D12 | `fuzz.yml:55`, `fuzz/Cargo.toml` `[[bin]]`, `fuzz/seed.py:110-116` | The fuzz target list three times | `cargo fuzz list` in the workflow | S |
| D13 | `audit.yml:23-24`, `codeql.yml:58-59` | An "if no patches" guard that `apply-patches.sh` already handles, and `audit.yml:88` does not use | Drop both | S |

### Workarounds and magic numbers without a recorded reason

| Id | Where | Why | Proposed fix | Size |
|---|---|---|---|---|
| W3 | `.github/workflows/ci.yml` `port-corpus`, `corpus.py:507` | The Wine PATH entry adds a hard-coded multiarch directory; if it moves, PATH silently gains nothing. `wineserver -k`'s exit status is thrown away | `test -x .../wineserver` before the append; check the kill's status (log it) | S |
| W5 | `crates/bcw-core/src/winname.rs:73,83`, `fuzz/fuzz_targets/common.rs:169-173`, `xtask/src/progress.rs:64,70`, `xtask/src/verify.rs:117` | `< 32`, `255`, the LCG constants, a repeated `12`, "over 5 MB" written by hand next to `MAX_TRACKED_BYTES` | Named constants; format the message from the constant | S |
| W6 | `os/windows_user/blkdev.rs:113-114` | `logical_block_size` returns a bare 512 (with a doc comment); `capacity` shifts by 9, `read_bio` multiplies by 512. Same as linux_user's style (`<< 9`), so left | Only if upstream names `SECTOR_SHIFT` somewhere reachable | S |

### Ignored errors and dead code

| Id | Where | Why | Proposed fix | Size |
|---|---|---|---|---|
| E4 | `crates/bcw/src/lib.rs:48,325,338,366` | `let _ = writeln!(err, ...)`: harmless (stderr gone), but four times without saying so | One `warn()` helper that says it once | S |
| E5 | `xtask/src/hygiene.rs:204-217`, `verify.rs:53-56` (`sonar_scope_ok`), `git.rs:51` comment | Submodule-era check, dead under the patch-series decision | Delete with its tests | S |
| E6 | `xtask/src/cli.rs:67-85`, `verify.rs:10` | `--phase` is parsed and printed but selects nothing; `verify.sh` passes it as if it did | Drop it or make it select the phase checks | S |
| E7 | `crates/bcw/src/lib.rs:286` | `dir_names.iter_mut().find` is O(entries × directories): slow on a hostile tree with many directories | A `HashMap` index beside the `Vec` (keeps first-seen order) | S |

### Comment rule (rule 4), still open

Restating rustdoc in `xtask/` (`cli.rs:63,126,133`, `verify.rs:7`, `port.rs:12,15,49,86`,
`scorecard.rs:14,16,38,53,64`, `unsafe_scan.rs:14,323,329,338`, `ci.rs:5,66`, `canary.rs:25`):
one-line docs like "Options of `verify`." that the item name already says. Low value; delete in
one commit when xtask is next touched. `unsafe_scan.rs:209` says only `target` is skipped (`.git`
is too). `crates/bcw/src/lib.rs:261-262,297` speak of "phase 2" for symlinks and Windows names:
point at the gap instead. `crates/bcw-core/src/listing.rs:55` restates `& 0o7777`.

Nothing in scope has a `TODO`, `FIXME`, `todo!` or `unimplemented!` standing in for work, except
the port's loud stubs (`prompt.rs`, `stacktrace.rs`, `compress.rs` compression), which the
[os-backend](../contracts/os-backend.md) contract asks for.
