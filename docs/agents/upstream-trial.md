# Upstream trial up1: the series on upstream master (2026-12-17)

The record of session up1, written as it went, so a stop leaves where it stood. Not a merge: the result is on
branch `upstream-trial`; the procedure it led to is [upstream-update.md](upstream-update.md).

- Old pin: `11c35f7` (2026-12-04). New base: upstream master `66f0d4964a367d006e91e6a592eef4785eec3de5`
  ("v1.40.2", committed 2026-12-15 17:30 -0500), fetched 2026-12-17: 546 commits, 507 files ahead of the pin.
- Where: worktree `/var/tmp/up1/wt` (branch `upstream-trial`) with its own `bcachefs-tools/` clone, so main's
  `bcachefs-tools/` stayed at the pin.
- How each patch was classed: `git apply --check` on a pristine index of the new base (exact), then `-C1`
  (fuzz: context only), then `git am -3`.

## Per patch

| Patch | Result | Files | What upstream changed there | Fix | Time |
|---|---|---|---|---|---|
| 0001 linux_user sys module | fuzz: one hunk's context (`sched.rs` imports), `am -3` merged it | os/linux_user/sched.rs | e378cdab, 50294c8c: `ThreadRef`, `memalloc_flags_*` in sched; `use core::ptr::{null_mut, NonNull}` | none; checked no new `rustix::` call in kernel/sched/shrinker/spinlock | < 5 min |
| 0002 percpu reserve/commit | conflict | os/linux_user/percpu.rs | 73bc4002 (slots in an RCU array, no `MAX_CPUS`, `STATE` a `Locked<ByteLock, State, RcuArray>`), f0054228 (sums in place) | kept upstream's (no slot limit, `print_threads()` on mmap failure) with our `reserve`/`commit`; `dynamic_alloc`'s commit loop now walks chunks, since `possible_cpus()` yields chunks, not CPU ids | 10 min |
| 0003 percpu slot given back without the lock | conflict, **redesigned** | os/linux_user/percpu.rs | the same rewrite: no `MAX_CPUS`, so our fixed `SLOT_FREE: [AtomicBool; MAX_CPUS]` has nothing to size it by; upstream's `Slot::drop` still takes `STATE.lock()` (the Windows exit hang is still there upstream) | same intent, unbounded: each slot gets a `&'static AtomicBool` (leaked, as chunks are), kept by slot id in `State::slot_free` under the lock; `Slot` holds its flag, its destructor sets it with no lock; `thread_init()` takes the first set flag under the lock. Not a flag in the RCU array: a rebuild copies the array and would lose a flag set on the old copy | 20 min |
| 0004 journal replay layout (G25) | conflict: imports only | fs/journal/read.rs | upstream imports `ThinRef` now (journal read rework, cf815d2a, 33661e01, …); `JournalReplay::alloc` is unchanged, **G25 is not fixed upstream** | both imports kept | 3 min |
| 0005 the cfg hook | fuzz: `fs/mod.rs` hunk 2 moved (line drift); `am -3` merged it | fs/mod.rs | unrelated edits nearby | none; hook and `path_to_cstr` checked | 3 min |
| 0006..0013 os/windows_user | clean | os/windows_user/ only | (new files) | none at apply time; see the build below | 0 |
| 0014 Cargo tables and lock | conflict (as designed) | Cargo.toml, fs/Cargo.toml; futex/Cargo.toml merged | root: `[workspace.dependencies]` (pin-init, bitvec from git), `walkdir`, `linux-keyutils` line moved; fs: tables split into both-builds / `cfg(kernel)` / `cfg(not(kernel))`, comments reworded ("Userspace only" dropped), `bcachefs-shim`/`pin-init` moved into `cfg(not(kernel))` | Cargo.toml hunks rebuilt by hand on the new layout: Linux userspace deps into `cfg(all(not(kernel), not(windows)))` (as futex's already were), Windows deps into `cfg(all(not(kernel), windows))`. `regen-lock-patch.sh` would stop at the same 3-way conflict. Lock: upstream's + `cargo metadata`, then the three RUSTSEC bumps again (`cargo update --precise`: ctutils 0.4.4, rustix 1.1.6, serde_json 1.0.157; upstream still has the old ones). Package delta against upstream's lock identical to the old series' (6 added, 3 replaced) | 15 min |

Apply phase: 4 of 14 patches needed a hand (0002, 0003, 0004, 0014), 2 merged by 3-way (0001, 0005), 8 clean. Times
are an agent's wall clock with reading included; a person new to the percpu rewrite would need longer on 0003.

## Build and test on the new base (session up1b)

Each failure is classed **upstream** (upstream changed behaviour or an interface our port must follow) or
**ours** (our patch needed adapting). Time: a run's own duration where it says "(build)" or names a run, measured;
for a fix, the agent's estimate. The measured wall-clock spans, and why up1's per-patch minutes above could not be
checked, are in [upstream-update.md](upstream-update.md#measured-effort-11c35f7-to-66f0d49).

| Step | Result | Failure | Class | Fix | Time |
|---|---|---|---|---|---|
| `cargo check -p bcachefs-kernel` (Linux) | pass, first try | none | | | 1.5 min (build) |
| `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel` | 10 errors, then pass | `stacktrace::save`/`save_thread` missing (13b0b715e, 9822f3a3e moved saving a stack into a shared `os/stacktrace.rs` each port brings in by `#[path]`); `zlib::MAX_WBITS`, `DEFAULT_COMPRESSION`, `BEST_SPEED`, `BEST_COMPRESSION`, `DEFAULT_STRATEGY` missing (266ecbe1e: fs/ takes the constants from `os::compress::zlib`, typed) | upstream (interface) | as linux_user does: `os/windows_user/stacktrace.rs` brings in `../stacktrace.rs` (its `save()` calls our `save_tsk`, unimplemented as before, under `CONFIG_STACKTRACE` exactly as the old fs/util/backtrace.rs did); the five constants in `windows_user::compress::zlib` from `shim_bindings`. Both folded into 0006 (the skeleton: fs/ needs them to build at all) by `--fixup` + `rebase --autosquash`; 0010 rebased clean on it | 10 min |
| Linux oracle: pure upstream 66f0d49, `cargo build --release` (Rust 1.100.0) | pass, `bcachefs version` 1.40.2 | none | | | 4.7 min (build) |
| Corpus writer: 66f0d49 + `scripts/corpus/writer-fix.patch` | applies clean, builds | none: G6's zero-size mempool (`Mempool::with_size(1, size)` in `init_features`) is still upstream | | `build-writer.sh` takes the SHA from `UPSTREAM`, so built by hand the same way for the trial | 4.7 min (build) |
| `scripts/port-tests.sh native -p bcachefs-kernel` | pass: 141 + 7 doctests | none | | | 3.8 min |
| `scripts/port-tests.sh wine` | pass: 164 (3 ignored, 1 skipped as always), console test ok | none | | | 4.4 min |
| `scripts/port-tests.sh rcu` | pass: 9 | none | | | < 1 min |
| `scripts/port-tests.sh bcw` | `--locked` refused: `crates/bcw/Cargo.lock` lacks the engine's new dependencies | upstream added `bitvec`/`pin-init` (git, `[workspace.dependencies]`) and replaced its `num-traits` patch by a `funty` one | upstream (dependencies) | `crates/bcw` and `fuzz` repeat upstream's `[patch.crates-io]`: `num-traits` line now upstream's `funty` line; locks by `cargo metadata`, then `cargo update --precise` to upstream's revisions (pin-init 1293076, g2p a0bf3f3, libc 0.2.191): every package both locks share now matches the engine's lock | 15 min |
| (same) `fuzz` lock | `workspace.dependencies was not defined` for `bcachefs-tools/fs` | cargo checks workspace roots it has *already loaded* for any ancestor before reading nearer manifests: `fuzz` loads `crates/bcw-core` (a member of our root workspace) first, so `bcachefs-tools/fs` was taken as a member of *our* root, which has no `[workspace.dependencies]`. Shown with a scratch crate: `bcw-core` then `bcw` fails, `bcw` alone or `bcw-core` then `bcachefs-kernel` works | ours (latent; upstream's first workspace inheritance exposed it) | root `Cargo.toml`: `exclude` gets `"bcachefs-tools"` | 15 min |
| `scripts/port-tests.sh bcw` | 8 compile errors in `crates/bcw` | `OpenFs::open`/`read_super_silent` take `OptsGiven` (5ec55796c); `sb_to_text` takes `SbFieldTypes`, a set (40c59abb1); `BchError::matches` takes an `Errno`, not `c::ENOENT`; `dirent::readdir` takes `&mut impl DirEmit`, `emit` a `DType`; `SubvolInum::subvol` is `u32` (clippy: a cast to itself) | upstream (interface) | `crates/bcw/src/engine.rs`, `unlock.rs`: `OptsGiven::default()` with the same setters (they equal upstream's new `READ_OFFLINE` preset, ac34ab698, which lives in upstream's binary crate, not in `fs/`); `SbFieldTypes::ext \| SbFieldType::errors` (show-super's default is still ext + errors); `Errno::ENOENT`; `&mut Names`; `DType`; the cast dropped. Then `bcw` 12 pass, `bcw-wine` 12 pass, `fuzz` clippy clean | 20 min |
| `cargo xtask ci` | pass | none | | | 15 s |
| `cargo xtask verify` | only failure: the link to `upstream-update.md` (written in item 4); kit harness 33 of 33 with bcw.exe of this tree | none from the update | | | 5.6 min |
| Corpus, a fresh image directory written by the new oracle and writer | pass: 18 images, 20658 of 20658 checks; `scorecard/corpus-results.toml` unchanged | none | | | 8 min |
| Hostile corpus (576 variants) | **3 crashes**, 573 clean, 0 hangs | `v1.33-empty/flip-00-block16128`, `flip-20-…`, `v1.37-empty/flip-15-block16128`: panic at `fs/sb/io.rs:351`, `field()`'s `expect("a section, its extent checked")`, on a superblock section whose length is past the superblock's end. Since efb9417c8 (2026-12-06) `validate_bytes()` runs `repair()` before `validate()`, and `repair()` walks every section with `field()` before `validate()` has checked their extents. The same images: main's bcw.exe (pin 11c35f7) refuses them (`invalid_sb_field_size`, `invalid_sb_layout_superblocks_overlap`); pure upstream 66f0d49 on Linux, `bcachefs show-super`, dumps core | **upstream (behaviour: a regression)** | new patch `0005 sb/io: repair() walks only the sections that fit`: `field_fits()` (not empty, within the superblock, as `validate()`'s walk checks) bounds `repair()`'s walk, so `validate()` reports the section; test `sb::io::tests::section_past_the_end` (u64s 0, 2^20, 2^32-1) panics without the change, passes with it. In the upstream-edit group, so the old 0005..0014 are now 0006..0015 (layout.md, dependencies.md follow; dated records keep the numbers they had). For G18: to report upstream with the other | 35 min |
| Everything again on the 15 patches (`/var/tmp/up1/tools/rerun.sh`, logs `/var/tmp/up1/r2/`) | Linux and Windows check pass; native 142, Wine 165 + console, bcw 12 + 12 under Wine pass; corpus 20658 of 20658 (its images rebuilt, so the hostile variants differ from the first run's) | none | | | 19 min to the corpus's end |
| Hostile again (576) | **0 crashes**, 573 clean, **3 hangs**: `compress-zstd/flip-03`, `flip-05`, `encrypted-zstd/flip-03` | each after bcw's work was done (its last line printed): `wine: Unhandled page fault on read access to FFFFFFFFFFFFFFFF at address 00006FFFFFC6F27B (thread 0024), starting debugger...`, and Wine's debugger waits | **neither: pre-existing, under Wine** | none in the trial; see below | 33 min |
| The hang, measured | not from the update | the first variant 150 times each in a fresh Wine session, new and old bcw.exe interleaved: 0 faults either. As the harness calls it (`corpus.hostile_one()`, one wineserver kept): **new bcw.exe 3 hangs in 75, main's (pin 11c35f7) 4 in 74**, same address. The two rows' 64 variants through `corpus.hostile_shard()` with main's bcw.exe: 1 hang, same fault. Wine 10.0 (Debian 10.0~repack-6), as in [wine-exit.md](wine-exit.md). Main's recorded 576 clean came from another set of random variants (they follow the images' content) | | for main, not this trial: a gap of its own | 25 min |
| Hostile, the two rows again, `--rerun compress-zstd --rerun encrypted-zstd`, machine idle | 575 clean, 0 crash, **1 hang** (`encrypted-zstd/flip-01`, the same exit fault) | as above | pre-existing | not rerun further: rerunning until it comes out clean would hide it | 5 min |

**Result of item 2:** everything passes on the new base except the hostile corpus's hang count (1, floor 0), whose cause
is not the update: main's own bcw.exe hangs the same way at the same rate. So `UPSTREAM` stays at 11c35f7 (item 3:
only if everything passes); the bump is one commit (upstream-update.md, step 5).

`cargo xtask reused 11c35f7 66f0d49` also lists, among files we follow: `fs/util/prompt/userspace.rs` (b0d594dee,
systemd-ask-password's build-time path: Linux only, nothing to mirror in `windows_user/prompt.rs`) and
`os/linux_user/mod.rs` (30c91c19f, `pub mod iattr` from `../iattr.rs`). `os::iattr` is used only by kernel-only
modules today (`fs/posix/acl.rs`, `xattr.rs` behind `cfg(kernel)`), so windows_user does not add it yet; the commit
says the inode "is about to be userspace's too", so the next update will likely need `#[path = "../iattr.rs"] pub
mod iattr;` in `windows_user/mod.rs`. Not added now: no caller, minimal diff.
