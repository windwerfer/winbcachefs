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
  around the port, devcontainer, loop, HANDOFF. Not a fork of
  bcachefs-tools.
- **Port branch**: `windows-user` on a fork of bcachefs-tools, rebased
  onto upstream, source of any later PR.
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
- **CARGO_TARGET_DIR**: Where Rust build artifacts go. On this box,
  `/var/tmp/bcachefs-windows-target` (root disk), never `/workspace/.../target`.
- **HANDOFF.md**: Chain-of-sessions log. Each session adds a new
  **top** section and leaves older ones in place.
- **NEED_MANAGER**: The session hit a decision or block only the owner
  or manager can resolve. Written in HANDOFF and as the last line of
  the agent's result. The loop must pause.
- **Manager**: The supervising Grok Bot agent (and Thomas, when he
  decides). Pushes git, talks to upstream, opens devices, changes
  frozen decisions.
- **verify.sh**: The one supervisor script that checks a session's
  work (gates for the current phase, HANDOFF shape, no device writes).
- **Golden**: A checked-in expected output for a format or CLI
  contract. Blessing one needs a reason in the commit and HANDOFF.
- **Upstream-bound code**: Files we intend to send in a PR to
  bcachefs-tools. They follow upstream `AGENTS.md` (comments,
  `mem::forget`, SPDX GPL-2.0, small orthogonal commits).
- **#983**: Upstream issue "Fuse / Non-linux support". The intended
  coordination point. No one comments there until the manager says so.
