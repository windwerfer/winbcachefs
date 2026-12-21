# Contracts

> **Last reviewed:** 2026-12-21 · **Last updated:** 2026-12-21 · **Change:** minor (test state in the enforcement column) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15)

A contract is a promise two parts of this project (or this project and upstream) rely on, written
down so a fresh session cannot quietly change it:

| Contract | What it fixes | Golden / enforcement |
|---|---|---|
| [os-backend](os-backend.md) | what `fs/` needs from an OS port, module by module, and what a Windows stub must do | spike report (PORT-0-2), later the upstream-diff gate (TOOL-10) |
| [on-disk-format](on-disk-format.md) | which bcachefs format versions and features we read, and how a pin bump is handled | one corpus image per milestone version (TEST-1) |
| [test-images](test-images.md) | how corpus images and their oracle hashes are made, stored, pinned and compared | differential test (TEST-2: `scripts/verify.sh 1`, 20 rows under Wine), [the bundle](test-images.md#the-bundle) (9 images, 561 checks, also on a real Windows PC), floors (TEST-3, [floors.toml](../../scorecard/floors.toml)) |
| [windows-semantics](windows-semantics.md) | how bcachefs names, times, attributes and links appear on Windows | manifests from the oracle and the generator, `bcw subvolumes` goldens (TEST-2); the mount's listings (MNT-2, MNT-5) not yet |
| [code-quality](code-quality.md) | the owner's no-shortcuts bar, the better-design exception to the minimal upstream diff, the comment rule (frozen) | rustfmt, clippy, the unsafe report; the shortcut audit and the quality review in docs/agents |

## Rules

1. **A contract changes only with a dated entry in
   [decisions.md](../agents/decisions.md)** and a revision-history row in the contract. A
   `NEED_MANAGER` stop is the default for anything marked *frozen*.
2. **Every contract has a test that fails when it is broken**, or a row in
   [scorecard.md](../scorecard.md) saying the test does not exist yet. A contract with no test and
   no row is a wish.
3. **Golden outputs are blessed, never edited by hand.** Blessing needs a written reason in the
   commit message and the devlog.
4. **Floors only go up.** A floor is the number of corpus images (or files) that must pass; a
   session may raise it, never lower it. Lowering one is a `NEED_MANAGER` decision.
5. **Status values:** *draft* (may change freely), *frozen* (see rule 1), *superseded* (kept for
   history, names its replacement).
6. **Upstream is the authority** on anything it defines. Where a contract restates an upstream
   fact, it says which file and SHA it was read at, so a rebase can re-check it.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: four contracts, all draft |
| 2026-12-06 | minor | code-quality contract (frozen) |
| 2026-12-13 | minor | Wording: other projects are no longer named (decision 2026-12-13, the cleanup plan) |
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-21 | minor | The enforcement column states today's tests; no contract changed |
