# Development guide

How to build, test and check this repository. Rules live in [AGENTS.md](../AGENTS.md); this file is
the commands. It is not a progress document: it carries no status line.

## Where things run

| What | Where | Notes |
|---|---|---|
| Our tooling (`xtask`), docs checks, scorecard | any Linux box or the devcontainer | needs only the pinned Rust toolchain |
| Linux oracle builds of upstream | any Linux box or the devcontainer | `bcachefs-tools/` is a gitignored clone; `scripts/apply-patches.sh` rebuilds it from `UPSTREAM` + `patches/` |
| Windows `.exe` tests | Wine, in the devcontainer or after installing it | proves nothing about WinFsp or raw disks |
| WinFsp mount, real devices | a real Windows machine or VM | not available yet (G10) |

The dev container (`${BCW_DEVCONTAINER:-../.devcontainer}`, outside this repository) has the `x86_64-pc-windows-gnu`
target, MinGW and Wine; it also passes in the test partitions (see its README).

## Environment

```sh
git config core.hooksPath .githooks    # once per clone: the commit-message check
. scripts/env.sh                       # in every new shell, in the checkout or worktree you work in
```

`scripts/env.sh` (bash or zsh) sets the build directory outside the repository (one per worktree), the Wine prefix,
the corpus at the `CORPUS` pin, `$ORACLE`, `$WRITER`, `$NATIVE`, `$EXE`, and puts `shellcheck` and `actionlint` on the
`PATH`. It also puts the shell at the lowest priority for good, and makes `cargo` run through `scripts/heavy.sh`: one heavy job
at a time on the computer. Its paths are the dev container's. Traps: [pitfalls](agents/pitfalls.md).

## Everyday commands

```sh
cargo xtask ci                 # fmt --check, clippy -D warnings, tests: the gate for our workspace
cargo xtask verify             # hygiene: files, commit identity, secrets, disk images, links,
                               # progress docs, gap list, scorecard and docs/unsafe.md are current, the kit's PowerShell
cargo xtask scorecard          # regenerate docs/scorecard.md after editing scorecard/*.toml
cargo xtask scorecard --check  # what CI runs
cargo xtask unsafe-report      # list unsafe sites; --base-dir DIR (a checkout) marks the new ones
cargo xtask unsafe-report --write  # regenerate docs/unsafe.md (needs bcachefs-tools/); verify checks it
scripts/unsafe-report.sh BASE  # CI's report: the series applied at HEAD and at BASE (fetches upstream)
cargo xtask port-status        # is bcachefs-tools/ present?
cargo xtask reused OLD NEW     # upstream's changes to the files the port reuses or follows
cargo xtask canary-record F    # write a downloaded canary-result (canary.txt) into row CANARY-1
scripts/verify.sh [phase]      # the full gate: verify + ci + phase checks
python3 -I scripts/ci-findings.py  # did a GitHub job find something, also in a green run? No login; --help
python3 -I scripts/pycover.py OUT.xml   # every tracked test_*.py; line coverage of every tracked
                               # *.py (stdlib sys.monitoring) as SonarCloud's generic report, a table on stderr
```

How the agents work, and who starts whom: [manager](agents/manager.md), [worker](agents/worker.md).

Faster loop while iterating: `cargo test -p xtask --test scorecard` runs one test file;
`cargo clippy -p xtask --all-targets -- -D warnings` is the lint half of the gate. Run the whole
gate before committing.

## The patch series and the Windows build

```sh
scripts/apply-patches.sh     # bcachefs-tools/ = pin (UPSTREAM) + patches/*.patch, branch windows-user
# work in bcachefs-tools/, commit there, then:
scripts/export-patches.sh    # regenerate patches/ from $SHA..HEAD; commit patches/ here
scripts/regen-lock-patch.sh  # rebuild the last patch (Cargo tables + Cargo.lock) on a rebase
cd bcachefs-tools
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel
cargo test  --target x86_64-pc-windows-gnu -p bcachefs-kernel --no-run   # prints the .exe path
wine <that .exe> --test-threads=1 --skip no_torn_reads                    # Wine: image-reader tier only
```

