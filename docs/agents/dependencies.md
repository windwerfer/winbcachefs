# Dependencies we add ourselves

What this repository adds to the dependency graph, how current it is, and why an update was
skipped. Scope: the crates of our own workspaces (`xtask`, `crates/bcw-core`, `crates/bcw`, `crates/rcu-model`, `fuzz`)
and the Windows target tables of the series' last patch
(`patches/0024-Cargo-Windows-dependencies-and-the-lockfile.patch`, in the clone's `fs/Cargo.toml`,
`futex/Cargo.toml`, `Cargo.toml` and `Cargo.lock`). Upstream's own pins are upstream's; they are
touched only for an advisory (below). Licence and dependency policy: `docs/agents/decisions.md`
(the phase 1 decision's crate table) and `deny.toml`.

Checked 2026-12-07 with Rust 1.100.0 (`rust-toolchain.toml`): latest versions from crates.io
(`cargo info`, `cargo search`), advisories from `cargo audit` (RustSec database of that day) on
`Cargo.lock`, `crates/bcw/Cargo.lock`, `fuzz/Cargo.lock` and the applied clone's `Cargo.lock`.
`cargo outdated` is not installed. MSRV is the crate's `rust-version`; "none" means it declares
none (it builds with 1.100.0, which is what we use).

Release dates of `miniz_oxide` and `ruzstd` (the 18-month rule of the phase 1 decision's crate table): checked by
the manager after the first phase 1 session (2026-12-06), with no problem reported; the dates were not written down.

## Direct dependencies

| Crate | Where | Requirement | Locked | Latest | Latest compatible | Licence | MSRV | Advisories |
|---|---|---|---|---|---|---|---|---|
| `serde` (+ `serde_derive`) | `xtask` | `1.0.229`, `derive` | 1.0.229 | 1.0.229 | yes | MIT OR Apache-2.0 | 1.56 (derive 1.71) | none |
| `toml` | `xtask` | `1.2.3` | 1.2.3+spec-1.1.0 | 1.2.3+spec-1.1.0 | yes | MIT OR Apache-2.0 | 1.85 | none |
| `libfuzzer-sys` | `fuzz` (optional, `libfuzzer`) | `0.4` | 0.4.13 | 0.4.13 | yes | (MIT OR Apache-2.0) AND NCSA | none | none |
| `windows-sys` | clone `fs/`, `futex/` (`cfg(windows)`), 0024 | `0.61` | 0.61.2 | 0.101.0 | no (0.x minor) | MIT OR Apache-2.0 | 1.71 (0.101: 1.85) | none |
| `miniz_oxide` | clone `fs/` (`cfg(windows)`), 0024 | `0.9`, no default features | 0.9.1 | 0.9.1 | yes | MIT OR Zlib OR Apache-2.0 | none | none |
| `ruzstd` | clone `fs/` (`cfg(windows)`), 0024 | `0.9` | 0.9.1 | 0.9.1 | yes | MIT | 1.87 | none |
| `zeroize` (added 2026-12-13) | `crates/bcw` | `1` | 1.9.0, as upstream's lock | 1.9.2 | yes | Apache-2.0 OR MIT | 1.85 | none |
| `loom` (added 2026-12-13) | `crates/rcu-model`, tests only | `0.7.3` | 0.7.3 | 0.7.3 | yes | MIT | 1.73 | none |
| `crossterm`, `windows` feature | clone `Cargo.toml` (`cfg(windows)`), 0024 | `0.29` (upstream's) | 0.29.0 | 0.29.0 | yes | MIT | 1.63 | none |

`bcw-core` has no dependencies; `bcw` depends on path crates (`bcachefs-kernel` from the clone,
`bcw-core`) and `zeroize`. The `funty` git patch in `crates/bcw` and `fuzz` repeats upstream's own
`[patch.crates-io]` and must match it.

## What those pull in that upstream's lock did not have

| Crate | Pulled in by | Locked | Latest | Licence | MSRV | Advisories |
|---|---|---|---|---|---|---|
| `crossterm_winapi` | `crossterm`'s `windows` feature | 0.9.1 | 0.9.1 | MIT | none | none |
| `winapi` | `crossterm`, `crossterm_winapi` (Windows) | 0.3.9 | 0.3.9 | MIT OR Apache-2.0 | none | none |
| `miniz_oxide` 0.9 (second copy) | `fs/` on Windows; upstream's `backtrace` keeps 0.8.9 | 0.9.1 | 0.9.1 | MIT OR Zlib OR Apache-2.0 | none | none |
| `arbitrary` | `libfuzzer-sys` (fuzz only) | 1.5.0 | 1.5.0 | MIT OR Apache-2.0 | 1.71 | none |
| `jobserver` | `cc` via `libfuzzer-sys` (fuzz only) | 0.1.35 | 0.1.35 | MIT OR Apache-2.0 | 1.85 | none |

`loom` brings 29 crates (`generator`, `tracing-subscriber` and theirs), each under MIT or a choice that
includes it, in `crates/rcu-model/Cargo.lock` alone: in no program and not in upstream's lock.

`adler2`, `twox-hash` and `windows-sys` 0.61.2 were already in upstream's lock. Everything else in
`crates/bcw/Cargo.lock` and `fuzz/Cargo.lock` is the clone's lock entry for entry (fs/'s pins,
compared on 2026-12-07); those are upstream's pins and move with a rebase, not here.

## Skipped updates

| Crate | From | To | Why skipped |
|---|---|---|---|
| `windows-sys` | 0.61.2 | 0.101.0 | Not semver-compatible, and no benefit: every Win32 call we make is in 0.61. Upstream's lock resolves 0.61.2 for `errno`, `mio`, `rustix`, `home`, `anstyle-*`, `rustyline` and `terminal_size` on Windows, so 0.101 would add a second `windows-sys` and a second `windows-link` to the Windows graph and grow the lock patch. The seven features we use all exist in 0.101.0, so the move is small when upstream's crates make it; take it then, at a rebase. |
| `winapi` | 0.3.9 | none newer | Its last release was 2019; it is `crossterm`'s choice, not ours, and has no advisory. Goes when upstream's `crossterm` drops it. |

## Advisories

Our root lockfile: none. Every advisory below is in upstream's pins, reached through `fs/`, in the
clone's, `crates/bcw`'s and `fuzz`'s lockfiles (`cargo audit`, 2026-12-07):

| Advisory | Crate | Kind | Fixed in | Action |
|---|---|---|---|---|
| RUSTSEC-2026-0385 | `ctutils` 0.4.2 | vulnerability (non-constant-time masks) | >= 0.4.4 | bumped to 0.4.4 in the lock patch and our two lockfiles |
| RUSTSEC-2026-0486 | `rustix` 1.1.4 | unsound (xattr, zero-length buffer) | >= 1.1.6 | bumped to 1.1.6 likewise |
| RUSTSEC-2026-0649, -0650, -0659 | `serde_json` 1.0.150 | vulnerability | >= 1.0.157 (-0659: 1.0.156) | bumped to 1.0.157 in the lock patch, 2026-12-13; upstream's CLI only, not in `bcw` |
| RUSTSEC-2026-0543 | `chrono` 0.4.45 | unmaintained (warning) | none | upstream's CLI only, not in `bcw`; left |
| RUSTSEC-2024-0436 | `paste` 1.0.15 | unmaintained (warning) | none | upstream's; left |
| (yanked) | `clipboard-win` 5.4.1 | yanked (warning) | none | upstream's CLI (`rustyline`) only; left |

The three bumps are one-entry lockfile moves (`cargo update -p ctutils --precise 0.4.4`,
`cargo update -p rustix@1.1.4 --precise 1.1.6`, `cargo update -p serde_json --precise 1.0.157`), patch
releases with no new dependencies, licences already allowed (Apache-2.0 OR MIT; Apache-2.0 WITH
LLVM-exception OR Apache-2.0 OR MIT; MIT OR Apache-2.0), MSRV 1.87, 1.65 and 1.71. They widen
upstream's lock in the series by three entries; the audit ignores that used to
cover them (docs/gaps.md G17) are gone. ctutils 0.4.9 is newer but is not needed for the fix.
