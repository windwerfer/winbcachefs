# Task: G11, unlock passphrase-locked bcachefs filesystems on Windows (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner pushes). Do not touch /vm. Never sudo, never install system packages. No web tool beyond what
scripts/apply-patches.sh and cargo need (https fetch works).

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short
wrap-up resume). So: commit after every finished step, in small logical commits; keep the top
HANDOFF.md section current as you go (Done, State, exact next step); leave half-done work uncommitted
and listed in HANDOFF; never `git stash`. Do not manage usage yourself and do not touch
scripts/run-gated.sh. Doc bookkeeping is capped: add one new top HANDOFF.md section for this task (do
not add more) and one devlog entry; no revision tables beyond what the contracts' own rules require. The
weekly usage cap is 0.40, so be economical: no long exploratory reading, no re-running a slow step
you already have a result from.

## Rules (they decide every judgment call)
Read docs/contracts/code-quality.md first and follow it: good code, no shortcuts; the upstream diff stays
minimal and easy to carry as a fork; a slightly larger upstream change that gives a clearly better
design that is easy to watch is taken and recorded in docs/agents/decisions.md; comments only where
truly necessary (a non-obvious invariant, a safety argument for `unsafe`, a link to the upstream
behaviour mirrored); rationale and notes go to docs/agents. Identity "Thomas Grok Bot Barth
<windwerfer@gmail.com>", no AI attribution in commit messages. NEED_MANAGER only for a real new
question (write question, options, recommendation in HANDOFF and end your final message with it).
Do not invent results: whatever still does not work is recorded as a gap, not faked or skipped silently.
A passphrase, a derived key or a decrypted master key must never reach a log, an error message, a test
output, a manifest or the repository; secret buffers are zeroized (`Zeroizing`, as upstream does).

## Owner approval and the device boundary (read AGENTS.md section 1.1 and decisions.md 2026-12-13)
Real-device tests are approved on the whitelisted test partitions /dev/bcachefs-test2..4 only,
destructive there only. Get device paths **only** through scripts/realdev.sh (it takes partition
numbers, hands out paths from .devcontainer/testdrive.sh, and refuses everything else). Never type a
/dev/sdX, never touch /vm, never write a device any other way. Our own reader never writes (SAFE-1).
Only partition 4 is needed here.

