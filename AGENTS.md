# AGENTS.md: winbcachefs

Rules for every contributor, human or AI. This file holds the rules that
must not be broken. What holds for every change, the set-up, the patch
series, the code rules and the checks, is in
[CONTRIBUTING.md](CONTRIBUTING.md) and is as binding. Details live in
[`docs/agents/`](docs/agents/). If a doc disagrees with this file, this
file wins. If the code disagrees
with a doc, the doc is the bug report: say so, don't silently "fix"
either side.

Code destined for upstream `bcachefs-tools` must also follow upstream
`bcachefs-tools/AGENTS.md` (comment style, `mem::forget`, research-first,
commit shape). Where the two files conflict on upstream-bound code,
upstream wins. Where they conflict on *our* scripts, docs, xtask or CI,
this file wins.

## What this project is

The port, its goals and its non-goals: [CONTRIBUTING.md](CONTRIBUTING.md).
The phases: [ROADMAP.md](ROADMAP.md). All Windows-specific code lives under
`os/windows_user` plus, later, a small WinFsp front end that does not belong
in `fs/`. Not planned: a Windows kernel driver, Disk Management / IFS driver
signing, write support, and rewriting `fs/`.

There is **no** clean-room rule: reading and following upstream bcachefs-tools
(and Linux bcachefs documentation) is required.

## Orientation, in this order

| Read | Why |
|---|---|
| This file | the rules that must not be broken |
| [CONTRIBUTING.md](CONTRIBUTING.md) | set-up, build and test, the patch series, the code rules, how a change is checked |
| [ROADMAP.md](ROADMAP.md) | one page: phases, stage gates, current focus |
| [docs/agents/backlog.md](docs/agents/backlog.md) | active work queue and follow-ups not yet in a standalone plan |
| [docs/gaps.md](docs/gaps.md) | every known shortfall, ranked: the work list to pick from |
| [docs/scorecard.md](docs/scorecard.md) | generated checklist: what is `done`, `partial`, `missing`, with evidence |
| [docs/parity.md](docs/parity.md) | bcachefs capabilities against upstream Linux userspace, and our approach |
| [docs/contracts/](docs/contracts/README.md) | OS-backend interface, supported on-disk versions, test images, Windows semantics, **code quality** |
| [docs/architecture.md](docs/architecture.md) | current state, parts, design rules, open decisions |
| [docs/agents/decisions.md](docs/agents/decisions.md) | frozen decisions; do not reopen them without a new entry |
| [docs/agents/glossary.md](docs/agents/glossary.md) | words we use precisely |
| [docs/agents/layout.md](docs/agents/layout.md) | two-tree layout, rebase, what may be patched |
| [docs/agents/nvme-testdrive.md](docs/agents/nvme-testdrive.md) | the second real test drive: how it is plugged in, what is proved |
| [docs/agents/claude-loop.md](docs/agents/claude-loop.md) | how sessions are run and verified |
| [docs/development.md](docs/development.md) | commands: build, test, regenerate, check upstream facts |
| [docs/hardening.md](docs/hardening.md), [docs/performance.md](docs/performance.md) | hostile-image rules; how a number may be measured |
| Upstream `bcachefs-tools/AGENTS.md`, then `bcachefs-tools/doc/build.md` | upstream's rules for upstream-bound code |
| `HANDOFF.md` (newest section on top) and `log/devlog.md` | where the last session stopped |
| The code you will touch, and its tests | read before you edit |

## 1. Never break these

1. **No destructive I/O on real devices.** Until the owner explicitly
   opens a named scratch device for a named task, agents use **image
   files only** (`*.img` under a gitignored directory, created with
   `bcachefs format`). Never `dd`, `wipefs`, `mkfs`, `blkdiscard`, or
   write to `/dev/sd*`, `/dev/nvme*`, `/dev/loop*`, `/dev/mapper/*`,
   `/dev/disk/*`, or `/host-dev/*`. Do not run the host udev helper.
   A read of `/proc/partitions` or `lsblk` is fine; a write is not.
   The one exception is the owner's approval of 2026-12-13
   ([decisions.md](docs/agents/decisions.md)): the whitelisted test
   partitions `/dev/bcachefs-testN` of the dedicated test drive, taken
   only from `testdrive.sh path` of the dev container, kept outside the
   repository in `${BCW_DEVCONTAINER:-../.devcontainer}` (never a hand-typed
   device) and only through `scripts/realdev.sh`. Formatting them is
   allowed; no other device is, and our own reader never writes to one.
   Since 2026-12-14 this covers the partitions `/dev/bcw-hot/nvmeN` of
   the hot-pluggable NVMe test drive (speed and TRIM tests), from
   `testdrive.sh path nvme`, through the same script, and only when named.
