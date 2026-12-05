# Security policy

## Reporting a vulnerability

Do not open a public issue, pull request or discussion with an exploit,
proof-of-concept image, key or passphrase.

The preferred path is [GitHub private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
via the repository's **Security** tab ("Report a vulnerability"). That feature is
not enabled on this repository yet. Until it is, email <windwerfer@gmail.com>
(the maintainer address on the commits) with a short, non-exploitable description
and wait for a private channel before sending details or a sample.

A useful report includes the commit, Windows or Wine version, what is affected, the
impact and reproduction steps (an image file that triggers it is ideal, but send it
only after a private channel exists). Please allow time to investigate before any
public disclosure. This is a pre-release project; there is no promised response
deadline or supported-version window beyond current `main`. Bugs in bcachefs itself
belong upstream at [koverstreet/bcachefs-tools](https://github.com/koverstreet/bcachefs-tools).

## What this project does

- **Static analysis.** [SonarCloud](https://sonarcloud.io/project/overview?id=windwerfer_winbcachefs)
  runs from GitHub Actions on `main` and on pull requests from this repository (a
  Clippy report and test coverage are uploaded with the scan). It needs the
  `SONAR_TOKEN` secret and the repository variable `SONAR_CI_ANALYSIS=true`; until the
  owner sets them the job is skipped with a notice, so check the badge before
  trusting it. [GitHub CodeQL](https://github.com/windwerfer/winbcachefs/security/code-scanning)
  is a second, separate scan of the Rust code and the workflows (`build-mode: none`)
  on `main`, pull requests and a weekly schedule.
- **Dependency and licence checks.** `cargo audit` (RustSec) and `cargo deny`
  (advisories, bans, licences, sources) run on every push and weekly, so new
  advisories against existing pins are caught. The Build workflow waits for them.
  GitHub's dependency review runs on pull requests. The `bcachefs-tools` lockfile is
  audited too once the port is added; `cargo deny` covers only our own workspace
  because upstream pins git dependencies on purpose.
- **CI supply chain.** Third-party GitHub Actions are pinned to full commit SHAs, the
  `actionlint` binary is checked against a pinned SHA-256, and Dependabot proposes
  updates to those pins and to Cargo dependencies.
- **Unsafe code.** Our own Rust forbids `unsafe`. In the Windows port, `unsafe` is
  allowed only where FFI needs it, and each new site is listed by the `Unsafe report`
  job and in `HANDOFF.md`.
- **Secrets.** `cargo xtask verify` fails the build if a tracked file looks like a
  token or private key.
- **Disks.** Development and tests use image files only. No code in this repository
  writes to a real block device.

## What this project does not do yet

There is no filesystem code in this repository yet, so there is nothing to be
vulnerable. The port checks (native build, Windows cross build, Wine tests, MSVC
build) are written but skipped until the port is added, and the workflows say so.
bcachefs images are untrusted input: a malformed image must produce an error, never
a crash or memory corruption, and fuzzing of the image reader is planned but not yet
in place.

## Security model (intended)

Read-only first. Image files only until a read-only WinFsp mount has been tested on
scratch drives. Write support comes last and will be experimental.

This policy describes current practice. It is not a formal audit, a guarantee, or a
bug-bounty programme.
