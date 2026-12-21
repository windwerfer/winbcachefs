# HANDOFF: session w6-s6, the 2026-12-21 real-Windows run recorded; W6 and W8 done (2026-12-21)

## Goal
Brief w6-s6: record the owner's real Windows 11 Pro run of `bcw.exe` at ff671ea (LENOVO 20JTS0CV01, build 26100):
`test-real.ps1 -SelfTest` and `corpus.py check-bundle`; W6 and W8 to `done`; real-PC evidence on W1/W5/W7/W12;
G10. Records only, no code.

## Result: done, gates passed, committed
- `docs/real-windows-results.md`: section "2026-12-21, kit ff671ea" (self-test 33 of 33 per row, 0 manifest
  differences; check-bundle 561 of 561 on 9 images, every counter); "What was not covered" rewritten.
- `scorecard/stage-gates.toml`: W6 `done` (gap G10 dropped; D1 kernel cross-check named as follow-up), W8 `done`;
  W1, W5, W7, W12 stay `partial` with the new evidence (W12: `multi-2dev` has no replicas, so replicas=2 with all
  members is still open). `docs/scorecard.md` and ROADMAP's table regenerated; ROADMAP's stage line, phase rows,
  focus item 2 and progress log updated.
- `docs/gaps.md`: G6's W6 line (open: D1 only), G10 real-PC bullet and its new "Missing" list. G10 stays open.
- The kit SHA-256 (`789bbf08…40f1`) is quoted from the brief; the report file itself does not print it.

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh` (16 patches on 66f0d49, needed by verify's kit harness),
then `cargo clean -p xtask && cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check &&
cargo xtask roadmap --check`: all exit 0. Nothing new ran on Windows or a device in this session; the inputs were
`/home/vscode/rw-results-2026-12-21/{selftest-report,check-bundle}.txt` (owner's run).

## Commits
ea7c857 (results, scorecard, gaps, ROADMAP) and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `w6-s6`. Next real-PC work (G10): the NVMe 4K test with replicas=2 and every member (W12, W13),
lz4/gzip and the older milestones in the kit (W1, W5), the hostile corpus on the real PC (W7). The D1 kernel
cross-check of `snapshots.img` needs a Linux host with kernel bcachefs.

---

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
