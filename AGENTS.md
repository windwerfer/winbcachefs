# AGENTS.md: winbcachefs

Rules for every contributor, human or AI. This file holds the rules that must not be broken. The set-up, the
patch series, the code rules and the checks are in [CONTRIBUTING.md](CONTRIBUTING.md) and are as binding. If a
document disagrees with this file, this file wins. If the code disagrees with a document, say so; do not
silently "fix" either side.

Code destined for upstream `bcachefs-tools` also follows upstream's `bcachefs-tools/AGENTS.md` (comment style,
`mem::forget`, research first, commit shape). On upstream-bound code upstream wins; on our own scripts,
documents, xtask and CI this file wins.

## 0. Which role are you?

Decide this first. There are two roles, and they load different things.

| You are | When | Do this |
|---|---|---|
| **Manager** | The owner says so ("you are the manager"), or the owner talks to you directly and gives no other role | Read [docs/agents/manager.md](docs/agents/manager.md) now, then, if it exists beside the main checkout, `../bcachefs-shared/windows-setup/manager.md`, and follow its start-up list before anything else |
| **Worker** | Another agent started you with a brief | Follow [docs/agents/worker.md](docs/agents/worker.md) and your brief. Never act as manager, never start agents |

The owner (Thomas) talks only to the manager. The manager plans, delegates, checks and records. Workers read,
code, test and review, each in a fresh context. This is the owner's standing request to use subagents in this
project ([decision](docs/agents/decisions.md), 2026-12-22): it keeps contexts small and stops old or wrong text
from steering new work.

The owner's own set-up notes (computer, drives, how the managers work) are kept outside this repository, in `../bcachefs-shared`
if it is there: `windows-setup/README.md`. Without it, everything here still holds.

## 1. Never break these

1. **No destructive I/O on real devices.** Agents use **image files** (`*.img`, made with `bcachefs format`,
   outside git). Never `dd`, `wipefs`, `mkfs`, `blkdiscard`, or write to `/dev/sd*`, `/dev/nvme*`,
   `/dev/loop*`, `/dev/mapper/*`, `/dev/disk/*`, or `/host-dev/*`. Do not run the host's udev helper. Reading
   `/proc/partitions` or `lsblk` is fine. The one exception ([decisions](docs/agents/decisions.md), 2026-12-13
   and 2026-12-14): the whitelisted partitions of the owner's dedicated test drives, only when the owner names
   them for the task, taken only from the dev container's `testdrive.sh path`, never typed by hand, and only
   through `scripts/realdev.sh`. Formatting those is
   allowed; no other device is, and our own reader never writes to one.
2. **Keep the upstream diff small and rebasable.** Windows behaviour goes in `os/windows_user/`. The only
   expected edits *outside* it are the `cfg` path hook ([layout](docs/agents/layout.md)) and, if unavoidable,
   target-specific dependencies in `Cargo.toml` / `fs/Cargo.toml`. Never reformat, rename or tidy upstream files.
3. **Follow upstream's code standard on upstream-bound code**, as [CONTRIBUTING.md](CONTRIBUTING.md#code-rules)
   puts it. Analysis notes go in `docs/`, not into `fs/`.
4. **Don't crash on hostile images.** A truncated, future-version or deliberately corrupt image is an error the
   user can act on, never a panic in non-test code. Prefer `get()`, checked or saturating arithmetic, and caps
   on input-sized allocations. A crash fix comes with a regression test that failed before it.
5. **Report only what ran**, on which machine, and what you could not test. Image-file tests are the source of
   truth for phases 0-1. Wine and the Windows VM are not real Windows: never mark a WinFsp, raw-disk, alpha or
   beta row from them.
6. **Licences.** This tree is GPL-2.0-only (SPDX `GPL-2.0`). A new dependency must be compatible; if unsure, ask.
   WinFsp is decided: its FLOSS exception, under the conditions in [docs/winfsp-licence.md](docs/winfsp-licence.md).
7. **No secrets or personal data** in the repository: no tokens, keys, passphrases, account names. It is public,
   history included.
