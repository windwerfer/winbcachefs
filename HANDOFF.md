# HANDOFF: session ci-deps-fix, oracle test on libblkid 2.39.3 and Actions bumps (2026-12-20)

## Goal
Brief ci-deps-fix: (1) GitHub CI job `Fixture writer (crates/bcw-fixture), clippy and tests` failed on ubuntu-24.04:
the oracle's `format` refuses libblkid 2.39.3 (< 2.40.1) without `-f/--force`; (2) the four open Dependabot
GitHub Actions bumps plus a Dependabot group for `github/codeql-action*` (approved by Thomas).

## Result: done, gates passed, committed
Worktree `/var/tmp/ci-deps-fix/wt`, branch `ci-deps-fix` (from main 2c95d49); `bcachefs-tools/` built with
`scripts/apply-patches.sh` (16 patches on 66f0d49).
- `crates/bcw-fixture/tests/oracle.rs`: `format -q --force`. Upstream's `blkid_check` (src/wrappers/bdev.rs)
  continues on an old libblkid only with `--force`; `--force` also skips the existing-filesystem prompt and the
  multipath refusal, neither of which applies to the fresh file the test creates. `prepare_nvme.py` and
  `realdev.py` pass `--force` the same way; `corpus.py` runs on ubuntu-26.04 (G17) and needs none.
- Actions: codeql-action init/analyze v4.39.6 → v4.39.7, taiki-e/install-action v2.91.1 → v2.91.3 (audit.yml ×2,
  sonarcloud.yml), SonarSource/sonarqube-scan-action v8.5.1 → v9.0.0 (SHAs as in the brief);
  `.github/dependabot.yml` group `codeql-action` (pattern `github/codeql-action*`).

## Verification (box)
- `source /var/tmp/bcw/env.sh && cargo clean -p xtask && cargo xtask ci && cargo xtask verify`: exit 0.
- `BCW_ORACLE=$ORACLE scripts/port-tests.sh fixture`: 11 unit + 4 oracle tests passed. The box has libblkid
  2.41.5, so this proves `--force` is accepted, not the 2.39.3 path; that only ubuntu-24.04 CI can show.
- `/var/tmp/bcw/tools/actionlint`: exit 0, no output.
- Not run: GitHub CI (the sonarqube-scan-action major bump v9 included: its first run is the test), real
  Windows, devices.

## Commits
7a24265 (oracle test), 4848ea4 (Actions, Dependabot group), and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `ci-deps-fix`; check that the ubuntu-24.04 fixture job and the SonarCloud job are green, and close
the four Dependabot PRs they replace.

---

# HANDOFF: session w6-s5, D5 contract text and realdev.sh's testdrive.sh (2026-12-20)

## Goal
Brief w6-s5: carry out the owner's answers (Thomas, 2026-12-20) to the three owner questions of w6-s4: the dated D5 entry in
`docs/agents/decisions.md`, the two contracts, `scripts/realdev.sh`'s path to `testdrive.sh`. W6 stays `partial`
(G10), so the scorecard is unchanged.

## Result: done, gates passed, committed
Worktree `/var/tmp/w6-s5/wt`, branch `w6-s5` (from main 4484bec); `bcachefs-tools/` cloned from the main checkout's
clone at 66f0d49 + `scripts/apply-patches.sh` (16 patches), needed by `cargo xtask verify`'s kit harness.
- decisions.md: entry 2026-12-20 (D5 contract text; W6 stays `partial`, superseding D6's first words; realdev.sh's
  `testdrive.sh` location).
- test-images.md: rows `snapshots`, `snapshots-deep` and the damaged rows `dangling-subvol`, `subvol-loop`,
  `drop-subvol`; `check … [WRITER [FIXTURE]]`, `bundle WORK ORACLE NATIVE DIR FIXTURE`, the bundle's rows; the
  real-device rule names `testdrive.sh` outside the repository. windows-semantics.md: row "subvolumes and snapshots".
  Both with status line and revision history row.
