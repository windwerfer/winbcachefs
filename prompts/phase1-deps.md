# Task: phase 1 dependency check: are the dependencies we add ourselves up to date? (one short session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. This is the one task where the network is wanted: cargo may fetch from crates.io
(`cargo update`, `cargo search`, `cargo outdated` if installed, `cargo audit`, `cargo deny`); no
other web access.

**This session runs under a usage watchdog and may be stopped at any moment.** Commit after every
finished step; leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not
manage usage yourself and do not touch scripts/run-gated.sh. Doc bookkeeping is capped: edit the
top HANDOFF.md section only and add one devlog entry; no revision tables.

## Rules
docs/contracts/code-quality.md applies (minimal upstream diff, no shortcuts, comments only where
necessary). Identity "Thomas Grok Bot Barth <windwerfer@gmail.com>", no AI attribution. The
permissive-licence rule of decisions.md applies to every new or updated crate (check each updated
crate's licence against deny.toml; `cargo deny check`). NEED_MANAGER only for a real new question.

## Read first
The top HANDOFF.md section, docs/agents/decisions.md (dependency and licence decisions), deny.toml,
Cargo.toml and Cargo.lock of the workspace, crates/*/Cargo.toml, xtask/Cargo.toml, fuzz/Cargo.toml,
scripts/{apply-patches,regen-lock-patch,export-patches}.sh, patches/ (above all the last patch,
0010: Cargo tables and Cargo.lock) and docs/agents/layout.md. Environment as in
prompts/phase1-polish.md (CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target, WINEPREFIX=/var/tmp/bcw/wineprefix,
WINEDEBUG=-all, CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine).

## Scope
"The dependencies we add ourselves" are: every crate in this repository's own workspace
(`crates/bcw`, `crates/bcw-core`, `xtask`, `fuzz`, with their Cargo.lock files) and the workspace
additions in patch 0010 (the Windows target tables and the lockfile lines they add to the clone's
`fs/Cargo.toml` and Cargo.lock). Upstream's own pinned dependencies are left alone, unless one of
them has a security advisory (`cargo audit` and `cargo deny check advisories` in the applied clone):
then say so and, if the fix is a minimal lockfile bump, make it as its own commit.

1. **List the outdated ones.** For each of our direct dependencies (and the ones 0010 adds), the
   locked version, the latest released version, whether the latest is semver-compatible with the
   requirement, its licence, its MSRV against `rust-toolchain.toml` (1.100.0), and whether it
   has advisories. Put the table in docs/agents/dependencies.md (a new document, no revision table).
2. **Update where safe**, one commit per crate or tight group:
   - safe = semver-compatible (or a major with a trivial API change you fix), permissive licence,
     MSRV ok, builds and passes the gates; the lockfile change is minimal (`cargo update -p NAME
     --precise VERSION`, not a blanket `cargo update`);
   - for anything that touches the patch series (0010 or windows target tables in the clone):
     make the change in the clone's `windows-user` branch, regenerate the lock patch with
     `scripts/regen-lock-patch.sh`, re-export, and re-check that `scripts/apply-patches.sh` applies
     on a fresh clone at the pin and builds; state the new fresh-apply tree hash in the commit
     message;
   - gates after each: `cargo xtask ci`, `cargo xtask verify`, `cargo deny check`, `cargo audit`,
     bcw clippy and tests (native and Wine), the Windows engine build and the Wine engine tests if
     the series changed, the corpus differential (>= 15 images, 10469 checks).
3. **Document what you skip**, deliberately, in docs/agents/dependencies.md: each skipped update,
   the version, and why (breaking API, MSRV, licence, an upstream pin we must match, no benefit,
   not safe to verify under Wine). Open questions that are real go in HANDOFF as NEED_MANAGER.

## Finish
Top HANDOFF.md section updated, one devlog entry. Do not push. Final message: crates updated (old
to new), crates skipped and why, advisories found, the fresh-apply tree hash if the series changed.
