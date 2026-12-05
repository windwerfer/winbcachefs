# AGENTS.md: winbcachefs

Rules for every contributor, human or AI. This file holds the rules that
must not be broken. Details live in [`docs/agents/`](docs/agents/). If a
doc there disagrees with this file, this file wins. If the code disagrees
with a doc, the doc is the bug report: say so, don't silently "fix"
either side.

Code destined for upstream `bcachefs-tools` must also follow upstream
`bcachefs-tools/AGENTS.md` (comment style, `mem::forget`, research-first,
commit shape). Where the two files conflict on upstream-bound code,
upstream wins. Where they conflict on *our* scripts, docs, xtask or CI,
this file wins.

## What this project is

A userspace Windows port of [bcachefs-tools](https://github.com/koverstreet/bcachefs-tools).
The filesystem engine in `fs/` is reused as-is. A new OS port,
`os/windows_user`, stands next to `os/linux_user`. Phase 0 is a
cross-compile spike; phase 1 is a Windows image reader under Wine; phase
2 is a read-only WinFsp (or equivalent) mount in a real Windows VM;
then we offer the port upstream via
[koverstreet/bcachefs-tools#983](https://github.com/koverstreet/bcachefs-tools/issues/983).
Write support is last and stays experimental for a long time.

**Design priority: a rebasable, upstream-acceptable port.** Upstream
moves very fast. Our hook in upstream files must stay tiny. All
Windows-specific code lives under `os/windows_user` plus, later, a
small WinFsp front end that does not belong in `fs/`.

**Non-goals:** a Windows kernel driver, Disk Management / IFS driver
signing, write support before a solid read-only path, and rewriting
`fs/`.

This repository is **GPL-2.0** because it is derived from bcachefs.
MirrorWire's clean-room rule does **not** apply: reading and following
upstream bcachefs-tools (and Linux bcachefs documentation) is required.

## Orientation, in this order

1. This file.
2. [docs/agents/decisions.md](docs/agents/decisions.md): frozen decisions. Do not reopen them without a new entry.
3. [docs/agents/glossary.md](docs/agents/glossary.md): words we use precisely.
4. [docs/agents/layout.md](docs/agents/layout.md): two-tree layout, rebase, what may be patched.
5. [docs/agents/claude-loop.md](docs/agents/claude-loop.md): how sessions are run and verified.
6. Upstream `bcachefs-tools/AGENTS.md`, then `bcachefs-tools/doc/build.md`.
7. `HANDOFF.md` (newest section at the top) and `log/devlog.md`.
8. The code you will touch, and its tests. Read before you edit.

## 1. Never break these

1. **No destructive I/O on real devices.** Until the owner explicitly
   opens a named scratch device for a named task, agents use **image
   files only** (`*.img` under a gitignored directory, created with
   `bcachefs format`). Never `dd`, `wipefs`, `mkfs`, `blkdiscard`, or
   write to `/dev/sd*`, `/dev/nvme*`, `/dev/loop*`, `/dev/mapper/*`,
   `/dev/disk/*`, or `/host-dev/*`. Do not run the host udev helper.
   A read of `/proc/partitions` or `lsblk` is fine; a write is not.
2. **Keep the upstream diff small and rebasable.** Windows behaviour
   goes in `os/windows_user/`. The only expected edits *outside* that
   directory are a `cfg` path hook (see layout) and, if unavoidable,
   target-specific dependencies in `Cargo.toml` / `fs/Cargo.toml`. Do
   not reformat, rename, or "clean up" upstream files.
3. **Follow upstream's code standard on upstream-bound code.** No
   `mem::forget` unless something specifically requires it. Comments
   explain *why*, not what; no narrating doc comments; no `SAFETY:`
   comments in upstream-bound code. Analysis notes go in `docs/` or
   `log/`, not sprinkled into `fs/`. SPDX on new files: `GPL-2.0`.
4. **Don't crash on hostile images.** A truncated, future-version, or
   deliberately corrupt bcachefs image is an error the user can act on,
   never a panic in non-test code. Prefer `get()`, checked/saturating
   arithmetic, and caps on input-sized allocations. Crash fixes come
   with a regression test that failed before the fix.
5. **Image-file tests are the source of truth for phases 0-1.** Wine
   may run a Windows `.exe`; that does not make a hardware claim.
   Report only what actually ran, on which machine, and what you could
   not test. Never mark a WinFsp or raw-disk path "working" from Wine
   or from the cloud box.
6. **Licences.** This tree is GPL-2.0-only (SPDX `GPL-2.0`). New
   dependencies must be compatible. If unsure (WinFsp is the known
   open question before phase 2), stop with `NEED_MANAGER`.
7. **No secrets in the repository:** no tokens, keys, passphrases, or
   cloud credentials.
8. **No special privileges.** No `sudo`, no udev rule install, no
   changing `/dev` permissions.
9. **Our own Rust is `unsafe`-free** (xtask: `#![forbid(unsafe_code)]`).
   Unsafe in the Windows port is allowed only where FFI needs it; every
   new site shows up in the `Unsafe` CI report and is listed in HANDOFF.

## 2. Working rules

- **Understand before editing.** Open the definition before using it.
- **Keep changes narrow.** No drive-by refactors or reformatting.
- **Research first, implement second** on anything that touches `fs/`
  behaviour, on-disk format, or the OS-port interface.
- **Test-first where it's cheap.** Tooling code needs real tests; the
  SonarCloud gate wants 80% coverage on new code. Golden outputs pin
  CLI contracts; bless them only with a written reason.
- **Keep docs in sync** in the same commit. Append a terse line to
  `log/devlog.md` (what landed, what is open). Sessions end abruptly;
  the devlog plus a green tree is how the next agent picks up.
- **File-size discipline applies to our new code**, not to upstream.
- **Report only what ran.**

## 3. Gates

`cargo xtask ci` runs fmt, clippy (`-D warnings`) and tests for our
workspace; `scripts/verify.sh [phase]` adds the repo-hygiene checks
(`cargo xtask verify`) and the phase-specific port checks. CI (see
README "How this code is checked") re-runs these and adds cargo audit,
cargo deny, CodeQL, dependency review, the unsafe report, SonarCloud,
and the port jobs. Port jobs (native build, `x86_64-pc-windows-gnu`
cross build, Wine tests, Windows MSVC build) skip with a stated reason
until `bcachefs-tools/` is present as a submodule.

A red `main` is fixed before anything else.

## 4. Git

- Commit identity: `Thomas Grok Bot Barth <windwerfer@gmail.com>`.
  Never `bot@users.noreply.github.com` or a bot account as author.
- Dependabot's own pull-request commits keep their bot author (the only
  exception, listed in `xtask/src/hygiene.rs`); the manager reviews them.
- **No AI attribution in commits:** no `Co-Authored-By` AI trailer, no
  "Generated with" line. `.claude/settings.json` turns it off.
- Small, focused commits, imperative subject, one topic each. Only
  commit states that pass the gates. Formatting-only and move-only
  changes get their own commit.
- Always non-interactive git (`git --no-pager`, `GIT_PAGER=cat`,
  `GIT_EDITOR=true`).
- **Claude commits; the manager pushes.** Never `git push`, `gh` write
  operations, tags or releases from a Claude session. The manager pushes
  straight to `main` (owner decision, no PRs) with
  `env -u GITHUB_TOKEN git push origin HEAD:main` after `git fetch` and
  a rebase. Never force-push, never rewrite pushed history.
- Use a `git worktree` under `/workspace` if the main checkout is dirty,
  and your own `CARGO_TARGET_DIR` (never under `/workspace`).
- Upstream rebase is a dedicated session. Record the upstream SHA in
  HANDOFF and `docs/agents/layout.md`.

## 5. Ask the owner first (`NEED_MANAGER`)

Write `NEED_MANAGER` (question, options, recommendation) in the new top
section of `HANDOFF.md`, leave the tree green if you can, and end your
final message with `NEED_MANAGER`. The loop must pause.

Stop and ask before: any write to a real device or enabling the udev
rule; opening write support; changing `docs/agents/decisions.md`; a new
dependency or licence question (WinFsp / ProjFS); widening the upstream
hook; contacting Kent or commenting on issue #983; any release or tag;
spending money; adding a CI secret or repo setting; destructive git.

Everything else: decide, record the choice in HANDOFF, keep going.

## 6. Definition of done (one session)

- [ ] One briefed step, then stop.
- [ ] Gates for this phase passed, or the failure is documented with
      exact commands.
- [ ] `HANDOFF.md` has a new top section: goal, done, decisions, open
      questions, verify commands, commit SHAs, what was tested and where,
      next step. Older sections stay.
- [ ] `log/devlog.md` has a terse append-only line.
- [ ] No `git push`.
- [ ] If blocked, the final message ends with `NEED_MANAGER`.

## 7. How we talk to upstream

Show up with results, not a proposal. Until the manager asks, do not
contact upstream.
