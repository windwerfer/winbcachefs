# Contributing

winbcachefs is a userspace port of [bcachefs-tools](https://github.com/koverstreet/bcachefs-tools) to
Windows. The filesystem engine, `fs/`, is upstream's and is used as it is. We add an OS layer,
`os/windows_user`, next to upstream's `os/linux_user`, and a small command-line reader, `crates/bcw`. The
program is **read-only**; write support, a Windows kernel driver and a rewrite of `fs/` are not planned. What
works today is in the [README](README.md#status), what is missing in [docs/gaps.md](docs/gaps.md).

Two goals shape every change: the port must stay easy to rebase, because upstream moves fast, and upstream should
be able to take it. The project is GPL-2.0, as bcachefs is; a new dependency must be compatible.

Most of the work is done by AI agents, whose additional rules are in [AGENTS.md](AGENTS.md). The rules on this page
are for everybody.

## Set-up

Development happens on Linux, in the dev container (kept outside this repository since 2026-12-20, in
`${BCW_DEVCONTAINER:-../.devcontainer}`): Debian with MinGW, Wine and the libraries upstream needs. Its
`devcontainer.json` is made for the maintainer's machine. On another one, take out what that machine lacks, above all the lines between the
`testdrive-devices` and the `nvme-hotplug` marks: the container does not start without those devices and
directories. No test drive is needed for anything but the real-device tests.

In the container, once:

```sh
bash ../.devcontainer/post-setup.sh      # rustup, the windows-gnu target, a clone of upstream at the pin, a Wine prefix
scripts/apply-patches.sh                 # the port, on the branch windows-user of the clone
```

`rust-toolchain.toml` pins the Rust version. Builds take several GB; set `CARGO_TARGET_DIR` to a directory outside the
repository. Without the dev container: the Debian packages are in the dev container's `Dockerfile`, and
`scripts/apply-patches.sh` makes the clone itself when there is none.

## Build and test

```sh
cargo xtask ci                           # our own code: formatting, clippy, tests
scripts/port-tests.sh native             # bcachefs-tools with the port, its tests on Linux
scripts/port-tests.sh wine               # the engine's tests, built for Windows, under Wine
scripts/port-tests.sh bcw                # the reader's tests on Linux; bcw-wine: under Wine
scripts/port-tests.sh rcu                # models of the port's RCU
scripts/port-tests.sh fuzz               # the fuzz harness's own tests; fuzzing: docs/development.md
scripts/port-tests.sh corpus --subset DIR ORACLE RESULTS   # bcw.exe under Wine against the Linux tools
```

CI runs the same script. The `corpus` mode needs a Linux build of upstream as the oracle and makes its test images with
it. That build, the faster loops and everything else are in [docs/development.md](docs/development.md). Wine is
not Windows: a result under Wine is reported as that and says nothing about a mount or a real disk.

## The port is a patch series

There is no fork. `UPSTREAM` pins a commit of bcachefs-tools and `patches/` holds our changes to it, as
`git format-patch` writes them. `bcachefs-tools/` is a clone that git ignores: never the place where work is kept.

1. `scripts/apply-patches.sh` applies the series. It refuses a clone with uncommitted changes.
2. Work in `bcachefs-tools/` and commit there, on `windows-user`. A fix to an earlier patch is folded into that patch.
3. `scripts/export-patches.sh` writes `patches/` again; commit that here.

The order of the patches matters: edits to upstream's files first, then new files, then the Cargo tables and the
lockfile. The reasons, and how the pin is moved: [docs/agents/layout.md](docs/agents/layout.md).

## Code rules

The bar is the [code-quality contract](docs/contracts/code-quality.md): no shortcuts, the smallest upstream diff that
is still a good design, and comments only for what the code cannot say. In addition:

**The port** (everything in `patches/`)

- Upstream's `AGENTS.md`, `rustfmt.toml` and `.editorconfig` apply to the files we add: 4 spaces, 80 columns where it
  reads well. Never reformat, rename or tidy an upstream file.
- A new file starts with `// SPDX-License-Identifier: GPL-2.0`. A module's `//!` header says what it is for and how it
  differs from the Linux port.
- No narrating comments, no `SAFETY:` comments, no analysis notes (they go in `docs/agents/` or `log/`), and no
  `mem::forget` without a specific reason.
- Windows behaviour goes in `os/windows_user`. `cfg(windows)` appears only there and in the front ends; what the
  [hook](docs/agents/layout.md#the-rebasable-hook) and its gates need in upstream's files is the exception.
- One thin layer wraps the Windows APIs, and one function maps Windows errors to the errors `fs/` expects. A stub fails
  loudly ([os-backend](docs/contracts/os-backend.md)).
- Look first at how the Linux port does the same job.

**Our own code** (`xtask/`, `crates/`, `scripts/`)

- No `unsafe`; no `unwrap`, `expect`, `panic`, `todo`, `unimplemented` or `unreachable` outside tests; functions under 100
  lines and 7 arguments. `Cargo.toml` and `clippy.toml` hold the limits.
- An error is a `Result` whose message says what to do next.
- `rustfmt` defaults. Logic in library modules and a thin `main`, so that it can be tested. Files of up to about 500
  lines, split by responsibility.
- Shell scripts start with `set -euo pipefail`, ask no questions, and never touch a device.

A bcachefs image is untrusted input: a damaged or hostile one must give an error, never a panic
([docs/hardening.md](docs/hardening.md)). A crash fix comes with a test that failed before it.

## How a change is checked

Before a commit: `cargo xtask ci` and `cargo xtask verify` (links, commit authors, secrets, disk images, the state of
the progress documents). `scripts/verify.sh 1` runs both, then every test of the port, the full set of test images
and the damaged ones.

On GitHub, a change to code runs the same gates and the port's jobs, with a subset of the images, plus dependency and
licence audits, CodeQL, a report of new `unsafe` and SonarCloud, which wants 80% coverage on new code. The list is in
the [README](README.md#how-this-code-is-checked). On Windows itself, CI only compiles the port.

Keep commits small, with one topic and an imperative subject; formatting and moves get their own. Documents change in
the same commit as what they describe. A claim that something works needs a row in the
[scorecard](docs/scorecard.md) with its evidence. `cargo xtask verify` also accepts only the commit authors listed
in `xtask/src/hygiene.rs`, so a pull request from anyone else fails that check until the maintainer has dealt with it.

Please do not raise this port with upstream; the maintainer does that when there are results to show.

## Devices

Tests use image files. **Never run a formatting or writing command on a real disk for this project.** The only
exception is `scripts/realdev.sh`, which formats the whitelisted partitions of two dedicated test drives of the
maintainer, and takes them from the dev container's `testdrive.sh path`, never from a device name typed by hand. The
reader never writes to any device. The full rule is [AGENTS.md](AGENTS.md#1-never-break-these), point 1.

Security problems: see [SECURITY.md](SECURITY.md), not a public issue.