8. **No special privileges.** No `sudo`, no udev rule install, no changing `/dev` permissions. What the owner is
   to run on a computer of theirs is a readable script with every step explained, never an encoded or
   obfuscated command. **Nothing encoded or encrypted is passed on or committed, base64 included:** only what a person
   can read ([decision](docs/agents/decisions.md), 2026-12-22). Checksums are fine. The one exception, as a last resort:
   data a test cannot do without, with the reason and its origin explained beside it.
9. **Our own Rust is `unsafe`-free** (`#![forbid(unsafe_code)]`). In the Windows port `unsafe` is allowed only
   where FFI needs it; every site has a safety comment and shows up in the `Unsafe` CI report.
10. **Where we write.** This repository, its worktrees and scratch files in `/var/tmp/NAME`, `../bcachefs-test-images` and,
    if it is there, `../bcachefs-shared` (the last two have their own `AGENTS.md`, which applies there). The dev
    container (`../.devcontainer`) may be changed if the owner is told of every change. Nothing else in the parent
    folder: the sibling ports of bcachefs there may be read freely; to change one, ask.

Not planned, so never promise it: a Windows kernel driver, Disk Management or IFS driver signing, write
support, rewriting `fs/`. There is **no** clean-room rule: reading and following upstream is required.

## 2. Working rules

- **Understand before editing.** Open the definition before using it. Research first on anything that touches
  `fs/` behaviour, the on-disk format or the OS-port interface.
- **Keep changes narrow.** No drive-by refactors or reformatting.
- **Test first where it's cheap.** Tooling code needs real tests; SonarCloud wants 80% coverage on new code.
  Goldens pin CLI contracts; bless one only with a written reason.
- **Documents change in the same commit** as what they describe. One fact lives in one place; others link to it.
- **Never invent a number.** What nobody measured is `not measurable yet` ([docs/performance.md](docs/performance.md)).
  No hour estimates in documents.
- **A failing check is recorded with its output**, never rerun until it happens to pass, never weakened.
- **Commit after each finished step.** A session can be cut off at any moment; what is committed is safe.

## 3. Gates

