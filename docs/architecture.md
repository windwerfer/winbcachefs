# Architecture

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** major (spike findings for compression and RCU) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04)

How winbcachefs is put together and which boundaries must hold. Where this document and the code
disagree, the "Current state" section wins over the plan, and the disagreement is a bug report on
one of them.

## Current state (2026-12-06)

What exists on `main` today.

- **Port code exists as a patch series** (`patches/`, spike 2026-12-06): `bcachefs-kernel` passes
  `cargo check` for `x86_64-pc-windows-gnu` with stubs; the `bcachefs` CLI does not build (G1). Besides
  that, the repository is the control plane: agent rules ([AGENTS.md](../AGENTS.md)),
  decisions, glossary, run scripts, an `xtask` crate (CI gate, hygiene checks, unsafe report,
  generated scorecard) and CI. `bcachefs-tools/` is a gitignored clone at 11c35f7 (2026-12-04); `scripts/apply-patches.sh` rebuilds
  it from `UPSTREAM` + `patches/`, and CI's port jobs run on that.
- **Upstream shape** (read at the pin): `fs/` ~192k lines of Rust, `os/` ~169k lines across the
  kernel and userspace ports and vendored code, `src/` ~28k lines of the `bcachefs` command line.
  The OS port is selected in `fs/mod.rs`; `os/linux_user` declares 41 modules
  ([os-backend](contracts/os-backend.md)).
- **Measured results: none.** Every capability row in [scorecard.md](scorecard.md) is `missing`
  except the tooling rows.

## Parts

```text
bcachefs-tools/            upstream, rebased; our changes are a branch (docs/agents/layout.md)
  fs/                      the filesystem engine. Reused unchanged.
  os/linux_user/           upstream's Linux userspace port. Reference, never edited.
  os/windows_user/         OUR OS port (new). Everything Windows-specific lives here.
  src/                     upstream's Linux command line. Reference; a subset may be carved out.
winbcachefs/               this repository
  xtask/                   our tooling (forbid(unsafe_code))
  scorecard/, docs/        checklists and contracts
  (later) crates/          image reader, WinFsp front end, name mapping
```

Dependency direction, enforced later by the upstream-diff gate (TOOL-10):

```text
front ends (image reader, WinFsp)  ->  fs/  ->  crate::os  ->  os/windows_user  ->  Windows APIs
```

`fs/` never learns about Windows. Name mapping, attribute mapping and everything a Windows user
sees belongs to the front end, not to `os/windows_user` and not to `fs/`.

## Design rules

PhotoCraft adopted a table of "rules from day one", each cheap now and a rewrite later (its
"avoid GIMP's hole" analysis: properties baked in as assumptions instead of data). These are ours:

| Property | Rule | Where |
|---|---|---|
| **Sector and block size** | Read from the superblock and the device at run time. Never assume 512 or 4096. A Windows raw device reports its own logical sector size; reads are aligned to it. | block backend |
| **64-bit everywhere** | Offsets, sizes and inode numbers are `u64`. No `usize` stands for a file offset. The only supported target is x86_64. | all |
| **Names are bytes** | A bcachefs name is a byte string. UTF-16 conversion happens once, in the front end, through the reversible mapping in [windows-semantics](contracts/windows-semantics.md). | front end |
| **Read-only by construction** | No write path is compiled in the default build. The backend refuses writes (SAFE-1). Write support is a cargo feature that stays off until phase 5. | backend, features |
| **Version-bound** | The supported format range is whatever `fs/` at the pin accepts ([on-disk-format](contracts/on-disk-format.md)). We add no format code and no version special cases. | policy |
| **Stubs are loud** | An unimplemented OS module returns an error naming itself. A silent success is a corruption bug in waiting. | `os/windows_user` |
| **Small upstream diff** | Outside `os/windows_user`, only the port hook and target-specific dependency tables. A reviewer must be able to read the whole diff against upstream in one sitting. | layout |
| **Secrets stay out** | Passphrases and keys live in zeroizing memory, never in logs, argv, the repository or test output. | encryption |
| **Failures are errors, not panics** | Input-driven failure returns `Result`; `panic = "abort"` upstream makes a panic a dead process. See [hardening](hardening.md). | all |

The test of these rules, as in PhotoCraft: adding a new format version or a new OS module should
touch a leaf, not the foundation.

## Oracle

The Linux build of the same engine is the oracle for the Windows build, together with a generator
whose output is known independently ([test-images](contracts/test-images.md)). PhotoCraft's CPU
compositor plays the same role for its GPU path and its PSD corpus plays the role of our images.

## Open decisions

1. **Image-reader shape.** Carve a subset of upstream `src/` (list, data_read, image, copy_fs) or
   write a small front end of our own over `fs/`. `src/` depends on `libc`, `rustix`,
   `linux-keyutils`, `fuser`, `rsblkid` and udev; a subset needs those cut. Decide after the
   phase 0 spike.
2. **Compression libraries.** *Spike finding (2026-12-06):* the box has no MinGW build of zlib, lz4 or
   zstd and no cross `pkg-config`; the shim now compiles on Windows without them (`shim_bindings.rs`).
   Read-only phases need only decompression, which pure-Rust crates cover; **recommendation: Rust
   decompressors first** (owner/manager to confirm; a new dependency needs a licence check), compression
   stays a loud stub until phase 5. Original options: MinGW-built C libraries through the bindgen shim,
   or Rust crates (G3). Prefer whichever keeps the diff in upstream's files smallest.
3. **RCU.** *Spike finding:* liburcu has no Windows port, so "a MinGW build" is not an option; the RCU
   entry points (`rcu_read_lock`, `call_rcu`, `synchronize_rcu`, polling) are stubs in
   `os/windows_user/shim_bindings.rs` and two tests under Wine already reach `call_rcu`. **Recommendation:
   a small Rust RCU with upstream's API** (reader counters plus a callback queue run after a grace period)
   behind the same entry points, so `os/linux_user/{rcu,srcu}.rs` stay reused unchanged. Open.
4. **WinFsp.** Licence compatibility with GPL-2.0-only, then WinFsp versus ProjFS versus Dokan (G9).
   The owner decides.
5. **Snapshots on Windows.** How subvolumes and snapshots appear in a drive letter (G8).
6. **Corpus repository.** Its name and home (test-images contract); the owner creates it.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: current state, parts, design rules, oracle, open decisions |
| 2026-12-06 | minor | Port is a patch series, not a submodule (decision 2026-12-05) |
| 2026-12-06 | major | Phase 0 spike: compression and RCU open decisions informed; current state updated |
