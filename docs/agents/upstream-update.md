# Updating the series to a newer upstream

The repeatable procedure for moving `patches/` from the pin in `UPSTREAM` to a newer upstream commit, and what the
first such update cost. Worked out in the trial of sessions up1 and up1b (2026-12-17, pin `11c35f7` to master
`66f0d49`, v1.40.2); each step, failure and fix of that run is in [upstream-trial.md](upstream-trial.md). The layout
rules it follows are [layout.md](layout.md) (the shape of the series, the reused files).

An update is a dedicated session, on a branch, in a worktree with its own clone, so main's `bcachefs-tools/` stays
at the pin and main's gates keep passing. It is not merged until every step below passed and the owner decided.

## 0. Set up

```sh
git worktree add -b upstream-update /var/tmp/upd/wt main
cd /var/tmp/upd/wt
git clone -q /workspaces/winbcachefs/bcachefs-tools bcachefs-tools      # or a fresh clone of upstream
git -C bcachefs-tools fetch -q origin master
export CARGO_TARGET_DIR=/var/tmp/upd/target GIT_PAGER=cat GIT_EDITOR=true
OLD=$(sed -n 's/^sha=//p' UPSTREAM); NEW=$(git -C bcachefs-tools rev-parse origin/master)
git -C bcachefs-tools log -1 --format='%H %ci %s' $NEW                 # record sha, date, subject
git -C bcachefs-tools rev-list --count $OLD..$NEW                       # commits
git -C bcachefs-tools diff --shortstat $OLD $NEW                        # files
```

## 1. Apply the series

On a branch at `$NEW` in the clone, patch by patch, classing each the same way:

```sh
git -C bcachefs-tools checkout -q -B windows-user $NEW
for p in patches/*.patch; do
  git -C bcachefs-tools apply --check "$PWD/$p" && echo "clean $p" ||
  { git -C bcachefs-tools apply --check -C1 "$PWD/$p" && echo "fuzz $p" || echo "conflict $p"; }
  git -C bcachefs-tools am -3 "$PWD/$p" || break    # fix by hand, `git am --continue`
done
```

- The first group ([layout.md](layout.md), today `0001`..`0006`) edits upstream files: read upstream's commits on
  each conflicting file
  (`git log $OLD..$NEW -- FILE`) before resolving. Keep the intent, take upstream's new shape.
- The second group (today `0007`..`0014`) is new files under `os/windows_user/`: they apply clean; their breakage
  shows in step 2.
- The last patch (Cargo tables and `Cargo.lock`) conflicts every time upstream touches a manifest. Rebuild its
  `Cargo.toml` hunks on upstream's layout by hand (`scripts/regen-lock-patch.sh` stops at the same conflict),
  start the lock from upstream's, let `cargo metadata` add what is missing, redo the advisory bumps
  ([dependencies.md](dependencies.md)) with `cargo update --precise`, and compare the package delta against
  upstream's lock with the old series' delta: it should be the same.

## 2. Build, and follow upstream's interface changes

```sh
(cd bcachefs-tools && cargo check -p bcachefs-kernel)                                    # Linux
(cd bcachefs-tools && cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel)     # Windows
cargo xtask reused $OLD $NEW                                                             # read every "Followed" file
```

- A Windows error is usually upstream moving an item into a shared `os/*.rs` that `linux_user` brings in by
  `#[path]`, or `fs/` taking a constant from the os layer. Do what `linux_user` now does, in the same shape.
- Fold each fix into the patch that owns the file (`git commit --fixup=<sha>`, then
  `git rebase --autosquash $NEW`, non-interactive), not as a new patch. If the fix is needed for `fs/` to build at
  all, it belongs in the skeleton ("Add the os/windows_user skeleton").
- Each "Followed" file of `cargo xtask reused` gets a word: no effect, adapted (where), or open.

## 3. Our crates on the new engine

The front end and the fuzz crate link `fs/` but have their own workspaces and locks; the canary does not build them.

```sh
diff <(sed -n '/^\[patch.crates-io\]/,/^\[/p' bcachefs-tools/Cargo.toml) \
     <(sed -n '/^\[patch.crates-io\]/,/^\[/p' crates/bcw/Cargo.toml)       # repeat what fs/ needs of upstream's
for d in crates/bcw fuzz; do (cd $d && cargo metadata --format-version 1 >/dev/null); done
# then `cargo update -p X --precise V` until every package the lock shares with bcachefs-tools/Cargo.lock has
# the same version and source (git branches resolve to today's head otherwise)
(cd crates/bcw && cargo clippy --locked --all-targets -- -D warnings)
(cd fuzz && cargo clippy --locked --all-targets -- -D warnings)
```

`crates/bcw/src/engine.rs` and `unlock.rs` are where `fs/`'s API changes land (options, superblock printing, dirent
iteration, error matching). Mirror what upstream's own commands (`src/commands/*.rs`) now do.

## 4. Oracle, writer, tests

