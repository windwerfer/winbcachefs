# Code-quality contract

> **Last reviewed:** 2026-12-13 · **Last updated:** 2026-12-18 · **Change:** minor (Target: pin 66f0d49) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** frozen

## The owner's direction (2026-12-06, verbatim)

"We prefer good code, no shortcuts. Upstream (Kent Overstreet) is an experienced low-level
programmer and will reject sloppy work. Keep the upstream diff minimal and easy to maintain as a
fork. But when a slightly larger upstream change gives a clearly better design that is easy to
watch, take the better design. Rewriting something beats keeping messy code."

This is the bar for every change, and the bar for judging what is already there.

## Scope

| Code | Rules that apply |
|---|---|
| Our own code: `crates/`, `xtask/`, `fuzz/`, `scripts/` (incl. `scripts/corpus/`), `.github/workflows/` | this contract |
| `os/windows_user/` and every file the patch series adds | this contract, and upstream's `AGENTS.md` (upstream wins where they differ) |
| Upstream files the series edits | upstream's style; this contract only for the lines we change. Never tidy, reformat or re-comment an upstream file |

## Rules

1. **No shortcuts.** A shortcut is any of these:
   - *Copy-paste* of upstream code (a file or a function copied and edited instead of reused). Reuse
     upstream through `#[path]`, a `sys` shim or a small upstream hook; never fork a file.
   - *Duplicated logic* in our own code: one job, one place.
   - *Hacks and workarounds without a recorded reason.* A workaround is allowed when the reason is
     written down (in docs/agents, a gap, or a decision) and the code links to it if a reader would
     otherwise "fix" it.
   - *TODO-papering*: a `TODO`, `FIXME`, a stub that pretends to work, or a silently skipped test in
     place of the work. Open work is a gap in docs/gaps.md; a stub fails loudly
     ([os-backend](os-backend.md) rule 2).
   - *Overly broad `unsafe`*: an `unsafe` block wider than the one FFI call or raw-pointer operation
     that needs it, or `unsafe` where a safe API exists.
   - *Ignored errors*: `let _ =`, `.ok()`, `unwrap_or_default()` or a discarded exit status where the
     failure means something. Ignoring is allowed only where failure is harmless, and then the
     reason is obvious from the code or stated once.
   - *Magic numbers*: a literal whose meaning is not obvious at the site; name it once.
2. **Minimal upstream diff, with one exception.** Edits to upstream files stay as small as the job
   allows, cfg-only where possible, and live in the patches that open the series, one subject each,
   none of which adds a file ([layout](../agents/layout.md#the-shape-of-the-series)). When a slightly larger upstream edit
   gives a clearly better design that is easy to watch on a rebase (for example a `sys` shim instead
   of copied modules), take it. Each such exception gets a dated entry in
   [decisions.md](../agents/decisions.md) saying what it costs upstream and why it is better.
3. **Rewrite rather than keep messy code.** When a change finds messy code it depends on, it fixes
   or rewrites it in its own commit, or records it in
   `docs/agents/shortcut-audit.md` with a proposed fix.
4. **Comments.** No comments in code unless truly necessary or clearly helpful: a non-obvious
   invariant, the safety argument for an `unsafe` block, or a link to the upstream behaviour being
   mirrored. A comment never restates the code, narrates history ("used to", "now", "slice 3") or
   holds design discussion. Notes, rationale and design discussion go in `docs/agents/` (decisions.md
   or the topic document), not in the code. Module headers (`//!`) say what the module is for and
   how it differs from the Linux port, in a line or two, as upstream's do. This rule covers our own
   code and the files the series adds, never upstream files.
5. **Errors are handled where they mean something.** Our crates return `Result` with a message
   that says what to do next (AGENTS.md 9); the port maps Windows errors to errnos in one function.
6. **Gates enforce what they can** (rustfmt, clippy with the workspace lints, the unsafe report);
   the rest is review: the shortcut audit (`docs/agents/shortcut-audit.md`) and the
   quality review (`docs/agents/quality-review.md`).

## How a change is judged

Ask, in order: would upstream take this file as it is; is there one place for each job; does every
comment earn its line; could a reader find the reason for every workaround. A "no" is a finding.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-13 | minor | Rule 2: edits to upstream files live in the patches that open the series, one subject each (was: all in patch 0001) |
| 2026-12-06 | major | First version: the owner's direction, the shortcut list, the better-design exception, the comment rule |