## Goal
Today `bcw.exe` cannot unlock a passphrase-locked filesystem: every command exits 4 with
`no_encryption_key` ("no console prompt on Windows yet"). Make it work, equal to Linux: a filesystem
formatted `--encrypted` with a passphrase reads **byte-identical** to the manifest and to the Linux oracle
(show-super, list -R, cat, export), on images, and on the SD-card partition under Wine. A wrong
passphrase must be refused cleanly (an exit code in bcw's clean set, no panic, no secret in output).
Gap G11 in docs/gaps.md is the record of what is missing; `os/windows_user/keyring.rs` is a stub that
never finds a key, `os/windows_user/prompt.rs` is a stub whose `read_passphrase` returns "no console prompt
on Windows yet" and whose `read_secret_line` is `unimplemented!`.

## Environment in this container (differs from the cloud box)
- The repository is /workspaces/winbcachefs. bcachefs-tools/ is a gitignored clone on branch windows-user
  (the series applied at the pin). Edit upstream-side code only in that clone, commit there, run
  `scripts/export-patches.sh`, commit patches/ here, and re-check a fresh apply at the pin (clone to a temp
  dir under /var/tmp). The clone is scratch, the repository's patches/ are the source of truth.
- Variables: CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target (never under /workspaces),
  WINEPREFIX=/var/tmp/bcw/wineprefix (create with `wine wineboot --init`), WINEDEBUG=-all,
  CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine; the repo pins the toolchain.
- **/var/tmp is a new, empty volume** (the container was rebuilt): /var/tmp/bcw (the pinned oracle
  worktree, the oracle build, the Wine prefix), the cargo target dir and the lz4/gzip writer are all gone.
  Rebuild what you need, once, as docs/development.md says (oracle: pinned worktree at
  /var/tmp/bcw/upstream-pin, `CARGO_TARGET_DIR=/var/tmp/bcw/oracle-target RUSTUP_TOOLCHAIN=1.100.0 cargo build --release`;
  writer: scripts/corpus/build-writer.sh). Oracle binary: /var/tmp/bcw/oracle-target/release/bcachefs.
  Everything rebuildable goes under /var/tmp. A stray untracked install.cmd in the repo root is not ours:
  leave it alone, do not add or delete it.

## Read first (briefly)
The top HANDOFF.md section, AGENTS.md, docs/contracts/{code-quality,os-backend,test-images}.md, docs/gaps.md G11,
scorecard/realdev-results.toml (the dev-encrypted and dev-encrypted-nopass cases), docs/agents/decisions.md
(the two newest entries and the D2 note), scripts/corpus/corpus.py and scripts/corpus/realdev.py (rows, build,
check, the manifest approach). In the clone: os/windows_user/{prompt,keyring}.rs, os/linux_user/keyring.rs,
src/key.rs, fs/util/prompt/userspace.rs, fs/data/checksum.rs, src/wrappers/fs.rs, src/commands/mount.rs;
and how the Linux `bcachefs` CLI obtains a passphrase (interactive prompt, `--passphrase_file`,
stdin when not a terminal, any environment variable, `unlock` / keyring caching). **Find the real behaviour at
the pin and mirror it**; do not guess.

## Scope, in this order, one commit per finished step
1. **Set up**: apply the series at the pin, rebuild the oracle, writer, bcw.exe and the Linux bcw, and confirm the
   existing differential still passes on one or two image rows.
2. **Writer for a passphrase-locked fixture.** Upstream's `format --encrypted` with a passphrase ignores `--source`
   (G11), so something else must fill the filesystem. Decide sensibly; the preferred route to try first is: oracle
   `format --encrypted --no_passphrase --source` (content, manifest as for every row), then the oracle's own offline
   `set-passphrase` (or whatever the pinned CLI calls it) to lock it, from a passphrase file. Check that it works
   on an unmounted image and device. If the CLI cannot do that, find the next best thing (a fixture approach, a small
   writer) and say why. The passphrase of the fixtures is a fixed, obviously-test string kept in the corpus script (it
   protects nothing real). Record the decision in docs/agents/decisions.md as a new dated entry.
3. **The unlock path in os/windows_user** (minimal upstream diff, nothing outside os/windows_user and the series' own
   hooks if at all possible):
   a. `read_secret_line` / `read_passphrase` / `Prompt::detect`: a console prompt with echo off (ReadConsole with the
      echo flag cleared and restored, also on error), and **non-interactive input** matching Linux: when stdin is not a
      console, read the passphrase from stdin as upstream does, plus the file option(s) upstream's reading commands
      support. A wrong passphrase gives the same retry/refusal as upstream. FFI stays in os/windows_user (the crates are
      unsafe-free, AGENTS.md 1.9); every `unsafe` block gets its safety comment and an entry in the unsafe report.
   b. `keyring.rs`: what the upstream unlock path needs from a keyring on Windows. Prefer the smallest honest design
      (e.g. a per-process store, the key lives only as long as the process, never written to disk) over Credential
      Manager/DPAPI; record the choice and why in docs/agents/decisions.md. No persistent caching of secrets.
   c. Key derivation (scrypt) and ChaCha20/Poly1305 must come out equal to Linux; check that the crates they need
      build for x86_64-pc-windows-gnu and add nothing unvetted (cargo deny/audit gates stay green; dependencies.md).
   Tests that run natively where possible (unit tests in os/windows_user behind the existing Wine test setup).
4. **Image differential rows**: add encrypted-with-passphrase rows to scripts/corpus/corpus.py (at least: one plain
   chacha20_poly1305 row; one with compression; one with a bigger tree if cheap) so bcw.exe under Wine, supplied
   with the passphrase non-interactively, equals the manifest and the oracle (checks counted as for the other rows).
   Also: a wrong passphrase is refused cleanly; no passphrase and no terminal is refused cleanly as today. Keep the
   existing 15 images and 10469 checks green.
5. **Interactive path evidence**: show that the echo-off console path works as far as is testable here (Wine's
   console, a pty, or a unit test of the mode flags); say honestly what is only verified on real Windows (keep W13
   "no"). Do not fake a console.
6. **Real device case** (cheap, one partition): extend scripts/realdev.sh/realdev.py so the dev-encrypted case builds the
   locked fixture on partition 4 (step 2's route) and bcw.exe under Wine unlocks and reads it equal to the manifest
   and the oracle, with the usual evidence that the partition did not change under our reader (write counter, first and
   last GiB sha256). Keep the existing case that proves the refusal without a passphrase. Run `scripts/realdev.sh selftest`
   then only the dev-encrypted case (erases partition 4 only; a few minutes). If it turns out not cheap, record why and
   skip, do not run the 45-minute full set.
7. **Honest records**: scorecard rows (flip only what the evidence proves; under Wine), docs/gaps.md G11 (status, what
   is left: real-Windows console, persistent key caching, anything else you found), docs/parity.md (encryption),
   ROADMAP.md (progress-log entry for 2026-12-13, W-row evidence text; `cargo xtask roadmap`), the realdev results
   TOML, docs/development.md for the new commands, and the top HANDOFF.md section.

## Local gates before each commit that touches code, and before you finish
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`, native and Wine engine
tests (same skips as scripts/verify.sh; the last run had native 138 and Wine 155, now plus your new ones), bcw
clippy and tests (native and Wine), the corpus differential over **all** image rows (>= 15 images and 10469 checks
as before, plus the new rows; the whole differential once at the end), and, since patches/ changes, a fresh apply of
the series at the pin that builds for Linux and x86_64-pc-windows-gnu. The hostile run is not needed; say in
HANDOFF if the engine-side series changed meaningfully so the manager can decide.

## Finish
Top HANDOFF.md section: Done (per step, with numbers: checks, counts, times), Open, Verify (the exact commands),
Commits, Next step; one devlog entry. Leave the tree committed. Do not push. Final message: what G11 now supports,
what is still open, test counts, the device-unchanged evidence, commits; any real question as NEED_MANAGER.