```sh
git -C bcachefs-tools worktree add --detach /var/tmp/upd/upstream $NEW
(cd /var/tmp/upd/upstream && RUSTUP_TOOLCHAIN=1.100.0 CARGO_TARGET_DIR=/var/tmp/upd/oracle-target cargo build --release)
git -C bcachefs-tools worktree add --detach /var/tmp/upd/writer $NEW
git -C /var/tmp/upd/writer apply "$PWD/scripts/corpus/writer-fix.patch"   # G6; still needed if it applies
(cd /var/tmp/upd/writer && RUSTUP_TOOLCHAIN=1.100.0 CARGO_TARGET_DIR=/var/tmp/upd/writer-target \
   cargo build --release --bin bcachefs)
ORACLE=/var/tmp/upd/oracle-target/release/bcachefs WRITER=/var/tmp/upd/writer-target/release/bcachefs
scripts/port-tests.sh native -p bcachefs-kernel
scripts/port-tests.sh wine
scripts/port-tests.sh bcw && scripts/port-tests.sh bcw-wine && scripts/port-tests.sh rcu
scripts/port-tests.sh corpus /var/tmp/upd/corpus $ORACLE scorecard/corpus-results.toml $WRITER   # a fresh directory
python3 -I scripts/corpus/corpus.py hostile /var/tmp/upd/corpus \
    $CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe scorecard/hostile-results.toml       # nothing else running
cargo xtask ci && cargo xtask verify
```

After step 5, `scripts/corpus/build-writer.sh` and `scripts/verify.sh 1` build the same oracle and writer from
`UPSTREAM` themselves.

## 5. The format, then the pin

```sh
grep -n "pub const MIN\|pub const CURRENT" bcachefs-tools/fs/format.rs
sed -n '/pub enum MetadataVersion/,/^}/p' bcachefs-tools/fs/format.rs | tail -3
git -C bcachefs-tools diff $OLD $NEW -- fs/format.rs                 # struct Sb's fields: superblock.py, fuzz/
```

A new `CURRENT` or `MIN` changes the [on-disk contract](../contracts/on-disk-format.md), the corpus (a new
milestone image) and W1; it needs a dated entry in [decisions.md](decisions.md), which is the owner's.

Only when steps 2-4 pass: write the new `sha`, `short` and `date` into `UPSTREAM`, run `scripts/export-patches.sh`,
and prove the series applies on a fresh clone at `$NEW` to the same tree:

```sh
git clone -q --no-checkout bcachefs-tools /var/tmp/upd/fresh && git -C /var/tmp/upd/fresh checkout -q --detach $NEW
git -C /var/tmp/upd/fresh am -q "$PWD"/patches/*.patch
[ "$(git -C /var/tmp/upd/fresh rev-parse HEAD^{tree})" = "$(git -C bcachefs-tools rev-parse HEAD^{tree})" ]
```

The docs that name the pin (the "Target" of the status lines, gaps.md's "re-check after a rebase" items, the
scorecard notes) follow in the merge, after the owner's decision; contracts with the decisions.md entry.

## Measured effort, 11c35f7 to 66f0d49

546 upstream commits, 507 files, 11 days of upstream work. Agent wall clock with reading included; a person new
to upstream's percpu rewrite would need longer on 0003. Patch numbers in this section are those of the series
before the trial (14 patches); the trial added one, so the old 0005..0014 are now 0006..0015.

| Part | Result | Time |
|---|---|---|
| Apply (up1) | 8 of 14 clean; 0001, 0005 by 3-way; 0002, 0004, 0014 by hand; 0003 redesigned | about 55 min, summed per patch |
| Windows build | 10 errors, 2 causes (shared `os/stacktrace.rs`, zlib constants from `os/`), both folded into the skeleton | 10 min |
| Front end and fuzz | 2 lock and manifest causes (upstream's new git dependencies and `[patch]`; our root workspace caught `fs/`), 8 compile errors from 5 interface changes | 50 min |
| Tests | all pass at the first run once built: native 141, Wine 164 + console, bcw 12 + 12 under Wine, RCU models 9, corpus 20658 of 20658 on 18 images, hostile (upstream-trial.md) | the runs, about 1.5 h of machine time |
| Format | unchanged: 0.14 to 1.40 at both | 5 min |

Of the failures, upstream interface changes: 4 (stacktrace, zlib constants, the engine API bcw uses, the new
dependencies); ours adapted: 1 (the root workspace's `exclude`). No behaviour change of upstream showed in a test.

## What will conflict again

- `os/linux_user/percpu.rs` (0002, 0003): upstream reworks it often; 0003 had to be redesigned this time.
- `Cargo.toml`, `fs/Cargo.toml`, `Cargo.lock` (0014): every time upstream touches a manifest.
- `fs/journal/read.rs` (0004): imports, until upstream fixes G25 and the patch goes.
- `os/linux_user/sched.rs`, `mod.rs` (0001) and `fs/mod.rs` (0005): context drift.
- Shared `os/*.rs` that `linux_user` takes by `#[path]`: each new one is a Windows build error. Next likely
  `os/iattr.rs` (30c91c19f: "the inode is about to be userspace's too").
- `crates/bcw/src/engine.rs` against `fs/`'s API: options, superblock printing, dirents, errors.
- The canary (`.github/workflows/canary.yml`) checks only the Windows engine build; this time it would have shown
  the 10 Windows errors but not the lock, manifest and front-end failures of step 3.
