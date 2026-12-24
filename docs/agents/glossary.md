# Glossary

Use these words as defined here in docs, HANDOFF, and commit messages.

- **bcachefs-tools**: Upstream userspace repo
  (https://github.com/koverstreet/bcachefs-tools). Contains the `bcachefs`
  CLI (`src/`), the filesystem engine (`fs/`), and the OS ports (`os/`).
- **fs/**: The `bcachefs-kernel` crate. Canonical filesystem source,
  built into the tools and the Linux DKMS module. We reuse it; we do
  not rewrite it.
- **os port**: What `fs/` runs on. Selected in `fs/mod.rs`. Existing
  ports: `os/linux_user` (userspace tools), `os/linux_kernel` (module).
- **os/windows_user**: Our userspace Windows port of the OS layer, the
  main deliverable for phases 0–1 and the core of an upstream PR.
- **Hook**: The tiny upstream change that points `pub mod os` at
  `os/windows_user` on `target_os = "windows"`, plus essential
  target-specific Cargo dependencies.
- **Control plane / this repo**: `winbcachefs` — rules, tests
  around the port, agent documents, HANDOFF. Not a fork of
  bcachefs-tools.
- **Port branch**: `windows-user` in the gitignored `bcachefs-tools/`
  clone: the pinned `UPSTREAM` commit plus `patches/`, exported with
  `scripts/export-patches.sh`. No fork, no submodule. Source of any
  later PR.
- **Image / `.img`**: A regular file formatted as a bcachefs volume,
  used for tests. Not a real disk.
- **Scratch device**: A USB drive or SSD the owner has explicitly
  named as disposable. Agents do not touch one until told.
- **Spike (phase 0)**: Cross-compile the engine for
  `x86_64-pc-windows-gnu` and write down what fails (io_uring, liburcu,
  keyrings, rustix, bindgen shims, etc.).
- **Image reader (phase 1)**: Windows-built CLI that can inspect an
  image (for example `bcachefs list`) under Wine, using
  `os/windows_user`.
- **WinFsp mount (phase 2)**: Read-only mount of an image or partition
  via WinFsp (or a licence-compatible equivalent) in a real Windows VM
  or Windows install. Not Wine.
- **Wine**: Userspace Windows API emulation on Linux. Good enough for
  a CLI image reader. Not a Windows kernel; cannot load WinFsp.
- **CARGO_TARGET_DIR**: Where Rust build artifacts go: a directory outside the
  repository, set by `scripts/env.sh` ([layout](layout.md#cargo_target_dir)).
- **HANDOFF.md**: What the next manager needs: current state, exact next
  step, open questions to the owner, uncommitted work. Rewritten, at
  most 60 lines. Not a reference: decisions, choices, findings and open
  work live in `docs/`.
- **NEED_MANAGER**: Older documents' word for a decision or block only
  the owner can resolve. Today a worker stops and says so in its report,
  and the manager asks the owner.
- **Owner**: Thomas Barth. Decides, pushes to `main`, talks to
  upstream, opens devices, changes frozen decisions.
- **Manager**: The one agent the owner talks to. Plans, briefs workers,
  checks and merges their work, records the owner's decisions. Commits,
  but does not push ([manager](manager.md)).
- **Worker**: A subagent with one brief and a fresh context
  ([worker](worker.md)).
- **verify.sh**: The one script with the full gate of a phase.
- **Golden**: A checked-in expected output for a format or CLI
  contract. Blessing one needs a written reason in the commit message
  and the devlog.
- **Upstream-bound code**: Files we intend to send in a PR to
  bcachefs-tools. They follow upstream `AGENTS.md` (comments,
  `mem::forget`, SPDX GPL-2.0, small orthogonal commits).
- **#983**: Upstream issue "Fuse / Non-linux support". The intended
  coordination point. No one comments there until the manager says so.
- **Contract**: A written promise two parts of the project rely on
  (`docs/contracts/`): the OS-backend interface, the supported on-disk
  versions, the test images, the Windows semantics. Changed only with a
  decision entry.
- **Gap**: A ranked entry in `docs/gaps.md` (`G1`…); the unit of work an
  agent picks. Carries its evidence.
- **Scorecard**: `docs/scorecard.md`, generated from `scorecard/*.toml`.
  The only place a row's status (`done`, `partial`, `missing`) lives.
- **Row id**: A scorecard row such as `PORT-1-1` or `MNT-4`. Briefs and
  hand-written docs cite ids instead of repeating statuses.
- **Progress document**: A document with a dated status line (a contract
  also a revision history), checked by `cargo xtask verify` (AGENTS.md §10).
- **Oracle**: What a Windows result is compared with: the Linux build of
  the same engine, plus a generator whose output is known independently.
- **Floor**: The minimum number of corpus images or files that must pass.
  It only ever rises.
- **Stage gate**: A list of end-to-end workflows (W1…W13 in `ROADMAP.md`)
  that must all work before the project may call itself alpha or beta.
- **Pin**: The upstream bcachefs-tools commit we build against. Supported
  on-disk versions, contract facts and corpus images are all tied to it.
- **Stub**: An OS-port module that cannot be implemented on Windows. It
  fails loudly, naming itself; it never reports success.

