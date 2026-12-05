# HANDOFF: progress documents adopted from PhotoCraft (2026-12-05)

## Goal
Deep study of /workspace/photocraft as the model for a large multi-week AI project; fold the parts
that fit into winbcachefs's rules and docs.

## Done
- Study notes and a took / where-it-lives table: `docs/agents/prior-art.md` (new last section).
- New: `ROADMAP.md` (phases 0-5, stage gates W1-W13, current focus), `docs/gaps.md` (G1-G16),
  `docs/parity.md`, `docs/architecture.md`, `docs/performance.md`, `docs/hardening.md`,
  `docs/development.md`, `docs/contracts/{README,os-backend,on-disk-format,test-images,windows-semantics}.md`,
  `scorecard/*.toml` (69 rows, 8 areas) and the generated `docs/scorecard.md`.
- `xtask`: `cargo xtask scorecard [--check]`, and `verify` now checks the status line and revision
  history of every progress doc, gap-list consistency, scorecard validity and that rows name real gaps.
  New dependencies: `toml`, `serde` (xtask only).
- `AGENTS.md` gained the orientation table, section 8 Picking work, 9 Code style, 10 Progress
  documents; six dated entries in `docs/agents/decisions.md`; glossary terms.

## Facts read from upstream at 11c35f7 (2026-12-04), now in the docs
- OS-port hook: `fs/mod.rs:222-224`; 41 modules in `os/linux_user/mod.rs`.
- `MetadataVersion::MIN` = 0.14, `CURRENT` = 1.40; `sb_compatible` in `fs/sb/io.rs` already refuses
  versions outside the range. `bcachefs format --version` and `--source` exist (corpus recipe).
- Linux-only dependencies: liburcu, lz4/zlib/zstd C libs through bindgen, io_uring, linux-keyutils,
  fuser, rsblkid. `crypto` is pure RustCrypto.

## Decisions
- Statuses live only in the scorecard; hand-written docs link row ids.
- Hours are uncalibrated estimates (summed in ROADMAP: alpha 150-415 h, read-only beta 320-855 h).

## Open questions (owner)
- WinFsp licence call, Windows machine, corpus repository name, any real-device test.
- Dependency review needs the repository's dependency graph enabled (it returned 403 on a
  Dependabot PR).
- The first Dependabot PR failed the commit-identity gate on its stale merge ref; it passes after a
  rebase onto current `main` (`@dependabot rebase`).
- The box still lacks the windows-gnu target, MinGW and Wine (phase 0 prerequisite).

## Verify
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`.

---

# HANDOFF: CI and tooling setup (2026-12-05)

Newest section on top; older sections stay below.

## Goal
Adopt the proposed rules into the repo and add all of MirrorWire's CI, adapted:
tooling crate, workflows, SonarCloud, badges, SECURITY.md.

## Done
- Rules adopted: `AGENTS.md`, `CLAUDE.md` (-> `@AGENTS.md`), `.claude/settings.json`
  (`includeCoAuthoredBy: false`), `docs/agents/{decisions,glossary,layout,claude-loop,prior-art}.md`,
  `scripts/{run-gated,verify}.sh`, `LICENSE` (GPL-2.0), `README.md`, `SECURITY.md`.
- `xtask` crate (std only, `unsafe`-free): `ci`, `verify`, `unsafe-report`, `port-status`,
  with 40 tests, ~96% line coverage.
- Workflows: `ci.yml`, `build.yml`, `audit.yml` (cargo audit + deny), `codeql.yml`
  (Rust + Actions, build-mode none), `dependency-review.yml`, `sonarcloud.yml`;
  `.github/dependabot.yml`; `sonar-project.properties`; `deny.toml`.
- The Claude session for this work was blocked by the usage gate (weekly 0.85 >= cap
  0.80), so the manager wrote it directly.

## Decisions
- Port jobs (native, windows-gnu, Wine, MSVC) are gated on `cargo xtask port-status`
  and say why they are skipped; no fake green.
- `cargo deny` checks only our workspace; the port lockfile gets `cargo audit` only.
- Dependency review runs on pull requests only (we push straight to main).

## Open questions
- SonarCloud scope when the submodule is added (`cargo xtask verify` fails until
  `sonar-project.properties` mentions `bcachefs-tools`).
- CodeQL checks out submodules recursively: it will also report on upstream code.
- Once the submodule exists the windows-gnu/Wine/MSVC jobs are expected red until the
  phase 0 spike lands. The port jobs were written from upstream's INSTALL.md but never
  run (no port tree yet): expect fixes (Wine binary name, apt packages).
- Dependabot cannot update the submodule; upstream rebases are manual sessions.

## Verify
`scripts/verify.sh 0`, `cargo xtask ci`, `cargo xtask verify`, `actionlint`,
`cargo deny check`, `cargo audit`, `cargo llvm-cov --summary-only`.

## Manual settings Thomas must make
SonarCloud: Automatic Analysis off; secret `SONAR_TOKEN`; repo variable
`SONAR_CI_ANALYSIS=true`. GitHub: CodeQL default setup off; private vulnerability
reporting on.

## Next step
Phase 0: create the bcachefs-tools fork and `windows-user` branch, add the submodule
(docs/agents/layout.md checklist), install mingw + the windows-gnu target, run the
spike and list what breaks.
