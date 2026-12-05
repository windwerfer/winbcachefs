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
