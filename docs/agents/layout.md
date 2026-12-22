# Proposed repository layout

## Recommendation: a project repo holding a patch series

Keep **this repo** (`winbcachefs`) as the control plane: agent rules, HANDOFF, decisions, glossary,
the devcontainer, image-test harness, Wine/WinFsp runner, loop scripts, **and the port itself as a
patch series** (decision 2026-12-05: no fork, no submodule).

- `UPSTREAM` pins the upstream commit (`sha=`, `url=`).
- `patches/` holds `git format-patch` output, numbered, applied on that commit. It is the tracked
  source of truth for port code.
- `bcachefs-tools/` is a **gitignored** clone of upstream. `scripts/apply-patches.sh` creates it at
  the pinned SHA if missing (shallow fetch) and `git am`s the series onto a local branch
  `windows-user`; it refuses a dirty clone. Work happens as commits on that branch;
  `scripts/export-patches.sh` regenerates `patches/` from `$SHA..HEAD`.
- Rebase = a dedicated session: fetch the new upstream, rebase `windows-user`, bump `UPSTREAM`,
  re-export, go through `cargo xtask reused` (below), record the pin in decisions.md.

### A pin bump: the reused files

The port compiles 56 of upstream's files under `os/` as they are, nested modules included, and mirrors a few more
in files of its own. A changed one may still compile and behave differently, so a pin bump looks at each:

```sh
cd bcachefs-tools && cargo check --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel && cd ..
cargo xtask reused OLD_PIN NEW_PIN     # Markdown; both commits must be in the clone
```

- *Reused*: read from the compiler's `.d` file of the newest windows-gnu build in `CARGO_TARGET_DIR` (or the
  clone's `target/`). Run it on the build before the bump, and again after it, for files that came in with it.
- *Followed*: the table `FOLLOWED` in `xtask/src/reused.rs`, each file with ours. A new file of ours that does an
  upstream file's job gets a row there.

