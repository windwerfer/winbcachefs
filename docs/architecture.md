# Architecture

> **Last reviewed:** 2026-12-13 · **Last updated:** 2026-12-18 · **Change:** minor (Target: pin 66f0d49) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15)

How winbcachefs is put together and which boundaries must hold. Where this document and the code
disagree, the "Current state" section wins over the plan, and the disagreement is a bug report on
one of them.

## Current state (2026-12-06)

What exists on `main` today.

- **Port code exists as a patch series** (`patches/`, spike 2026-12-06): `bcachefs-kernel` passes
  `cargo check` for `x86_64-pc-windows-gnu` with stubs; the `bcachefs` CLI does not build (G1). Besides
  that, the repository is the control plane: agent rules ([AGENTS.md](../AGENTS.md)),
  decisions, glossary, run scripts, an `xtask` crate (CI gate, hygiene checks, unsafe report,
  generated scorecard) and CI. `bcachefs-tools/` is a gitignored clone at the commit that `UPSTREAM` records; `scripts/apply-patches.sh` rebuilds
  it from `UPSTREAM` + `patches/`, and CI's port jobs run on that.
- **Upstream shape** (read at the pin): `fs/` ~192k lines of Rust, `os/` ~169k lines across the
  kernel and userspace ports and vendored code, `src/` ~28k lines of the `bcachefs` command line.
  The OS port is selected in `fs/mod.rs`; `os/linux_user` declares 41 modules
  ([os-backend](contracts/os-backend.md)).
- **Image reader (2026-12-06):** `crates/bcw` (`bcw`, `bcw.exe`) over `fs/`, with the
  filesystem-free logic in `crates/bcw-core` (root workspace). `bcw` is its own cargo workspace so
  the root workspace and its CI jobs never need `bcachefs-tools/`; the port jobs apply the patches
  first and build, lint and test it. Measured results: the scorecard rows and the corpus result
  file (G6).

## Parts

```text
bcachefs-tools/            upstream, rebased; our changes are a branch (docs/agents/layout.md)
  fs/                      the filesystem engine. Reused unchanged.
  os/linux_user/           upstream's Linux userspace port. Reference; edited only by patches 0001-0004.
  os/windows_user/         OUR OS port (new). Everything Windows-specific lives here.
  src/                     upstream's Linux command line. Reference; a subset may be carved out.
winbcachefs/               this repository
  xtask/                   our tooling (forbid(unsafe_code))
  scorecard/, docs/        checklists and contracts
  crates/bcw-core/         image reader logic without fs/ (root workspace)
  crates/bcw/              image reader over fs/ (own workspace; needs bcachefs-tools/)
  crates/rcu-model/        loom models of the port's RCU (own workspace; needs bcachefs-tools/)
```

Dependency direction, enforced later by the upstream-diff gate (TOOL-10):

```text
front ends (image reader, WinFsp)  ->  fs/  ->  crate::os  ->  os/windows_user  ->  Windows APIs
```

`fs/` never learns about Windows. Name mapping, attribute mapping and everything a Windows user
sees belongs to the front end, not to `os/windows_user` and not to `fs/`.

## Design rules

Rules from day one: each is cheap now and a rewrite later, because a property baked in as an
assumption is hard to take out.

| Property | Rule | Where |
|---|---|---|
| **Sector and block size** | Read from the superblock and the device at run time. Never assume 512 or 4096. A Windows raw device reports its own logical sector size; reads are aligned to it. | block backend |
| **64-bit everywhere** | Offsets, sizes and inode numbers are `u64`. No `usize` stands for a file offset. The only supported target is x86_64. | all |
| **Names are bytes** | A bcachefs name is a byte string. UTF-16 conversion happens once, in the front end, through the reversible mapping in [windows-semantics](contracts/windows-semantics.md). | front end |
| **Read-only by construction** | The backend refuses every write (SAFE-1). There is no write path in the port, and none is planned. | backend |
| **Version-bound** | The supported format range is whatever `fs/` at the pin accepts ([on-disk-format](contracts/on-disk-format.md)). We add no format code and no version special cases. | policy |
| **Stubs are loud** | An unimplemented OS module returns an error naming itself. A silent success is a corruption bug in waiting. | `os/windows_user` |
| **Small upstream diff** | Outside `os/windows_user`, only the port hook and target-specific dependency tables. A reviewer must be able to read the whole diff against upstream in one sitting. | layout |
| **Secrets stay out** | Passphrases and keys live in zeroizing memory, never in logs, argv, the repository or test output. | encryption |
| **Failures are errors, not panics** | Input-driven failure returns `Result`; `panic = "abort"` upstream makes a panic a dead process. See [hardening](hardening.md). | all |

The test of these rules: adding a new format version or a new OS module should
touch a leaf, not the foundation.

## Oracle

The Linux build of the same engine is the oracle for the Windows build, together with a generator
whose output is known independently ([test-images](contracts/test-images.md)).

## Open decisions

1. **Image-reader shape.** *Answered 2026-12-06* ([decisions](agents/decisions.md)): a small front
   end of our own over `fs/` in this repository (`crates/`), with `show-super`, `list`, `cat` and
   `export`; upstream `src/` stays untouched.
2. **Compression libraries.** *Answered 2026-12-06:* pure-Rust decompressors for lz4, zlib and zstd
   from permissive, maintained crates (each listed in the decision record); compression stays a loud
   stub (write support is not planned).
3. **RCU.** *Answered 2026-12-06:* a small Rust RCU of our own behind the shim's entry points
   (`rcu_read_lock`, `call_rcu`, `synchronize_rcu`, polling), so `os/linux_user/{rcu,srcu}.rs` stay
   reused unchanged.
4. **WinFsp.** *Answered 2026-12-07:* WinFsp under its FLOSS exception
   ([winfsp-licence](winfsp-licence.md)).
5. **Snapshots on Windows.** How subvolumes and snapshots appear in a drive letter (G8).
6. **Corpus repository.** Its name and home (test-images contract); the owner creates it.
