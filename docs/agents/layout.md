# Proposed repository layout

## Recommendation: a project repo plus a rebased port branch

Keep **this repo** (`winbcachefs`) as the control plane: agent
rules, HANDOFF, decisions, glossary, the devcontainer, image-test
harness, Wine/WinFsp runner, and loop scripts.

Keep **upstream `bcachefs-tools` in a separate git checkout** (already
cloned, gitignored, at `bcachefs-tools/`). When Thomas creates the
GitHub remotes:

1. Fork `koverstreet/bcachefs-tools` (or a clearly named
   `bcachefs-tools` fork under `windwerfer`).
2. Work on a long-lived branch, e.g. `windows-user`.
3. Point a **git submodule** (or a documented sibling clone) at that
   branch, still at `bcachefs-tools/`.
4. Offer upstream a PR from `windows-user` that contains only the port
   and the tiny hook, not our docs or loop.

Do **not** make `winbcachefs` itself a full fork of
bcachefs-tools. Upstream already has `AGENTS.md`, a kernel module,
DKMS, Nix, and a very high commit rate. Mixing our rules and their
tree would make rebases and PRs worse, and would drown our HANDOFF in
unrelated churn.

A quilt of patches is a reasonable *spike* technique, but
`os/windows_user` will be thousands of lines (Linux userspace OS port
is about 6.6k lines of Rust, and Windows will add I/O, RCU, and
keyring stand-ins). A branch that rebases onto upstream is the
sustainable shape.

## Trees

```
winbcachefs/                  # our repo (this project)
  AGENTS.md
  CLAUDE.md                        # @AGENTS.md
  HANDOFF.md                       # newest session section on top
  LICENSE                          # GPL-2.0
  README.md
  .claude/settings.json            # attribution off, no Co-Authored-By
  .devcontainer-bcachefs/          # already present; copy to .devcontainer on Fedora later
  .gitignore                       # /bcachefs-tools/, /target/, *.img, /images/
  ROADMAP.md                       # phases, stage gates, current focus
  docs/
    gaps.md parity.md architecture.md performance.md hardening.md development.md
    scorecard.md                   # generated from scorecard/*.toml
    contracts/                     # os-backend, on-disk-format, test-images, windows-semantics
    agents/
      decisions.md glossary.md layout.md claude-loop.md prior-art.md
  scorecard/*.toml                 # checklists: the only place a status lives
  xtask/                           # our tooling (ci, verify, scorecard, unsafe-report)
  log/devlog.md                    # append-only; survives crashed sessions
  prompts/                         # one brief per Claude session (not secrets)
  scripts/
    run-gated.sh                   # usage cap, then one claude -p
    verify.sh                      # supervisor gate after a session
    format-image.sh                # create a disposable .img with Linux bcachefs-tools
    rebase-upstream.sh             # fetch, rebase windows-user, record SHA
  images/                          # gitignored generated fixtures; keep generators + sha256 in repo
  bcachefs-tools/                  # gitignored clone now; submodule later
    fs/                            # engine (do not rewrite)
    os/linux_user/                 # reference port
    os/linux_kernel/               # kernel port; out of scope
    os/windows_user/               # OUR PORT lives here, on branch windows-user
    src/                           # CLI; Windows may cfg-out Linux-only commands
```

## The rebasable hook

Upstream already selects the OS port in `fs/mod.rs`:

```rust
#[cfg_attr(kernel, path = "../os/linux_kernel/mod.rs")]
#[cfg_attr(not(kernel), path = "../os/linux_user/mod.rs")]
pub mod os;
```

The intended hook is a third path, nothing more:

```rust
#[cfg_attr(kernel, path = "../os/linux_kernel/mod.rs")]
#[cfg_attr(all(not(kernel), target_os = "linux"), path = "../os/linux_user/mod.rs")]
#[cfg_attr(all(not(kernel), target_os = "windows"), path = "../os/windows_user/mod.rs")]
pub mod os;
```

`os/windows_user/` should present the same module surface as
`os/linux_user/mod.rs` (blkdev, kernel, rcu, keyring, sched, …). Shared
files that linux_user already pulls from `os/` or even
`os/linux_kernel/file.rs` can be reused with `#[path]` the same way, if
they are genuinely portable. Do not copy `fs/`.

Cargo changes should be `target.'cfg(target_os = "windows")'.dependencies`
(and `not(windows)` for `io-uring`, `linux-keyutils`, `rsblkid`,
`fuser`, Linux-only `rustix` features, and the linux shim bindgen). The
root `Cargo.toml` today pins `platforms = ["*-linux-*"]` on the vendor
filter and lists only Linux members; Windows builds will need those
adjusted carefully and recorded in the rebase notes.

## What stays out of an upstream PR

Our AGENTS.md, HANDOFF, loop scripts, devcontainer, Wine runner, test
image corpus generators, and this project's README. Those remain in
`winbcachefs`. The PR to Kent is: `os/windows_user` + the cfg hook
+ the minimum Cargo/`fs` dependency wiring.

## CARGO_TARGET_DIR

Do not build under `/workspace/bcachefs-windows/target`. `/workspace`
has about 30 GB free; `/` (`/tmp`, `/var`) has about 121 GB free. Use:

```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
```

Parallel sessions use `/var/tmp/bcachefs-windows-target-<name>`.

## Phases and where they run

| Phase | Where | Needs real disk? | Needs Windows kernel? |
|---|---|---|---|
| 0 Spike: cross-compile `fs/` for `x86_64-pc-windows-gnu`, list what breaks | this cloud box | no (no images required) | no |
| 1 Image reader under Wine (`bcachefs list` and friends on a `.img`) | this cloud box, once mingw + Wine are installed | no, `.img` files | no |
| 2 Read-only WinFsp mount | Thomas's machine / the dedicated box, headless Windows VM | yes, later; start with images passed into the VM | yes |
| Upstream offer | manager, after results | — | — |
| Write support | scratch images, then scratch USB only | yes | yes |

If `/var/tmp` builds still threaten the box, or a Windows VM image is
needed, stop and tell the manager to switch to Thomas's computer. A
Windows VM disk (40–80 GB) does not fit comfortably on `/workspace`.

## Adding the submodule (checklist)

1. Fork `koverstreet/bcachefs-tools` and create the `windows-user` branch.
2. Remove `/bcachefs-tools/` from `.gitignore`, then
   `git submodule add -b windows-user <fork-url> bcachefs-tools`.
3. Decide the SonarCloud scope in `sonar-project.properties` (open only the port
   path, `bcachefs-tools/os/windows_user`, and our other changes; keep upstream
   code excluded). `cargo xtask verify` fails until the file mentions `bcachefs-tools`.
4. CodeQL already checks out submodules recursively: expect it to report on
   upstream code too, and triage.
5. The port jobs in `ci.yml` and `build.yml` switch on automatically
   (`cargo xtask port-status`). Until the phase 0 spike lands, the windows-gnu, Wine
   and MSVC jobs are expected to be red. That is the honest state: do not weaken them.
6. Record the upstream SHA in HANDOFF.