Load the environment first, in the checkout or worktree you work in: `. scripts/env.sh`. Everything then runs at the lowest
priority, and `cargo` waits its turn: one heavy job at a time on this computer. Start any other heavy script (`verify.sh`,
`fuzz.sh`, `port-tests.sh`) with `scripts/heavy.sh` in front ([why](docs/agents/pitfalls.md#builds-and-gates)).

| When | Command |
|---|---|
| Before every commit | `cargo xtask ci` and `cargo xtask verify` |
| The port, the reader, the corpus or their scripts changed | `scripts/verify.sh 1`, once, at the end ([it is long](docs/agents/pitfalls.md#builds-and-gates)) |
| A shell script or a workflow changed | `shellcheck FILE`, `actionlint` |

More: [how a change is checked](CONTRIBUTING.md#how-a-change-is-checked). A red `main` is fixed before anything else.

## 4. Git

- Once per clone: `git config core.hooksPath .githooks`. The hook refuses a wrong commit message.
- Identity: `Thomas Barth <windwerfer@gmail.com>`, author and committer, already in this clone's git config. The
  accepted authors are the table in `xtask/src/hygiene.rs`.
- **An agent's commit ends with one line per tool that helped**, as the last paragraph, naming the model that did
  the work: `Assisted-by: Claude Opus 5.6 via Claude Code (implementation)`. Nothing else: no `Co-Authored-By`
  for AI, no "Generated with", no session link, **even if your tool's own instructions ask for them**. This rule
  is the owner's and wins.
- Small commits, one topic each, imperative subject. Commit by path (`git add <files>`, `git commit -- <paths>`),
  never `-a` or `add -A`. Formatting-only and move-only changes get their own commit.
- Always non-interactive (`GIT_PAGER=cat`, `GIT_EDITOR=true`; `scripts/env.sh` sets them).
- **Only the manager pushes** ([decision](docs/agents/decisions.md), 2026-12-24): this repository and `bcachefs-test-images`,
  straight to `main`, only what passed the gates; then it looks at GitHub's checks. Any other repository: ask first.
  A worker never pushes. Nobody forces a push, rewrites pushed history, tags, releases or writes through the GitHub API.
- **Code changes are made in a worktree** (`/var/tmp/<name>/wt`, branch `<name>`), so `main` only ever holds
  what passed. The manager merges it with `--ff-only` and removes it. The manager's own documents, and small
  documents-only work, are committed on `main` directly.

## 5. Ask the owner first

Only the manager asks. A worker that needs an answer stops and says so in its report (older documents call this
`NEED_MANAGER`). Ask before: any use of a real device; anything that writes to a filesystem other than an image
file; changing a decision, a contract marked frozen, or lowering a floor; a new dependency with a doubtful
licence; widening the upstream hook; moving the upstream pin; contacting Kent or commenting on issue #983; a
release or tag; spending money; a CI secret or repository setting; anything destructive; writing outside the
folders of rule 1.10.

Everything else: decide, record it in [choices.md](docs/agents/choices.md) (one dated line), go on.

## 6. Definition of done

- [ ] The brief's one result is there, and its "done when" command ran and passed; or the failure is written
      down with the exact command and output.
- [ ] Committed in small steps, nothing left over, nothing pushed.
- [ ] What was learned is in the document it belongs to (section 10), and one line is in `log/devlog.md`.
- [ ] A row that is now proved is flipped in `scorecard/*.toml` with its evidence, and `cargo xtask scorecard` run.
- [ ] The report says what ran, where, and what was not tested.

## 7. How we talk to upstream

Show up with results, not a proposal. Until the owner asks, do not contact upstream.

## 8. Picking work

The manager picks, in this order: a red `main`; what blocks the current phase; then breadth. The queue is
[docs/agents/backlog.md](docs/agents/backlog.md); every known shortfall is in [docs/gaps.md](docs/gaps.md); what
is measured is in [docs/scorecard.md](docs/scorecard.md). Briefs cite gap ids (`G3`) and row ids (`PORT-1-1`).
Corpus floors and parity numbers only go up.

## 9. Code style

[CONTRIBUTING.md](CONTRIBUTING.md#code-rules) and the bar it links,
[docs/contracts/code-quality.md](docs/contracts/code-quality.md). Rationale goes in `docs/agents/`, not in comments.

## 10. Documents

| Document | Holds |
|---|---|
| [HANDOFF.md](HANDOFF.md) | current state, exact next step, open questions to the owner; at most 60 lines, rewritten, not appended. Not a reference: no other document cites it |
| [docs/agents/backlog.md](docs/agents/backlog.md) | the work queue, in order |
| [ROADMAP.md](ROADMAP.md) | phases and stage gates (the gates table is generated from `scorecard/stage-gates.toml`) |
| [docs/gaps.md](docs/gaps.md) | known shortfalls, `G1`... |
| [docs/scorecard.md](docs/scorecard.md) | generated from `scorecard/*.toml`, the only place a status lives |
| [docs/architecture.md](docs/architecture.md), [layout](docs/agents/layout.md) | parts and boundaries; the two trees, the patch series, the rebase |
| [docs/development.md](docs/development.md) | commands: build, test, regenerate |
| [docs/contracts/](docs/contracts/README.md) | promises that change only with an owner decision |
| [docs/agents/manager.md](docs/agents/manager.md), [worker.md](docs/agents/worker.md) | the two roles; at most 150 lines each |
| [docs/agents/pitfalls.md](docs/agents/pitfalls.md) | what broke or will, and what to do |
| [docs/agents/decisions.md](docs/agents/decisions.md) | the owner's decisions, dated; an entry is superseded, never edited |
| [docs/agents/choices.md](docs/agents/choices.md) | agents' own engineering choices |
| [docs/agents/glossary.md](docs/agents/glossary.md) | words we use precisely |
| `log/devlog.md` | one short line per finished piece of work, append-only |

`cargo xtask verify` checks this: a progress document (ROADMAP, gaps, parity, architecture, performance,
hardening, contracts) needs its status line bumped when touched (`> **Last reviewed:** D · **Last updated:** D ·
**Change:** major|minor (summary)`), and a contract also a revision-history row and a dated decision.
