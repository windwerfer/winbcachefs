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
  GitHub's dependency review runs on pull requests. The lockfile of the
  patched `bcachefs-tools` is audited too; `cargo deny` covers only our own workspace
  because upstream pins git dependencies on purpose.
- **CI supply chain.** Third-party GitHub Actions are pinned to full commit SHAs, the
  `actionlint` binary is checked against a pinned SHA-256, and Dependabot proposes
  updates to those pins and to Cargo dependencies.
- **Unsafe code.** Our own Rust forbids `unsafe`. In the Windows port, `unsafe` is
  allowed only where FFI needs it; each block carries a safety comment, and the
  `Unsafe report` CI job lists every new site in its summary (`cargo xtask
  unsafe-report` lists them all).
- **Secrets.** `cargo xtask verify` fails the build if a tracked file looks like a
  token or private key.
- **Disks.** The reader opens everything read-only, and the Windows backend refuses
  every write ([SAFE-1](docs/scorecard.md#safety-and-hardening)). One test script,
  `scripts/realdev.sh`, does write: it formats the whitelisted partitions of two
  dedicated test drives with the Linux tools. Nothing else in this repository writes to a
  block device.
- **Hostile images.** bcachefs images are untrusted input: a malformed image must
  produce an error, never a crash or memory corruption. What has been run, under
  Wine: 576 truncated and bit-flipped variants of 18 test images, encrypted ones included, with
  no crash and no hang (SAFE-2; one hang in an earlier run did not reproduce), images with
  future versions and unknown features, which are refused (SAFE-5), and five fuzz
  targets for about a minute each (SAFE-4). Evidence: the
  [scorecard](docs/scorecard.md#safety-and-hardening); open points:
  [docs/hardening.md](docs/hardening.md).

## What this project does not do

There has been no audit. Nothing has been tested on real Windows: CI only compiles the
port there. The fuzz targets do not remake the btree and journal checksums, so most of
their mutations stop at the checksum check.

## Security model

The program is read-only. Windows itself is outside this promise: it does not know
bcachefs and may offer to format such a disk, which we have not tested.

This policy describes current practice. It is not a formal audit, a guarantee, or a
bug-bounty programme.