The series has three kinds of patch (0001-0014 upstream edits, then new files, then the Cargo tables and
lockfile last): [layout](agents/layout.md#the-shape-of-the-series).

`scripts/port-tests.sh` (`native`, `wine`, `bcw`, `bcw-wine`, `fixture`, `windows`, `rcu`, `fuzz`, `corpus`, `bundle`, `check-bundle`) holds the port's test commands, for CI
and `scripts/verify.sh` alike. CI runs them with `wine` (Debian/Ubuntu ship no `/usr/bin/wine64`), a fresh
`WINEPREFIX` made by `wine wineboot --init`, and an exact skip list; the native job skips upstream's
two failing backtrace tests. Every skip and ignore, with its reason: [gaps G17](gaps.md#g17-known-ci-exceptions).

**Upstream canary.** `.github/workflows/canary.yml` runs nightly (and on demand) and never
pushes. It blocks nothing, but its run is red when a stage failed or did not run: the later stages, the summaries
and the artifacts still come, then each job's last step, `scripts/canary-verdict.py`, fails the job with one error
that names the stages. `scripts/canary.sh` applies the series on upstream master
(`APPLY_UPSTREAM_REF=master scripts/apply-patches.sh`), runs `cargo check` of the engine for
windows-gnu, and writes the outcome, with the first errors as `reason=` lines, to `canary.txt`: in the
job summary and the `canary-result` artifact. To record it: `gh run download -n canary-result` (manager), then
`cargo xtask canary-record canary.txt` and `cargo xtask scorecard`, and commit. Three more jobs, which are
not recorded: the engine's tests under Wine on master (the summary says whether the series
did not apply or the tests failed), `cargo xtask reused` from the pin to master in the job summary
([layout](agents/layout.md#a-pin-bump-the-reused-files)), and `frontend`: on master it refreshes the locks of
`bcachefs-tools`, `crates/bcw` and `fuzz` with `cargo metadata` (not committed; the drift is in the summary),
fails a stage if bcw's or fuzz's `[patch.crates-io]` differs from upstream's entries for crates they link, then runs
`port-tests.sh bcw` and `bcw-wine`, bcw's clippy for windows-gnu and fuzz's clippy (stage table in the summary and
the `canary-frontend` artifact). And a fourth, `hostile` (on `ubuntu-26.04`, G17): on master it refreshes the locks
of `bcachefs-tools` and `crates/bcw`, builds the series' Linux `bcachefs` as oracle, runs `port-tests.sh corpus
--subset` and then `corpus.py hostile --subset`, all into the runner's temporary directory (never `scorecard/`);
the summary has a stage table, the hostile counts and up to 20 `BAD:` lines, and a crash, a hang or a wrong
answer fails its stage; the `canary-hostile` artifact holds the result files and the log tails, no images (rerun a row locally
with `corpus.py hostile ... --rerun ROW`).

**Reused linux_user modules.** windows_user reuses linux_user's files by path, copying none. The
ones that reach the OS (`kernel`, `percpu`, `sched`, `shrinker`, `spinlock`, `workqueue`) go through
`sys`: an inline module in `os/linux_user/mod.rs` re-exporting rustix, and `os/windows_user/sys.rs`
under the same names. A rebase that adds a rustix call to one of them fails the windows-gnu build
until the name is added to both (decisions.md, 2026-12-06, the `sys` shim).

**The RCU** (`os/windows_user/urcu_core.rs`, the grace periods; `urcu.rs`, liburcu's names over them).
After a change to either, run both:

```sh
(cd crates/rcu-model && cargo test --locked)    # loom: every interleaving of small models, about 20 s; in CI
cd bcachefs-tools                               # stress, 800 s, with the machine otherwise idle:
cargo test --release --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel --lib -- \
  --ignored --exact os::rcu_tests::stress
```

What each was shown to catch, and how the 800 s came about: decisions.md, 2026-12-13, "the RCU is checked by
models". A new kind of mistake worth a test is worth breaking the code for, to see the test fail.

The Linux oracle is a plain upstream build: `git worktree add --detach /var/tmp/bcw/upstream-pin
<pinned sha>`, then `RUSTUP_TOOLCHAIN=1.100.0 CARGO_TARGET_DIR=/var/tmp/bcw/oracle-target cargo
build --release` in it (about 1.5 minutes); the worktree has no `rust-toolchain.toml` of ours, hence
the variable. `no_torn_reads` is a stress test that takes minutes under Wine.

**Encrypted filesystems.** Make a locked one with content as the corpus does (image files only):

```sh
$ORACLE format --encrypted --no_passphrase --source=some-dir scratch.img
$ORACLE set-passphrase scratch.img          # asks, or takes a line from stdin
wine bcw.exe list -R scratch.img            # asks; or < passphrase.txt
wine bcw.exe list -R --passphrase-file passphrase.txt scratch.img
scripts/console-test.sh                     # the engine's console test, on a terminal of its own
```

## Real-device tests

Only in the dev container, only on the whitelisted test partitions, and **each run erases them**
(AGENTS.md 1.1; the rule and the cases: [test-images](contracts/test-images.md#real-devices-2026-12-13)).
Needs the patched `bcachefs-tools/`, the Linux oracle above and a `WINEPREFIX` (`wine wineboot --init`).

```sh
scripts/realdev.sh selftest                     # what the guard refuses; touches no device
scripts/realdev.sh run                          # every case; results in scorecard/realdev-results.toml
scripts/realdev.sh run dev-encrypted            # one case: erases partition 4 only, 1-2 minutes
scripts/realdev.sh run --full-hash dev-plain    # one case, the whole partition hashed before and after
```

Two test drives are known, both on USB. The dev container's `testdrive.sh` lists their partitions and nothing else:

- The first, an SD card in the recorded results: `N` is `/dev/bcachefs-testN`. A run without `--on` takes these.
- A hot-pluggable NVMe drive in a USB enclosure, for speed, TRIM and 4096-byte sectors: `nvmeN` is `/dev/bcw-hot/nvmeN`. The host's
  `install-nvme-testdrive.sh` (in the dev container's `host/`) partitions it once and installs a udev rule and a unit, which copy each partition's
  device node into a directory the container sees on plug-in and remove it on unplug. The whole disk never appears there.
  `testdrive.sh path nvme` lists a node only if sysfs says it is that partition of that model on USB; `realdev.sh` adds its own
  checks. Trimmed blocks need not read as zeros.

The second is used only when named, and its results are printed, not recorded:

```sh
../.devcontainer/testdrive.sh nvme --strict            # plugged in? USB 3? TRIM on? opens no device
scripts/realdev.sh run --on nvme1 dev-plain            # erases nvme1
scripts/realdev.sh run --on nvme1,nvme2,nvme3 dev-ec   # a case takes the first as many as it needs
../.devcontainer/host/test-nvme-testdrive.sh           # tests of the drive's scripts; no device, no root
```

## Fuzzing

What the targets are and what they found: [hardening](hardening.md#fuzz-targets-safe-4). By hand, 10 minutes of one
target, as `fuzz.yml` does it (the corpus in WORK is used again; inputs that crash are in `WORK/findings`):

```sh
python3 -I fuzz/seed.py "$ORACLE" SEEDS
(cd fuzz && cargo fuzz build --sanitizer none --features libfuzzer journal)   # prints where the program is
BCW_FUZZ_SEEDS=SEEDS scripts/fuzz.sh PROGRAM 10 WORK
```

A finding of a `Fuzz` run on GitHub, replayed (the artifact holds the input and its seed image):

```sh
gh run download RUN -n fuzz-journal -D /var/tmp/finding
cd fuzz && BCW_FUZZ_SEEDS=/var/tmp/finding cargo fuzz run --sanitizer none --features libfuzzer journal /var/tmp/finding/crash-...
```

## The kit for a real Windows PC

The test that is run by hand on a real Windows PC ([real-windows-test](real-windows-test.md)); nothing here
touches a device of the computer it runs on.

```sh
scripts/real/kit.sh OUT [BUNDLE]          # OUT/winbcachefs-real-kit-COMMIT.zip; without BUNDLE one is made
scripts/real/manifest.sh --tree DIR M.tsv # the manifest of any directory (a generated tree)
scripts/real/manifest.sh --bcw BCW IMG M.tsv   # of an image, read by bcw built for Linux
scripts/winvm/kit-check.sh ZIP OUT IMG:PART:M.tsv...   # the kit in the VM from `clean`, IMG as USB disks
scripts/real/harness/check.sh             # the kit's test-real.ps1 on Linux pwsh, bcw.exe under Wine (verify runs it)
scripts/real/harness/run.sh ZIP WORK ARGS # one test-real.ps1 run that way (PWSH=path of pwsh)
```

## Checking upstream facts

Every upstream fact in the docs names the file and SHA it was read at. To re-check after a rebase:

```sh
git -C bcachefs-tools log -1 --format='%H %cs'
sed -n 222,224p bcachefs-tools/fs/mod.rs                       # the OS-port hook
grep -E '^\s*(pub )?mod ' bcachefs-tools/os/linux_user/mod.rs  # the OS-port modules
sed -n '/pub enum MetadataVersion/,/^}/p' bcachefs-tools/fs/format.rs
```

## Keeping the progress documents true

1. Work picks a gap from [gaps.md](gaps.md) (highest-ranked, not claimed).
2. When work lands, flip the rows it proves in `scorecard/*.toml`. A `done` row names evidence: a
   command, a test, a commit. Run `cargo xtask scorecard` and commit `docs/scorecard.md`.
3. Update the gap's evidence, and [ROADMAP.md](../ROADMAP.md) if a phase or a stage
   gate moved.
4. In every progress document you touched, bump the status line (`Last updated`, `Change`); a
   contract also gets a dated row in its `## Revision history`. A stage gate (W1-W13) is a row in
   `scorecard/stage-gates.toml`: run `cargo xtask roadmap` after changing one.
5. A contract change also needs a decision entry ([decisions.md](agents/decisions.md)).

Progress documents: `ROADMAP.md`, `docs/architecture.md`, `docs/gaps.md`, `docs/parity.md`,
`docs/performance.md`, `docs/hardening.md` and everything in `docs/contracts/`. The list is
`PROGRESS_DOCS` in `xtask/src/progress.rs`.

## Test images

Never commit images; the hygiene gate rejects them. Make one by hand with Linux `bcachefs`:

```sh
mkdir -p images && truncate -s 64M images/scratch.img
bcachefs-tools/target/release/bcachefs format --source=./some-dir images/scratch.img
```

(Image files only; never a real device: AGENTS.md §1.1.) The corpus design is in
[test-images](contracts/test-images.md).

**The test-image generator** is the separate repository bcachefs-test-images (decision 2026-12-21), pinned by
`CORPUS`. Its checkout is `${BCW_CORPUS:-../bcachefs-test-images}`, beside this one; for a worktree under
`/var/tmp`, set `BCW_CORPUS`. Its `README.md` and `docs/format.md` are the reference for `bti`:

```sh
scripts/corpus-fetch.sh                      # the checkout at the pin (cloned if missing); prints its path
export BCW_CORPUS=$(scripts/corpus-fetch.sh) # what corpus.py, realdev.py, fuzz/seed.py and the tests read
"$BCW_CORPUS/bti" list --profile windi-full  # the rows; `bti gen ROW DIR` makes one tree and its manifest
"$BCW_CORPUS/bti" build --out /var/tmp/bcw/images/try --row names --bcachefs-bin "$ORACLE"
```

`scripts/lib.sh` has `build_writer DIR` (the lz4/gzip writer: its `writer/build-writer.sh` at our `UPSTREAM` pin)
and `build_fixture DIR [ORACLE]` (`bc-fixture`: its `fixture/build.sh --tools bcachefs-tools --target-dir ...`; with
`BCW_FIXTURE` set, that binary is taken as it is). `scripts/corpus-fetch.sh` refuses a checkout at another commit or
with changes; `BCW_CORPUS_UNPINNED=1` takes it anyway (a session working on both repositories). Moving the pin:
edit `CORPUS`, run `scripts/verify.sh 1`, raise floors if counts grew.

**Subvolumes and snapshots** (`bc-fixture`, bcachefs-test-images' `fixture/`, Linux only; decisions.md, 2026-12-19
and 2026-12-21, the W6 plan). `format
--source` makes none, and upstream's `subvolume` commands need a mount, so the fixture writer adds them to an image
file afterwards, through fs/'s own transactions. It writes no file data: content comes from `--source`, and a
"changed after the snapshot" file is a staged one renamed over the old. It refuses anything but an existing regular
file outside `/dev`, `/host-dev`, `/proc` and `/sys`.

```sh
FIXTURE=$(scripts/port-tests.sh fixture)            # built against bcachefs-tools/; BCW_ORACLE=... runs its tests
cat > ops.txt <<'OPS'
mkdir /snaps
snapshot / /snaps/s1 ro       # SRC must be a subvolume's root; `ro` makes it read-only
rename /.stage/a.v2 /base/a   # replaces /base/a, in the live subvolume only
unlink /base/b
subvol /vol
mkdir /vol/x
touch /vol/x/empty 0644 1700000000123456789   # an empty file, its times in ns
OPS
"$FIXTURE" images/scratch.img ops.txt              # exit 0 done, 1 an op failed, 2 refused
$ORACLE fsck -n images/scratch.img && $ORACLE list -b subvolumes images/scratch.img
```

Paths are absolute; a byte outside `!`..`~` (and `\`) is written `\xHH`, as bti's `manifest.esc()`. Its image
tests run with `BCW_ORACLE=$ORACLE scripts/port-tests.sh fixture`; without the variable they say "not run".
`bc-fixture --damage IMAGE OPS` also takes the ops that break an image on purpose, for the corpus `DAMAGED` rows:
`dangling-subvol PATH ID` (a subvolume dirent to a subvolume that does not exist), `subvol-loop PATH` (a dirent,
outside subvolume 1, back to it), `drop-subvol PATH` (the subvolume key of the subvolume rooted at PATH deleted).
Without `--damage` such a line is refused (exit 2). `bcw subvolumes IMAGE` lists what an image holds.

**The corpus subset in CI.** The `port-corpus` job of `.github/workflows/ci.yml` runs
`corpus.py check --subset` on every push: bcw.exe under Wine against the seeded generator, bcw on
Linux and the series' Linux `bcachefs` (as format and show-super oracle: the series leaves Linux
behaviour unchanged, so a second, pure upstream build would cost a build for nothing), on the rows
of bti's profile `windi-subset` (`v1.40-plain`, `compress-zstd`, `names`, `v1.37-empty`, `casefold`, `multi-2dev`, `encrypted`,
`snapshots`) plus every refusal row, the damaged rows and the output-limit check. `snapshots` takes its subvolumes and
snapshots from the fixture writer, which the job builds (`port-tests.sh fixture`) and passes as `FIXTURE` (WRITER
`""`); the canary passes none, so there the row and its damaged copies are BLOCKED. Each job that needs the generator
clones it beside the checkout with `scripts/corpus-fetch.sh`. Left out, each for a reason: `compress-lz4` and
`compress-gzip` need the corpus writer (a second upstream build with a patch, G6); `unclean` kills
the format at a time tuned to one computer, so what it writes varies by machine; `big-dir` (5000
files) is the slowest row under Wine and its code path (a multi-node dirent btree) is the only
thing it adds; `snapshots-deep` (72 chained snapshots, 2991 paths) is slow and adds only the
skiplist path of the ancestor check; the other old-version rows share `v1.37-empty`'s path (an empty image opened with
its root made in memory). The full corpus and the full hostile run stay with `scripts/verify.sh 1`.
Locally: `scripts/port-tests.sh corpus --subset WORK ORACLE RESULTS "" FIXTURE`. The canary's `hostile` job runs
the hostile run on the same rows on upstream master nightly (`corpus.py hostile --subset WORK EXE RESULTS`:
7 rows, 224 variants; only after `check --subset` has built them in WORK).

**Windows in CI.** Two jobs of `ci.yml` run on `windows-latest`, GitHub's Windows Server. Both are
`continue-on-error` until they have run ([G17](gaps.md#g17-known-ci-exceptions)); no result exists yet.

- `port-windows`, for windows-gnu (linked by the runner's MinGW) and windows-msvc: `scripts/port-tests.sh windows
  TARGET` in Git Bash, which is the engine's tests with Wine's skip list, then `crates/bcw`'s.
- `port-windows-corpus`, windows-gnu: the images cannot be made on Windows, so `port-corpus` packs them with what
  the oracle and bcw on Linux answered ([the bundle](contracts/test-images.md#the-bundle)) into the artifact
  `corpus-bundle`, kept 3 days. `bcw.exe` reads them on Windows and is compared with those answers. The counts are in
  the job summary, not in `scorecard/`, whose counts are Wine's. The first 10 failures are also error annotations,
  which `scripts/ci-findings.py` shows without a login.

Not run there: the console test and typed passphrases (they need a Unix terminal), raw disks, the Linux programs.
Both, on Linux, where `bcw.exe` runs under Wine:

```sh
scripts/port-tests.sh windows x86_64-pc-windows-gnu      # msvc needs a Windows machine: no linker here
scripts/port-tests.sh bundle WORK ORACLE DIR             # bti build --reuse: takes the images WORK has, builds the
                                                         # others (snapshots and its damaged copies with bc-fixture);
                                                         # DIR is new
scripts/port-tests.sh check-bundle DIR RESULTS
```

A bundle from CI (`gh run download RUN -n corpus-bundle -D DIR`) is checked the same way.
