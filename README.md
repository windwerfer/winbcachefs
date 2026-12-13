# winbcachefs

<p>
  <a href="https://github.com/windwerfer/winbcachefs/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/windwerfer/winbcachefs/actions/workflows/ci.yml/badge.svg?branch=main&style=flat-square"></a>
  <a href="https://github.com/windwerfer/winbcachefs/actions/workflows/build.yml"><img alt="Build" src="https://github.com/windwerfer/winbcachefs/actions/workflows/build.yml/badge.svg?branch=main&style=flat-square"></a>
  <a href="#license"><img alt="License: GPL-2.0" src="https://img.shields.io/badge/license-GPL--2.0-blue?style=flat-square"></a>
  <br>
  <a href="https://sonarcloud.io/project/overview?id=windwerfer_winbcachefs"><img alt="Scanned by SonarCloud" src="https://img.shields.io/badge/Scanned_by-SonarCloud-4b9fd5?style=flat-square&logo=sonarqubecloud&logoColor=white"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=windwerfer_winbcachefs"><img alt="Quality Gate Status" src="https://sonarcloud.io/api/project_badges/measure?project=windwerfer_winbcachefs&metric=alert_status"></a>
  <a href="https://github.com/windwerfer/winbcachefs/security/code-scanning"><img alt="CodeQL" src="https://github.com/windwerfer/winbcachefs/actions/workflows/codeql.yml/badge.svg?branch=main&style=flat-square"></a>
</p>

Use [bcachefs](https://bcachefs.org) volumes on Windows.

winbcachefs is a **userspace port of upstream
[bcachefs-tools](https://github.com/koverstreet/bcachefs-tools) to Windows**.
bcachefs-tools already runs the whole filesystem in userspace (`fs/`, almost all
Rust). The port adds a Windows OS layer, `os/windows_user`, next to
`os/linux_user`, so the same engine can read bcachefs images and, later, disks.
A read-only mount through [WinFsp](https://winfsp.dev) comes after that. The aim
is to offer the work upstream through
[koverstreet/bcachefs-tools#983](https://github.com/koverstreet/bcachefs-tools/issues/983).
It is **not** a Windows kernel driver.

## Status

**Phase 0 has not started. This repository holds the project rules, the
devcontainer and the tooling and CI only. There is no filesystem code yet.**

| Phase | What | State |
|---|---|---|
| 0 | Spike: cross-compile `fs/` for `x86_64-pc-windows-gnu`, list what breaks | not started |
| 1 | Windows image reader (`bcachefs` reading an image file), tested under Wine | not started |
| 2 | Read-only WinFsp mount, in a real Windows VM | not started |
| 3 | Real devices (read-only) and the hard features: encryption, multi-device | in progress: test partitions read under Wine |
| 4 | Offer the port upstream (issue #983) | not started |
| 5 | Write support (experimental) | not started |

The one-page plan, with the stage gates that must pass before this project may call itself
alpha or beta, is [ROADMAP.md](ROADMAP.md). The ranked list of what is missing is
[docs/gaps.md](docs/gaps.md), and the generated, evidence-based checklist is
[docs/scorecard.md](docs/scorecard.md).

This is experimental software for a filesystem that upstream itself still marks
as fast-moving. Nothing here touches a real disk, and until a read-only mount has
been tested on scratch drives you should not point it at data you care about.

## Documents

| Document | What it answers |
|---|---|
| [ROADMAP.md](ROADMAP.md) | Phases, stage gates, current focus, estimates |
| [docs/gaps.md](docs/gaps.md) | Every known shortfall, ranked |
| [docs/scorecard.md](docs/scorecard.md) | What is done, partial or missing, with evidence (generated) |
| [docs/parity.md](docs/parity.md) | bcachefs capabilities against upstream Linux userspace |
| [docs/contracts/](docs/contracts/README.md) | OS-backend interface, supported on-disk versions, test images, Windows semantics |
| [docs/architecture.md](docs/architecture.md) | Parts, design rules, open decisions |
| [docs/hardening.md](docs/hardening.md), [docs/performance.md](docs/performance.md) | Hostile images; how a number may be measured |
| [docs/development.md](docs/development.md) | Commands |

## How it is developed

The code is written by AI coding agents (Claude Code) under strict rules and a
human owner, with no human code review in the loop. That is why the rules and the
checks matter: see [AGENTS.md](AGENTS.md) for the rules,
[docs/agents/decisions.md](docs/agents/decisions.md) for the frozen decisions and
[docs/agents/claude-loop.md](docs/agents/claude-loop.md) for how sessions run and
are verified. The owner pushes to `main`; the agent sessions never do.

## How this code is checked

Every push to `main` runs these checks, and anyone can read the results in the
[Actions tab](https://github.com/windwerfer/winbcachefs/actions):

- **Formatting, lints and tests.** `cargo fmt --check`, `cargo clippy -D warnings`
  and `cargo test` for our own Rust (`xtask`, which is `unsafe`-free and cannot
  use `unwrap`/`panic` outside tests), with about 95% line coverage.
- **Repository hygiene** (`cargo xtask verify`): required files exist, documentation
  links resolve, no disk images or large files are committed, no token or private
  key is committed, every commit carries the project identity and no AI
  attribution trailer, every progress document has a dated status line (a
  contract also a revision history), the gap list is consistent, and the generated
  scorecard and ROADMAP stage-gate table are current.
- **Workflow lint.** `actionlint` over all GitHub Actions files; third-party actions
  are pinned to full commit SHAs and kept current by Dependabot.
- **Supply chain.** `cargo audit` (RustSec advisories) and `cargo deny`
  (advisories, licences, sources), on every push and weekly. Pull requests also run
  GitHub's dependency review.
- **Static analysis.** [GitHub CodeQL](https://github.com/windwerfer/winbcachefs/security/code-scanning)
  for Rust and for the workflows, and
  [SonarCloud](https://sonarcloud.io/project/overview?id=windwerfer_winbcachefs)
  with Clippy and coverage reports and its quality gate.
- **Unsafe code.** Every change is compared with the previous commit and any new
  `unsafe` site is reported in the job summary.
- **The port, once it exists.** The checks that matter most are written but are
  *skipped, with the reason shown*, until the port is added to this repository:
  native Linux build and tests, the `x86_64-pc-windows-gnu` cross build, tests
  of the Windows build under Wine, and a `windows-latest` MSVC build. Nothing is
  reported green that did not run.
- **Real disks.** Agents work on image files, and on the whitelisted partitions of one dedicated
  test card, only through `scripts/realdev.sh`. Any other device needs an explicit go-ahead from
  the owner.

What this does *not* give you: an audit, a formal verification, or a promise that
a Windows build is safe for your data. See [SECURITY.md](SECURITY.md).

## Repository layout

The repository is the control plane (rules, tooling, CI, devcontainer). Port code
is a patch series (`patches/`) on a pinned upstream commit (`UPSTREAM`), applied into the
gitignored `bcachefs-tools/` clone by `scripts/apply-patches.sh`, so it stays rebasable; see
[docs/agents/layout.md](docs/agents/layout.md).

```sh
cargo xtask ci        # fmt, clippy -D warnings, tests
cargo xtask verify    # hygiene gates, progress documents, scorecard check
cargo xtask scorecard # regenerate docs/scorecard.md from scorecard/*.toml
scripts/verify.sh 0   # both, plus the phase checks
```

The devcontainer for development on Linux is in
[.devcontainer/](.devcontainer/README.md).

## License

GPL-2.0-only, the same as bcachefs, because this work is derived from it. See
[LICENSE](LICENSE).