The list goes into the update's record in [upstream-update.md](upstream-update.md), and each file gets a word: no
effect, adapted (where), or open; open ones also go to [G1](../gaps.md#g1-fs-does-not-yet-compile-for-windows).

### The shape of the series

Three kinds of patch, in this order, so a rebase conflicts in as few places as possible:

1. `0001`..`0014`: every edit to an existing upstream file, no new files, no Cargo changes. The
   patches upstream has to read closely. The first thirteen are valid on Linux alone:
   - `0001` linux_user names its OS calls in one module, `sys` in `os/linux_user/mod.rs`;
   - `0002` percpu reserves address space and commits what is used;
   - `0003` percpu gives a thread's slot back without the lock (a better-design exception);
   - `0004` a journal replay is allocated at the layout its `ThinBox` frees (an upstream bug, gaps G25);
   - `0005` a superblock's read-time repair walks only the sections that fit (an upstream bug, G18, since
     upstream efb9417c8);
   - `0006`..`0012` damage that panicked, or lost a btree in silence, is refused, a cause each (gaps G7): a member's
     first bucket past its last; journal keys, and roots, of a btree there can't be; a journal entry that ends partway
     through an element; the entry replayed for want of a flush, not validated; a btree root whose key was dropped; a
     node pointer the node cache can't find a node by; two roots that name one node;
   - `0013` a pointer inside a btree that names another node of the cache, which kept a reader busy for ever, is
     refused (gaps G7). The tests of `0007` to `0013` open images they make, in `src/wrappers/fs.rs`, so they run in `scripts/port-tests.sh native` without `-p` (CI's native job and `scripts/verify.sh 1`);
   - `0014` the `cfg` hooks: the path hook in `fs/mod.rs`, and the gates around Unix-only items.
2. `0015`..`0023`: files under `os/windows_user/` only (`0022`, raw disks, edits `0018`'s `blkdev.rs`;
   `0023`, the process's end by `TerminateProcess`, adds a test to `0016`'s `exit_tests.rs`).
3. The last patch: the Cargo tables (`Cargo.toml`, `fs/Cargo.toml`, `futex/Cargo.toml`) and
   `Cargo.lock`. It is regenerated, not rebased: on a rebase, apply every patch but the last, run
   `scripts/regen-lock-patch.sh` (it re-applies the Cargo.toml hunks, keeps the lockfile hunks if
   cargo still accepts them, and otherwise lets cargo resolve from upstream's lockfile), review the
   lockfile diff, export.

Windows builds of the intermediate patches lack the Cargo tables; Linux builds work at every patch.
A fix to an earlier patch is folded into it (`git commit --fixup`, then a non-interactive
`git rebase --autosquash` in the clone) and the series re-exported; `scripts/apply-patches.sh` on a
fresh clone at the pin must then give the clone's tree (`git rev-parse HEAD^{tree}`).
- Offering upstream (phase 4) = the series in `patches/` becomes a PR series; it converts to a fork
  without loss. Revisit this layout when the series gets hard to rebase.

Do **not** make `winbcachefs` a full fork of bcachefs-tools: upstream has its own `AGENTS.md`, a
kernel module, DKMS, Nix, and a very high commit rate.

## Trees

```
winbcachefs/                  # our repo (this project)
  AGENTS.md
  CLAUDE.md                        # @AGENTS.md
  CONTRIBUTING.md                  # set-up, build and test, code rules, checks
  HANDOFF.md                       # current state and exact next step, rewritten
  LICENSE                          # GPL-2.0
  README.md
  .claude/settings.json            # commits get the Assisted-by line, no other attribution (AGENTS.md 4)
  .gitignore                       # /bcachefs-tools/, /target/, *.img, /images/
  UPSTREAM                         # pinned upstream SHA and URL
  patches/                         # git format-patch series: the port (tracked)
  ROADMAP.md                       # phases, stage gates, current focus
  docs/
    gaps.md parity.md architecture.md performance.md hardening.md development.md
    scorecard.md                   # generated from scorecard/*.toml
    contracts/                     # os-backend, on-disk-format, test-images, windows-semantics
    agents/
      manager.md worker.md backlog.md pitfalls.md decisions.md choices.md glossary.md layout.md ...
  scorecard/*.toml                 # checklists: the only place a status lives
  xtask/                           # our tooling (ci, verify, scorecard, unsafe-report)
  log/devlog.md                    # append-only; survives crashed sessions
  .githooks/commit-msg             # refuses a wrong commit message (AGENTS.md 4)
  scripts/
    env.sh                         # the build and test environment, sourced
    verify.sh                      # the full gate
    manager-turn.sh                # which of two manager sessions may work (agents/manager.md)
    ci-findings.py                 # what GitHub's jobs found; ci-accepted.toml: known, harmless warnings
    format-image.sh                # create a disposable .img with Linux bcachefs-tools
    apply-patches.sh               # clone the pin into bcachefs-tools/, git am patches/
    export-patches.sh              # format-patch $SHA..HEAD into patches/
    rebase-upstream.sh             # (later) fetch, rebase windows-user, bump UPSTREAM
  images/                          # gitignored generated fixtures; keep generators + sha256 in repo
  bcachefs-tools/                  # gitignored clone: upstream at the pin + patches (branch windows-user)
    fs/                            # engine (do not rewrite)
    os/linux_user/                 # reference port
    os/linux_kernel/               # kernel port; out of scope
    os/windows_user/               # OUR PORT lives here, from patches/
    src/                           # CLI; Windows may cfg-out Linux-only commands
../.devcontainer/                  # the dev container, outside the repo (${BCW_DEVCONTAINER}):
                                   # toolchains, Wine, QEMU, the test partitions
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

Our AGENTS.md, HANDOFF, agent documents, devcontainer, Wine runner, test
image corpus generators, and this project's README. Those remain in
`winbcachefs`. The PR to Kent is: `os/windows_user` + the cfg hook
+ the minimum Cargo/`fs` dependency wiring.

## CARGO_TARGET_DIR

Never build inside the repository. `. scripts/env.sh` sets `/var/tmp/bcachefs-windows-target` for the main checkout
and `/var/tmp/NAME/target` for a worktree `/var/tmp/NAME/wt`.

## Phases and where they run

| Phase | Where | Needs real disk? | Needs Windows kernel? |
|---|---|---|---|
| 0 Spike: cross-compile `fs/` for `x86_64-pc-windows-gnu`, list what breaks | this cloud box | no (no images required) | no |
| 1 Image reader under Wine (`bcachefs list` and friends on a `.img`) | this cloud box, once mingw + Wine are installed | no, `.img` files | no |
| 2 Read-only WinFsp mount | Thomas's machine / the dedicated box, headless Windows VM | yes, later; start with images passed into the VM | yes |
| Upstream offer | manager, after results | — | — |
| Write support | not planned (decision 2026-12-13) | — | — |

If `/var/tmp` builds still threaten the box, or a Windows VM image is
needed, stop and tell the manager to switch to Thomas's computer. A
Windows VM disk (40–80 GB) does not fit comfortably on `/workspace`.

## Bringing up the tree (checklist)

1. `scripts/apply-patches.sh` (clones the pin if `bcachefs-tools/` is missing; refuses a dirty clone).
2. Work in `bcachefs-tools/` on `windows-user`; commit there; `scripts/export-patches.sh`; commit
   `patches/` here.
3. SonarCloud scope: `sonar-project.properties` must mention `bcachefs-tools`; only the port path
   (`bcachefs-tools/os/windows_user`) is ours. Patches themselves are not analysed.
4. CodeQL and the port CI jobs run `scripts/apply-patches.sh` first (shallow clone at the pin);
   expect CodeQL to report on upstream code too, and triage.
5. The port jobs switch on when `cargo xtask port-status` finds a valid `UPSTREAM` and at least one
   patch. Until the windows-gnu build is clean, the windows-gnu, Wine and MSVC jobs are expected to be
   red. That is the honest state: do not weaken them.
6. `UPSTREAM` holds the pin; a dated decisions.md entry records it.
