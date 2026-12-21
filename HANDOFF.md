# HANDOFF: session docs-readmes, READMEs and dev docs brought up to date (2026-12-21)

## Goal
Brief docs-readmes: (1) the test state in `README.md`, `docs/contracts/README.md`, `scripts/real/README.txt`;
(2) current-state docs that still put `.devcontainer/` in the repo (moved out in 88dd981). Docs only.

## Result: done, gates passed, committed
- `README.md`: status now 20 test images (`scripts/verify.sh 1`) plus the real-PC run of 2026-12-21 at ff671ea
  (self-test 33/33, bundle 9 images 561/561, linked to `docs/real-windows-results.md`); FEAT-5 row added;
  "snapshots and subvolumes" and "`\\.\` paths are refused" dropped from "Not there yet" (W13 linked);
  real-PC hash evidence in "Is it safe"; the `windows-latest` jobs "have no result yet" instead of "nothing has
  passed on Windows"; dev container at `${BCW_DEVCONTAINER:-../.devcontainer}`.
- `docs/contracts/README.md` (index, no contract changed; status line and history row): enforcement column of
  test-images (20 rows, the bundle, floors) and windows-semantics (manifests, `bcw subvolumes` goldens).
- `scripts/real/README.txt`: the self-test's expected `RESULT: PASS (33 checks)`.
- `.devcontainer/` paths: AGENTS.md (§1.1), CONTRIBUTING.md, docs/development.md, docs/real-windows-test.md,
  docs/agents/nvme-testdrive.md, docs/agents/layout.md (tree), docs/agents/choices.md (the w6-s4 line now says
  w6-s5 moved realdev.sh). History records untouched.

## Open
- `docs/contracts/windows-semantics.md` "Tests" still says the `names`, `casefold`, `big-dir` images do not exist
  yet; they do. A contract, so it needs a dated decisions.md entry: left for the owner.

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh`, then `cargo clean -p xtask && cargo xtask ci &&
cargo xtask verify && cargo xtask scorecard --check && cargo xtask roadmap --check`: all exit 0 (verify: kit harness self-test 33 of 33).
Nothing ran on Windows or a device.

## Commits
See `git log docs-readmes`: one docs commit and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `docs-readmes`.

---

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
