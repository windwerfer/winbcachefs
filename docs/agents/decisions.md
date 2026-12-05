# Decisions

Dated, append-only. Newest first. Do not reopen an entry without a new
one that supersedes it. Agents may *propose* a decision in HANDOFF;
only the owner (Thomas) or the manager recording his answer may add a
frozen entry here.

Entries below were proposed in the 2026-12-05 research session and
adopted by Thomas the same day.

## 2026-12-05 (adopted): Claude Code does the programming; the manager pushes to main

Claude Code writes the code in headless sessions (see
`docs/agents/claude-loop.md`) and may commit locally with the identity in
AGENTS.md. The manager pushes over HTTPS with
`env -u GITHUB_TOKEN git push origin HEAD:main`. Thomas decided: push
straight to `main`, no pull requests. No force-push, no rewritten pushed
history, no tags or releases from an agent session. Repository:
https://github.com/windwerfer/winbcachefs.

## 2026-12-05 (adopted): image files until phase 2

Phases 0–1 use disposable `*.img` files only. A real USB / SSD and the
devcontainer udev rule wait for a read-only WinFsp mount on a dedicated
scratch drive, on Thomas's machine, with an explicit go-ahead.

## 2026-12-05 (adopted): GPL-2.0, no clean-room

The project is derived from bcachefs-tools and is GPL-2.0 (not
or-later, matching upstream SPDX). Reading upstream is required.
MirrorWire's clean-room rule does not apply here.

## 2026-12-05 (adopted): userspace port, not a kernel driver

The Windows work is a userspace OS port (`os/windows_user`) plus, in
phase 2, a FUSE-style mount (WinFsp or a licence-compatible
equivalent). No IFS/kernel driver, no Disk Management integration as a
goal.

## 2026-12-05 (adopted): two-tree layout, bcachefs-tools fork branch for port code

Control plane in this repo (winbcachefs). Port code on a `windows-user`
branch of a bcachefs-tools fork (submodule or sibling clone at
`bcachefs-tools/`). The upstream hook is a `cfg` path in `fs/mod.rs`
plus target-specific Cargo deps. See `LAYOUT.md`.

## 2026-12-05 (adopted): read-only first; write support later and experimental

Write support is out of scope until the read-only image reader and a
read-only mount are useful. When it starts, it is experimental and only
on scratch images or owner-named scratch devices.

## 2026-12-05 (adopted): Wine for phase 1, real Windows VM for phase 2

`cargo test --target x86_64-pc-windows-gnu` may run through Wine on this
box. WinFsp is a Windows kernel driver; Wine cannot host it. Phase 2
needs a headless Windows VM (QEMU + KVM, SSH, disk or image passed
through) on a machine with enough disk.

## 2026-12-05 (adopted): WinFsp licence must be checked before phase 2

WinFsp is commonly GPLv3-licensed, and this tree is GPL-2.0-only.
Linking them may be incompatible. Before writing a mount layer, confirm
the licence (or use a Windows-native API such as ProjFS / Cloud Filter,
or a process boundary). If unclear, `NEED_MANAGER`.

## 2026-12-05 (adopted): commit identity and no AI attribution

Author: `Thomas Grok Bot Barth <windwerfer@gmail.com>`. No
`Co-Authored-By` AI trailers, no "Generated with" lines.
`.claude/settings.json` sets `includeCoAuthoredBy: false` and empty
attribution strings.