2. **Keep the upstream diff small and rebasable.** Windows behaviour
   goes in `os/windows_user/`. The only expected edits *outside* that
   directory are a `cfg` path hook (see layout) and, if unavoidable,
   target-specific dependencies in `Cargo.toml` / `fs/Cargo.toml`. Do
   not reformat, rename, or "clean up" upstream files.
3. **Follow upstream's code standard on upstream-bound code**, as
   [CONTRIBUTING.md](CONTRIBUTING.md#code-rules) puts it. Analysis notes go
   in `docs/` or `log/`, not sprinkled into `fs/`.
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
   dependencies must be compatible. If unsure, stop with `NEED_MANAGER`.
   WinFsp is decided: its FLOSS exception, under the conditions in
   [docs/winfsp-licence.md](docs/winfsp-licence.md).
7. **No secrets in the repository:** no tokens, keys, passphrases, or
   cloud credentials.
8. **No special privileges.** No `sudo`, no udev rule install, no
   changing `/dev` permissions.
9. **Our own Rust is `unsafe`-free** (xtask: `#![forbid(unsafe_code)]`).
   Unsafe in the Windows port is allowed only where FFI needs it; every
   site has a safety comment, and every new site shows up in the `Unsafe`
   CI report.

## 2. Working rules

- **Understand before editing.** Open the definition before using it.
- **Keep changes narrow.** No drive-by refactors or reformatting.
- **Research first, implement second** on anything that touches `fs/`
  behaviour, on-disk format, or the OS-port interface.
- **Test-first where it's cheap.** Tooling code needs real tests; the
  SonarCloud gate wants 80% coverage on new code. Golden outputs pin
  CLI contracts; bless them only with a written reason.
- **Keep docs in sync** in the same commit. Append a terse line to
  `log/devlog.md` (what landed, what is open).
- **Commit after each finished step** and keep the newest section of
  `HANDOFF.md` current as you go (state and exact next step), not only
  at the end. A usage watchdog may stop the session at 80% of the
  5-hour window (see [claude-loop](docs/agents/claude-loop.md); the
  manager may set FIVE_STOP=0.85 only for a session known to be small).
  Leave half-done work uncommitted and list it in HANDOFF; do not stash it.
  The next session continues from the handoff and the working tree.
- **`HANDOFF.md` is not a reference.** It carries only what the next
  session needs: state, half-done work, exact next step, NEED_MANAGER.
  Decisions go to `docs/agents/decisions.md`, a session's own choices to
  `docs/agents/choices.md`, open work and known issues to `docs/gaps.md`,
  findings to the topic doc in `docs/`. No other file may cite HANDOFF as
  where something is recorded. It keeps its newest three sections; git
  history is the archive (decision 2026-12-19).
- **File-size discipline applies to our new code**, not to upstream.
- **Report only what ran.**

## 3. Gates

`cargo xtask ci` and `cargo xtask verify` before every commit,
`scripts/verify.sh [phase]` for the port
([how a change is checked](CONTRIBUTING.md#how-a-change-is-checked)). The CI
port jobs skip with a stated reason if `UPSTREAM` or `patches/` is missing.

A red `main` is fixed before anything else.

## 4. Git

- Commit identity: `Thomas Barth <windwerfer@gmail.com>`, author and
  committer. Never `bot@users.noreply.github.com` or a bot account as
  author. The accepted authors are the table in `xtask/src/hygiene.rs`:
  this one, the owner's commits by hand (`windwerfer`), and Dependabot's
  own pull-request commits (the manager reviews those).
- **AI work is marked by two trailers and nothing else.** Every commit
  an agent makes ends with a blank line and exactly:
  ```
  Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
  Assisted-by: Grok (project management and review)
  ```
  No `Co-Authored-By` AI trailer, no "Generated with" line
  (`.claude/settings.json` turns Claude Code's own off, `cargo xtask
  verify` refuses them).
- Small, focused commits, imperative subject, one topic each. Only
  commit states that pass the gates. Formatting-only and move-only
  changes get their own commit.
- Always non-interactive git (`git --no-pager`, `GIT_PAGER=cat`,
  `GIT_EDITOR=true`).
- **Agents commit; the owner (Thomas) pushes.** Never `git push`, `gh`
  write operations, tags or releases from a Claude session. The owner
  pushes straight to `main` (his decision, no PRs). Never force-push,
  never rewrite pushed history.
- Each session works in its own `git worktree` on its own branch (for
  example under `/var/tmp/<name>/wt`), with `CARGO_TARGET_DIR` outside
  `/workspace`. After gates pass, fast-forward `main` and remove the
  worktree and branch.
- Upstream rebase is a dedicated session. The pin is `UPSTREAM`; record
  it with a dated entry in `docs/agents/decisions.md`.

## 5. Ask the owner first (`NEED_MANAGER`)

Write `NEED_MANAGER` (question, options, recommendation) in the new top
section of `HANDOFF.md`, leave the tree green if you can, and end your
final message with `NEED_MANAGER`. The loop must pause.

Stop and ask before: any write to a real device or enabling the udev
rule; anything that writes to a filesystem; changing `docs/agents/decisions.md`; a new
dependency or licence question; widening the upstream
hook; contacting Kent or commenting on issue #983; any release or tag;
spending money; adding a CI secret or repo setting; destructive git.

Everything else: decide, record the choice in
[`docs/agents/choices.md`](docs/agents/choices.md) (one dated line),
mention it in HANDOFF, keep going.

## 6. Definition of done (one session)

- [ ] One briefed step, then stop. After every finished step, make a
      commit (small, focused, identity in §4) so a usage stop loses at
      most the current step.
- [ ] Gates for this phase passed, or the failure is documented with
      exact commands.
- [ ] `HANDOFF.md` is kept current as you go, and ends with a new top
      section: goal, done, open questions, verify commands, commit SHAs,
      uncommitted half-done files (if any; not stashed), what was tested
      and where, exact next step. Choices go to `choices.md`, owner
      decisions to `decisions.md`, open work to `docs/gaps.md`; HANDOFF
      only points at them. Keep the newest three sections; drop older ones.
- [ ] `log/devlog.md` has a terse append-only line.
- [ ] No `git push`.
- [ ] If blocked, the final message ends with `NEED_MANAGER`.

## 7. How we talk to upstream

Show up with results, not a proposal. Until the manager asks, do not
contact upstream.

## 8. Picking work

Priorities: the spike and measurement first (they decide everything else), then what blocks the
current phase, then breadth.

1. Read [ROADMAP.md](ROADMAP.md) (current focus), then [docs/gaps.md](docs/gaps.md). Take the
   highest-ranked gap nobody is working on, unless the brief names one. Briefs cite gap ids (`G3`)
   and scorecard row ids (`PORT-1-1`), not prose.
2. Check [docs/scorecard.md](docs/scorecard.md) for the `missing` and `partial` rows of your phase.
   Its numbers are measured or marked missing; prefer them to guesses.
3. When your work proves a row, flip it in `scorecard/*.toml` with evidence (a command, a test, a
   commit), run `cargo xtask scorecard`, and commit the regenerated `docs/scorecard.md`. Never write
   a status in a hand-written doc: link the row id instead.
4. Never invent a number. A figure with no measurement behind it is `not measurable yet`
   ([docs/performance.md](docs/performance.md)). Documents carry no hour estimates.
5. Corpus floors and parity numbers only go up. Lowering one is a `NEED_MANAGER` decision.

## 9. Code style

[CONTRIBUTING.md](CONTRIBUTING.md#code-rules) and the bar it links,
[docs/contracts/code-quality.md](docs/contracts/code-quality.md). Rationale goes in `docs/agents/`, not in
comments.

## 10. Progress documents

`ROADMAP.md`, `docs/gaps.md`, `docs/parity.md`, `docs/architecture.md`, `docs/performance.md`,
`docs/hardening.md` and `docs/contracts/*` each carry a status line
(`> **Last reviewed:** D · **Last updated:** D · **Change:** major|minor (summary)`); touch one,
bump it. Only contracts (and `docs/agents/decisions.md`, by its dated entries) keep a
`## Revision history`; git history is the record for the rest. The ROADMAP stage-gate table is
generated from `scorecard/stage-gates.toml` (`cargo xtask roadmap`). **Doc bookkeeping per session
is capped at one HANDOFF section and one devlog entry.** `cargo xtask verify` fails on a missing
status line, a contract without its history row, an inconsistent gap list, a scorecard row naming a
gap that does not exist, a stale `docs/scorecard.md` or a stale stage-gate table. A contract changes only with a dated entry in
`docs/agents/decisions.md` (see [docs/contracts](docs/contracts/README.md)).
