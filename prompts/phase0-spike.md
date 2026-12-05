# Task: phase 0 cross-compile spike (one session)

Work in /workspace/bcachefs-windows on branch main (clean tree). Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices.

## Read first
AGENTS.md (rules, esp. sections 1, 4, 5, 6), ROADMAP.md (phase 0), docs/gaps.md (G1), docs/agents/decisions.md
(newest entry: the port is a PATCH SERIES in this repo, no fork, no submodule), docs/agents/layout.md,
docs/contracts/os-backend.md, HANDOFF.md top section, docs/development.md. Upstream: bcachefs-tools/AGENTS.md,
doc/build.md, fs/mod.rs (hook at lines 222-224), os/linux_user/mod.rs (41 modules).

## Toolchain already installed by the manager (do not install more; do not use sudo)
rustup target x86_64-pc-windows-gnu (Rust 1.100.0), mingw-w64 (x86_64-w64-mingw32-gcc), wine 10 (wine64),
clang/libclang, pkg-config, and native Linux dev libs (liburcu, keyutils, udev, blkid, sodium, zlib, lz4, zstd,
fuse3, aio) so the native Linux build of upstream works too.
Environment for you:
  export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target   # never under /workspace
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  export GIT_PAGER=cat GIT_EDITOR=true
If a system package or a licence/dependency decision is needed, do not work around it: record it and use NEED_MANAGER.

## Goal (definition of done)
Get bcachefs-tools building for x86_64-pc-windows-gnu as far as is reasonable in one session, and record exactly
what stops it. This is a spike: breadth of findings over depth of fixes.

1. **Layout decision follow-through (small, do first, one commit).** The decision entry already exists; make the
   rest of the repo consistent with it. Replace the fork/submodule language in docs/agents/layout.md, README.md,
   ROADMAP.md, docs/architecture.md, docs/development.md, docs/gaps.md, AGENTS.md section 3, scorecard rows
   (PORT-0-1, TOOL-10, DIST-2 wording) with the patch-series model. Add `UPSTREAM` (pinned SHA 11c35f7 plus full
   hash and URL), `patches/` (git format-patch output, numbered), and small scripts `scripts/apply-patches.sh`
   (clone/checkout the pinned SHA into bcachefs-tools/ if missing, then `git am` patches/*.patch; refuse if the
   clone is dirty) and `scripts/export-patches.sh` (format-patch from the pinned SHA to patches/). Make
   `cargo xtask port-status` and the CI port jobs gate sensibly on this model (e.g. patches/ present and applying
   cleanly on a fresh clone of the pinned SHA; CI may clone upstream shallowly at the pinned SHA). Keep the xtask
   tests and coverage up; do not weaken or skip a CI job silently. Do not edit decisions.md.
2. **Cross-build.** In bcachefs-tools/ (a gitignored clone; commit port work there on a local branch
   `windows-user`, then export with scripts/export-patches.sh into patches/ in this repo): run
   `cargo check --target x86_64-pc-windows-gnu` for the relevant crates, iterate, and fix what is cheap. Add the
   minimal `os/windows_user` backend skeleton behind the hook at fs/mod.rs:222-224 (cfg target_os windows, as in
   layout.md "The rebasable hook"), same module surface as os/linux_user, stubs that fail loudly (todo!/unimplemented
   with a clear message, no silent fakes), and target-specific Cargo dependency gating for Linux-only crates.
   Keep upstream-file edits tiny; everything else under os/windows_user. Follow upstream style for that code.
3. **Record every blocker** with the exact error and the module/crate it comes from: Linux-only deps (liburcu,
   lz4/zlib/zstd C libs via bindgen, io_uring, linux-keyutils, fuser, rsblkid, udev, anything else you find), grouped
   in docs/gaps.md (update G1..G4 evidence and estimates; keep xtask verify green) and a spike report section in
   log/devlog.md. Note the open decisions for compression and RCU in docs/architecture.md if the spike informs them.
4. **Run whatever builds under Wine** (even a trivial smoke binary, `cargo test --target x86_64-pc-windows-gnu`
   on a crate that compiles, or the CLI `--version`). Say precisely what ran and what the output was. Do not claim
   anything that did not run. If native Linux `bcachefs format` + an image is cheap, build the Linux oracle once and
   record its path and version (no images committed).
5. **Update the scorecard** (scorecard/*.toml, then `cargo xtask scorecard`) only for rows you actually proved, with
   evidence; update ROADMAP phase 0 status/current focus; record real session data (wall-clock, what took long) so
   estimates can be recalibrated; HANDOFF.md new top section; one devlog line.

## Verify before finishing
  cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && scripts/verify.sh 0
(bcachefs-tools windows-gnu check failing is expected if blockers remain; document it.)

## Git
Identity is already configured: Thomas Grok Bot Barth <windwerfer@gmail.com>. No Co-Authored-By, no "Generated
with" line. Small focused commits, imperative subject. Commit everything in this repo, leaving the tree clean.
Never push, never tag, never force anything. Non-interactive git.

## Ending
Scope: this one task, then stop. End with HANDOFF.md updated and a green tree. If you hit a real owner decision
(system package, licence/dependency such as WinFsp, widening the hook), write NEED_MANAGER with question,
options and your recommendation in the new HANDOFF section and end your final message with NEED_MANAGER.
Your final message: short summary, commit SHAs, how far the windows-gnu build got, top blockers, what ran under Wine.