- realdev.sh: `TESTDRIVE=${BCW_DEVCONTAINER:-$ROOT/../.devcontainer}/testdrive.sh`; header comment and two messages.
- Not changed (outside the brief): AGENTS.md, CONTRIBUTING.md, nvme-testdrive.md, real-windows-test.md and
  development.md still say `.devcontainer/testdrive.sh` for the file in general.

## Verification (box)
- `source /var/tmp/bcw/env.sh && cargo clean -p xtask && cargo xtask ci && cargo xtask verify`: exit 0.
- `python3 -I -m unittest discover -s scripts/corpus`: 127 tests OK.
- `BCW_DEVCONTAINER=/workspaces/bcachefs/.devcontainer scripts/realdev.sh selftest`: `realdev: selftest ok`, exit 0.
  Without it, in this worktree (`../.devcontainer` absent), it exits 1 with "no …/../.devcontainer/testdrive.sh
  (set BCW_DEVCONTAINER)": fails closed. From the main checkout `../.devcontainer` is
  `/workspaces/bcachefs/.devcontainer`.
- shellcheck v0.10.0 `-S warning scripts/realdev.sh`: exit 0.
- Not run: `scripts/verify.sh 1` (no Rust or corpus change), GitHub CI, real Windows, devices.

## Commits
05f5f9b (decision entry, contracts), 9e93b08 (realdev.sh), and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `w6-s5`. Then the real-PC bundle run (G10): `scripts/port-tests.sh bundle WORK ORACLE DIR` here, then
on Windows `scripts/port-tests.sh check-bundle DIR RESULTS` in Git Bash; that run is what moves W6 to `done`.

---

# HANDOFF: session w6-s4, W6 proof and records, the bundle with snapshots (2026-12-20)

## NEED_MANAGER
1. **D5 contract text (blocks the `snapshots` row of `docs/contracts/test-images.md`).** Decision 2026-12-19 says
   "one later dated entry here will carry the contract text"; there is none yet, and AGENTS.md §5 keeps
   decisions.md for the owner, so both contracts are unchanged. A draft for the entry:
   (a) `test-images.md`: the blocked `snapshots` row becomes `snapshots`, `snapshots-deep` | default format, then
   `crates/bcw-fixture` with `scripts/corpus/trees.py`'s ops | subvolumes, rw and ro snapshots, a snapshot of a
   non-root subvolume; 72 chained ro snapshots | `list -R`, `cat`, `export` equal to `trees.model()` and to bcw on
   Linux; `bcw subvolumes` equal to `manifests/ROW.subvolumes`; the oracle's subvolume and snapshot keys and
   `fsck -n` exit 0; image unchanged; plus the damaged rows `dangling-subvol`, `subvol-loop`, `drop-subvol` with
   the codes and messages of `corpus.py`'s `DAMAGED`. The command lines become `check … [WRITER [FIXTURE]]` and
   `bundle WORK ORACLE NATIVE DIR FIXTURE` (this session), and the bundle's rows include the damaged copies.
   (b) `windows-semantics.md`, row "subvolumes and snapshots": "a subvolume or snapshot appears as a directory at
   its dirent; a snapshot hides the subvolumes nested in its source" (replaces "open question").
   Options: add the entry (then a short session updates both contracts) / leave them. Recommendation: add it.
2. **W6's bar.** D6 says W6 is `done` "on Wine plus Linux evidence, as the other W rows"; the stage-gate rule of
   2026-12-16 (`scorecard/stage-gates.toml`, ROADMAP) says a W row is `done` only on a real Windows PC, and the
   other W rows with Wine evidence (W1, W5, W7, W8) are `partial`. This session set W6 to **`partial`** (gap G10).
   Options: keep `partial` until the real-PC bundle run / flip to `done` now per D6's first words.
   Recommendation: keep `partial`.
3. **`scripts/realdev.sh`** still takes `$ROOT/.devcontainer/testdrive.sh`, gone since 88dd981, so it refuses
   every device (fails closed). It is the device whitelist, so it was not touched: say where it should look
   (e.g. `../.devcontainer`, as `verify.sh` now does). Many docs still name `.devcontainer/…` paths (AGENTS.md,
   decisions.md, test-images.md, real-windows-test.md): reworded only where they were links.

