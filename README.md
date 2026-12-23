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

A read-only reader for [bcachefs](https://bcachefs.org) filesystems, for Windows. **Experimental.**

winbcachefs is a **userspace port of upstream
[bcachefs-tools](https://github.com/koverstreet/bcachefs-tools) to Windows**.
bcachefs-tools already runs the whole filesystem in userspace (`fs/`, almost all
Rust). The port adds a Windows OS layer, `os/windows_user`, next to
`os/linux_user`, so the same engine runs in a Windows program. It is **not** a
Windows kernel driver.

Today it is a command-line program, `bcw.exe`, that shows the superblock of a
bcachefs image, lists its files and copies them out. It never writes to the
filesystem it reads.

## Status

**Tested mostly under Wine on Linux, against the Linux tools: 20 test images
(`scripts/verify.sh 1`), and partitions of one SD card. On one real Windows 11 PC
(2026-12-21, commit ff671ea): the kit's self-test passed 33 of 33 checks and the
bundle of 9 test images 561 of 561 ([results](docs/real-windows-results.md)).**

Works under Wine, each with its evidence in the [scorecard](docs/scorecard.md):

| What | Scorecard rows |
|---|---|
| Show the superblock, list directories, read files, export a whole tree | [READ-1, READ-3, READ-4, READ-6](docs/scorecard.md#read-path-and-image-reader-phase-1) |
| Files compressed with lz4, gzip or zstd | [FEAT-3](docs/scorecard.md#bcachefs-feature-parity) |
| Encrypted filesystems, with the passphrase (the prompt of a real Windows console is untested) | [FEAT-8](docs/scorecard.md#bcachefs-feature-parity) |
| Filesystems on several devices, erasure coding | [FEAT-9, FEAT-11](docs/scorecard.md#bcachefs-feature-parity) |
| Images that were not cleanly unmounted | [READ-7](docs/scorecard.md#read-path-and-image-reader-phase-1) |
| Subvolumes and snapshots | [FEAT-5](docs/scorecard.md#bcachefs-feature-parity) |

Not there yet: a read-only mount (a drive letter in Explorer), hardlinks and
extended attributes. Disks on real Windows (`\\.\` paths) are read, but on a
real PC only one SD card in a USB reader so far
([W13](docs/scorecard.md#stage-gates-roadmapmd)). The plan, with the gates that must pass before this project
may call itself alpha or beta, is [ROADMAP.md](ROADMAP.md); the ranked list of what
is missing is [docs/gaps.md](docs/gaps.md).

## Is it safe for my data?

The reader opens everything read-only. The evidence, almost all of it from Linux:

- the Windows backend refuses every write ([SAFE-1](docs/scorecard.md#safety-and-hardening));
- every test image has the same hash before and after the reads
  ([results](scorecard/corpus-results.toml));
- on the SD card, the kernel's write counters and the hashes of the first and last
  GiB of each partition did not change ([results](scorecard/realdev-results.toml));
- on the real Windows PC, the 9 bundle images had the same hash after the reads, and
  the SD card read there on 2026-12-16 had the same hashes of its first and last GiB
  afterwards ([results](docs/real-windows-results.md)).

**A warning about Windows itself:** Windows does not know bcachefs and may offer to
format such a disk when you plug it in. Say no. We have not tested what real
Windows does with a bcachefs disk.

Our test script, `scripts/realdev.sh`, formats partitions of two dedicated test
drives; nothing else in this repository writes to a disk.

This is experimental software for a filesystem that is itself moving fast. Do not
rely on it as your only way to your data.

## A damaged image, or a dying disk

`bcw` only reads. It repairs nothing: that is what `bcachefs fsck` on Linux is for, and only on a copy.

1. **The disk itself has read errors, or makes noises:** copy it first, whole, with
   [GNU ddrescue](https://www.gnu.org/software/ddrescue/) on Linux: `ddrescue /dev/sdX disk.img disk.map`. It reads the good
   parts first and does not wear the disk out on the bad ones. Then work with `disk.img` only.
2. **`bcw export disk.img folder`** copies every file that passes its checksums. A file whose data has none, as its owner switched them
   off, is copied too: damage in it cannot be noticed, and the end says how many such files there are. Two kinds are skipped and counted: damaged files, and
   files that cannot be verified. Those read well, but the index that leads to them is damaged; they are probably fine. One
   damaged place in the index can stand for many files, on a small image for all. All of both are listed in `bcw-skipped.txt`,
   and the exit code is 6.
3. **`bcw export --rescue disk.img folder`**, into the same folder, then saves those too, and only those, never under their own names. A damaged file is called
   `NAME.incomplete`: what could not be read is zeroes, and the rest is at its place. The list says how many bytes are missing;
   where it says "up to", what was read may be old or at a wrong place too. One that cannot be verified is called
   `photo.unverified.jpg`, so that it still opens. With `--rescue --all` the good files come too, for an empty folder.

`bcw` writes at most 64 GiB, so that a damaged size cannot fill your disk. Files left out for that are counted apart; if their sizes in
the list look right, use `--no-limit`. With `--rescue` only the files it saves count.

`bcw` never overwrites a file, so start with an empty folder. A place whose checksum is wrong counts as unreadable.

## Documents

| Document | What it answers |
|---|---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Set-up, build and test, the code rules, how a change is checked |
| [ROADMAP.md](ROADMAP.md) | Phases, stage gates, current focus |
| [docs/gaps.md](docs/gaps.md) | Every known shortfall, ranked |
| [docs/scorecard.md](docs/scorecard.md) | What is done, partial or missing, with evidence (generated) |
| [docs/parity.md](docs/parity.md) | bcachefs capabilities against upstream Linux userspace |
| [docs/contracts/](docs/contracts/README.md) | OS-backend interface, supported on-disk versions, test images, Windows semantics |
| [docs/architecture.md](docs/architecture.md) | Parts, design rules, open decisions |
| [docs/hardening.md](docs/hardening.md), [docs/performance.md](docs/performance.md) | Hostile images; how a number may be measured |
| [docs/development.md](docs/development.md) | Commands |

## How AI is used

Almost all code and documentation here is written by AI agents (Claude Code).
Thomas Barth directs the work: he decides what is built, sets the rules, and makes
every release and every push. He reviews the results and the plans, but not every
line of code.

Because of that, we rely on checks anyone can repeat: every claim of "works" links to
a test result, the output is compared with the Linux tools byte for byte, and the
rules the agents follow are in [AGENTS.md](AGENTS.md). This is not a substitute for
an audit, and there has not been one.

## How this code is checked

Every push to `main` runs these checks, and anyone can read the results in the
[Actions tab](https://github.com/windwerfer/winbcachefs/actions):

- **Formatting, lints and tests.** `cargo fmt --check`, `cargo clippy -D warnings`
  and `cargo test` for our own Rust (`xtask`, which is `unsafe`-free and cannot
  use `unwrap`/`panic` outside tests), and the corpus script's own tests.
- **Repository hygiene** (`cargo xtask verify`): required files exist, documentation
  links resolve, no disk images or large files are committed, no token or private
  key is committed, every commit has an accepted author and no
  `Co-Authored-By` AI trailer, every progress document has a dated status line (a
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
- **The port.** On Linux: the native build and upstream's engine tests, the
  `x86_64-pc-windows-gnu` cross build, the Windows build's tests under Wine, and
  `bcw.exe` under Wine against the Linux tools on a subset of the test images (the
  full set runs locally, `scripts/verify.sh 1`). Two jobs run the
  tests and read the test images on `windows-latest`; they are new, do not gate and
  have no result yet. What ran on a real Windows PC is in
  [docs/real-windows-results.md](docs/real-windows-results.md).
- **Real disks.** Agents work on image files, and on the whitelisted partitions of two dedicated
  test drives, only through `scripts/realdev.sh`. Any other device needs an explicit go-ahead from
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

The devcontainer for development on Linux is kept outside this repository, in
`${BCW_DEVCONTAINER:-../.devcontainer}`.

## License

GPL-2.0-only, the same as bcachefs, because this work is derived from it. See
[LICENSE](LICENSE).
