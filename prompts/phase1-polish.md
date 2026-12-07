# Task: phase 1 polish: the quality-review and shortcut-audit findings (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool.

An interactive `claude rc` session may use this same folder. Leave uncommitted changes you did not
make alone and mention them in HANDOFF. Do not kill other processes or tmux sessions.

**This session runs under a usage watchdog and may be stopped at any moment.** Commit after every
finished step, in small logical commits; keep the top HANDOFF.md section current (done, state,
exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not
manage usage yourself and do not touch scripts/run-gated.sh. Doc bookkeeping is capped: edit the
one top HANDOFF section (do not add sections) and add one devlog entry; no revision tables.

## Rules (they decide every judgment call)
Read docs/contracts/code-quality.md first and follow it: good code, no shortcuts; the upstream diff
stays minimal and easy to carry as a fork; a slightly larger upstream change that gives a clearly
better design that is easy to watch is taken, and recorded in docs/agents/decisions.md; rewriting
beats keeping messy code; comments only where truly necessary or clearly helpful (a non-obvious
invariant, a safety argument for `unsafe`, a link to the upstream behaviour mirrored), rationale
goes to docs/agents, and none of this touches comments in upstream files. Identity "Thomas Grok
Bot Barth <windwerfer@gmail.com>", no AI attribution. NEED_MANAGER only for a real new question.

## Read first
The top HANDOFF.md section, docs/agents/quality-review.md and docs/agents/shortcut-audit.md (these
are the work list: ids H1-H3, M1-M8, L1-L11, U1-U5, D1-D13, W1-W6, E1-E7), AGENTS.md,
docs/agents/{claude-loop,decisions,layout}.md, scripts/{apply-patches,export-patches,verify}.sh,
patches/. Environment, local gates and the series workflow are the same as in
prompts/phase1-slice3b.md: edit upstream-side code only in the gitignored bcachefs-tools/ clone on
branch windows-user, commit there, `scripts/export-patches.sh`, and re-check
`scripts/apply-patches.sh` on a fresh clone at the pin. The current fresh-apply tree is
0b40ed3d612a035dfaf165a76df346e638aa1f28 (before this session's series changes). Use
CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target, WINEPREFIX=/var/tmp/bcw/wineprefix,
WINEDEBUG=-all, CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine; the Linux oracle is
/var/tmp/bcw/oracle-target/release/bcachefs; images under /var/tmp/bcw/images/corpus-verify.

## Scope, in this order, one commit per finished step
1. **Quality review H1-H3** (the first things a reader of the series sees):
   - H1: the stale comments in `fs/Cargo.toml` that the Cargo-tables patch left behind.
   - H2: patch 0003 has no body and 0005 undoes it. Fold them so the series is clean (rewrite the
     clone's `windows-user` branch with an interactive-free rebase/autosquash or by rebuilding the
     patch commits; keep the old branch under a new name like `windows-user-v2` for safety), give
     every patch a proper message (also rewrap the 0005 message, M6), re-export, and make sure a
     fresh apply at the pin builds: Linux and `x86_64-pc-windows-gnu`, engine tests native and
     under Wine. State the new fresh-apply tree hash in the commit message; the tree must equal
     the current one unless a later step in this brief changes code.
   - H3: the two `Path`-to-bytes conversions that use `to_string_lossy` (`fs/mod.rs`
     `path_to_cstr`, `os/linux_kernel/file.rs` `read_file`, see the review): make them lossless on
     Windows (unpaired UTF-16 surrogates must survive, for example WTF-8 via `OsStrExt`/
     `encode_wide` handling, or an error rather than a changed path if lossless is not possible
     without a larger upstream change; decide under the contract and record it), with tests for
     non-UTF-8 and unpaired-surrogate paths (native Linux bytes, Windows paths under Wine).
2. **Shortcut audit U1-U3:**
   - U1: make the CI `unsafe` report apply the patch series (`scripts/apply-patches.sh`) and scan
     the port (`os/windows_user`, the new files), so TOOL-3 is true again; run actionlint.
   - U2: the commit-identity gate in `xtask/src/verify.rs` must fail, not note, if `git log` over
     an explicit range fails.
   - U3: the floors "only go up" gate in `xtask/src/floors.rs` must fail on any error reading the
     base floors, and skip only when the file is absent at the base.
   - Add tests for each (a failing git command, an unreadable base).
3. **Quality review M1, M6-M8 and the small ones** (L1-L3, L5, L6, L10) as time allows: M1 roadmap
   words in upstream-bound comments (state the behaviour and reason, not our plan); M6 is folded
   with H2; M7 the unused-dependency warnings of the Windows build; M8 `read_bio`'s tuple match and
   `read_at`'s `Err(None)` EOF marker. Then the remaining audit items U4, U5 and the `W`/`E`
   small ones that are clearly small.
4. **D1/D2 only if the better-design exception applies cleanly** (D1: `WaitOnAddress`/QPC written
   twice in `futex.rs` and `sys.rs`; D2: `os/windows_user/prompt.rs` copies items from
   `fs/util/prompt/userspace.rs`): do it only if the change is a small, easy-to-watch upstream edit
   or a pure windows_user de-duplication; record the exception in decisions.md (D1, D2 each); if
   it would widen the upstream diff beyond that, leave it open and say why in the audit.
5. **Update the docs**: mark every fixed finding as fixed (commit id) in
   docs/agents/quality-review.md and docs/agents/shortcut-audit.md, leave open ones open with the
   reason, update docs/gaps.md or the scorecard rows only where a row's evidence changed.

## Local gates before each commit that touches code, and before you finish
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`,
`actionlint` if workflows changed, native and Wine engine tests, bcw clippy and tests (native and
Wine), the corpus differential (>= 15 images and 10469 checks; run `scripts/verify.sh 1`'s steps
without its hostile stage, or the stages script the last session used), a fresh apply at the pin
that builds. If the engine-side series changed meaningfully, say so in HANDOFF so the manager
reruns the hostile run (do not start it yourself unless it is the last thing left and the budget
allows; the command is in HANDOFF).

## Finish
Top HANDOFF.md section: Done (per item, with commit ids), Open, Verify (numbers), Commits, Next
step; one devlog entry. Do not push. Final message: items done, partial, open; the fresh-apply
tree hash; any real question as NEED_MANAGER.