## Goal
Brief w6-s4, plan `w6-snapshots` section S4: fix the three links into `.devcontainer/`, then W6's records:
stage gate W6, FEAT-5, PORT-1-8/TEST-2 notes, scorecard and ROADMAP regenerated, parity, the contract row (if D5
allows), `snapshots` in `BUNDLE_ROWS`, records.

## Result: done but for the contract row (NEED_MANAGER 1); gates passed; committed
Worktree `/var/tmp/w6-s4/wt`, branch `w6-s4` (from main ceed582); `bcachefs-tools/` by `scripts/apply-patches.sh`
(16 patches on 66f0d49).
- The links in CONTRIBUTING.md, README.md, nvme-testdrive.md name `.devcontainer/` in plain text.
- `BUNDLE_ROWS` has `snapshots`; the bundle also packs its three damaged copies (`Bundle.damaged()`);
  `corpus.py bundle` takes FIXTURE, which `port-tests.sh bundle` builds and passes (CI, kit.sh unchanged).
  Bug found by the first check-bundle (558 of 561): `damaged_wanted` compared stdout, which a recorded `cat` does
  not keep; it compares the sha now (regression test `test_a_recorded_cat_keeps_only_its_sha`).
- `verify.sh` ran `.devcontainer/host/test-nvme-testdrive.sh`, gone since 88dd981, so it failed at once: it now
  looks in `$BCW_DEVCONTAINER` (default `../.devcontainer`) and skips them, saying so, when absent (choices.md).
- Scorecard: W6 `missing` → `partial` (G10), FEAT-5 `missing` → `done` (reading; mount: G9), PORT-1-8 and TEST-2
  notes; `docs/scorecard.md`, ROADMAP gate table regenerated; ROADMAP phase 1 line and focus 2, parity FEAT-5,
  gaps G6.

## Verification (box)
- `python3 -I -m unittest discover -s scripts/corpus`: 127 tests OK.
- `scripts/port-tests.sh bundle /var/tmp/w6-s4/corpus "$ORACLE" /var/tmp/w6-s4/bundle`: images 9, checks 561,
  passes 561. `scripts/port-tests.sh check-bundle /var/tmp/w6-s4/bundle RESULTS` (bcw.exe under Wine): 561 of 561,
  `snapshot_rows = 1`, `damaged_subvol = 3`.
- `BCW_DEVCONTAINER=/workspaces/winbcachefs/.devcontainer scripts/verify.sh 1`: exit 0; images 20,
  checks 26403, passes 26403 (damaged rows ok); hostile 20 rows, 640 variants, 640 clean, 0 crash, 0 hang (all redone:
  bcw.exe was rebuilt).
- `source /var/tmp/bcw/env.sh && cargo xtask ci && cargo xtask verify`: exit 0 before each commit.
- Not run: GitHub CI, real Windows, devices, kernel bcachefs.

## Commits
2e5a75c (links), 3393eba (bundle with snapshots), cd9096c (verify.sh and .devcontainer), a34ec98 (W6, FEAT-5
records), and this records commit. Uncommitted: nothing.

## For the owner
- Run the bundle on the real PC (G10): `scripts/port-tests.sh bundle WORK ORACLE DIR` here, then on Windows
  `scripts/port-tests.sh check-bundle DIR RESULTS` in Git Bash (or `scripts/winvm/corpus.sh` for the VM).
  That run is what moves W6 to `done`.
- Once a box with kernel bcachefs exists: one cross-check of the fixture's images against it (decision
  2026-12-19, D1): mount `snapshots.img` read-only and compare its tree with `scripts/corpus/manifests/snapshots.tsv`.

## Exact next step
Thomas answers NEED_MANAGER 1–3 and pushes `w6-s4`. Then, with a D5 entry, a short session writes the two
contract rows; then the real-PC bundle run.
