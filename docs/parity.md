# bcachefs feature parity

> **Last reviewed:** 2026-12-13 · **Last updated:** 2026-12-20 · **Change:** minor (FEAT-5: how subvolumes and snapshots appear) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15)

Every bcachefs capability a Windows user could expect, what upstream's Linux userspace does today,
how we mean to get there, and which scorecard rows measure it. The reference is **upstream's Linux
userspace build of the same `fs/`**, which is also the test oracle
([test-images](contracts/test-images.md)).

**Statuses are not repeated here.** They live in the generated [scorecard](scorecard.md), keyed by
row id (`FEAT-3`, `MNT-4`). A status copied into this file would drift; a link cannot. Gaps that
explain the work are in [gaps.md](gaps.md).

**Summary.** A read-only image reader works under Wine; nothing has been tested on real Windows. What
works, with its evidence, is in the [scorecard](scorecard.md). Rows below marked "verified" were read
from the upstream source at the pinned SHA; "unverified" rows come from documentation or memory and must be confirmed before anyone relies on them.

## Port surface

| Capability | Upstream Linux userspace | Windows approach | Rows |
|---|---|---|---|
| Build the engine | `fs/` plus `os/linux_user` (verified: `fs/mod.rs:222-224` picks the port) | third port `os/windows_user`, hook of a few lines | PORT-0-1…4 |
| Sync and RCU | pthreads, futex, liburcu memb flavour (verified) | Windows primitives, or a Rust RCU with the same API (G3) | PORT-1-1 |
| Threads, time, memory | futex, `gettid`, signals, `/proc`, `mmap`, rustix (verified) | `WaitOnAddress`, `VirtualAlloc`, QPC | PORT-1-2, PORT-1-3 |
| Block I/O | `io_uring`, `ioctl`, rustix (verified) | file I/O for images; `CreateFileW` read-only for devices | PORT-1-4 |
| Introspection (sysfs, debugfs, kobject, tracepoints) | present (verified) | stubs that fail loudly | PORT-1-6 |

Interface detail: [os-backend](contracts/os-backend.md).

## On-disk format

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Versions read | `MetadataVersion::MIN` = 0.14 `btree_ptr_sectors_written`; `CURRENT` = 1.40 `inline_data_csum` (verified) | exactly what the pinned upstream reads; refuse newer | FEAT-1, SAFE-5 |
| Create an old-version image | `bcachefs format --version=…` (verified in help text) | used to build the corpus | TEST-1 |

Policy and the version table: [on-disk-format](contracts/on-disk-format.md).

## Read path

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Superblock, layout, `show-super` | yes (verified: `sb/`, `src/commands/`) | image reader command | READ-1 |
| Open read-only, no writes to the image | `nochanges` option exists (verified in `fs/opts.rs`); exact semantics unverified | confirm in phase 1; enforce at the backend too | READ-2, SAFE-1 |
| Journal replay of an unclean image | recovery passes (unverified detail) | replay in memory only | READ-7 |
| Directory listing, stat | yes | image reader, then mount | READ-3 |
| File data with checksum verification | yes | image reader | READ-4 |
| Symlinks, hardlinks, xattrs | yes (unverified detail) | readers; Windows mapping in G8 | READ-5, MNT-5 |
| Inline data, small extents | yes; `inline_data_csum` in 1.40 (verified) | engine reuse | FEAT-4 |
| Whole-tree export equals the oracle | n/a | differential test | READ-6, TEST-2 |

## Checksums and compression

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Checksum types | `none`, `crc32c_nonzero`, `crc64_nonzero`, `chacha20_poly1305_80`, `chacha20_poly1305_128`, `crc32c`, `crc64`, `xxhash` (verified: `CsumType`, `fs/format.rs`) | `checksum.rs` port; crc32c via crate or hand-written | FEAT-2 |
| Compression types | `none`, `lz4_old`, `gzip`, `lz4`, `zstd`, `incompressible` (verified: `CompressionType`) | link the C libraries (MinGW) or use Rust crates; pick in G3 | FEAT-3, PORT-1-5 |

## Snapshots and subvolumes

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Subvolumes and snapshots | since format 0.12 `snapshot`; trees 0.29; skiplists 1.1 (verified) | engine reuse: each subvolume and snapshot is a directory where its dirent is, as a Linux mount shows it, and `bcw subvolumes` lists them; in the mount, plain directories too (decision 2026-12-19, D8; G9) | FEAT-5 |
| Reflinks | `reflink_p` keys (verified in version notes) | transparent on read | FEAT-6 |
| Casefolded directories | since 1.24 `casefolding` (verified) | interacts with Windows case rules (G8) | FEAT-7 |

## Encryption

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Passphrase unlock | asked for on the terminal, read from a pipe or file on stdin, or `mount --passphrase-file` (verified: `fs/util/prompt/userspace.rs`, `src/key.rs`) | the same: console with echo off, stdin, `bcw --passphrase-file`; the key lives in zeroizing memory, never logged | FEAT-8 |
| Unlocking ahead of time | `bcachefs unlock` puts the key in the kernel keyring (verified: `src/commands/key.rs`) | none, by decision (2026-12-13): every `bcw` asks | FEAT-8 |
| Systemd's and plymouth's password agents | yes (verified: `fs/util/prompt/userspace.rs`) | not applicable | |
| Authenticated data | ChaCha20-Poly1305 checksum types (verified) | engine reuse: decrypts once it has the key | FEAT-8 |

## Multi-device

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Member discovery | udev, blkid, device scan (verified: `src/udev.rs`, `src/device_scan.rs`) | explicit list of images or devices first, scanning later | FEAT-9 |
| Targets and tiers (foreground, background, promote) | yes (unverified detail) | reads must work wherever data lives | FEAT-10 |
| Erasure coding | `stripe` keys, format 1.37 `erasure_coding` (verified) | engine reuse: reads and degraded reads work over explicit members | FEAT-11 |

## Mount

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Userspace mount | FUSE through `fuser` (verified: `src/commands/fusemount.rs`) | WinFsp, read-only, in a real Windows VM | MNT-1, MNT-3, MNT-4 |
| Names and attributes | POSIX bytes, modes, ns timestamps | mapping contract | MNT-2, MNT-5 |
| Large directories | n/a | measured, never guessed | MNT-6 |
| Real devices | block devices | read-only `\\.\PhysicalDriveN`, with the owner's explicit approval | MNT-8 |

## Write path

| Capability | Upstream | Windows approach | Rows |
|---|---|---|---|
| Create, write, delete, fsck repair | full | not planned (decision 2026-12-13) | none |

## Not planned

Write support, a Windows kernel driver, Disk Management or IFS integration with driver signing, 32-bit Windows, big-endian hosts, and
rewriting `fs/`. See [AGENTS.md](../AGENTS.md) non-goals.
