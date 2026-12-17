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
**ours** (our patch needed adapting).

| Step | Result | Failure | Class | Fix | Time |
|---|---|---|---|---|---|
| `cargo check -p bcachefs-kernel` (Linux) | pass, first try | none | | | 1.5 min (build) |
| `cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel` | 10 errors, then pass | `stacktrace::save`/`save_thread` missing (13b0b715e, 9822f3a3e moved saving a stack into a shared `os/stacktrace.rs` each port brings in by `#[path]`); `zlib::MAX_WBITS`, `DEFAULT_COMPRESSION`, `BEST_SPEED`, `BEST_COMPRESSION`, `DEFAULT_STRATEGY` missing (266ecbe1e: fs/ takes the constants from `os::compress::zlib`, typed) | upstream (interface) | as linux_user does: `os/windows_user/stacktrace.rs` brings in `../stacktrace.rs` (its `save()` calls our `save_tsk`, unimplemented as before, under `CONFIG_STACKTRACE` exactly as the old fs/util/backtrace.rs did); the five constants in `windows_user::compress::zlib` from `shim_bindings`. Both folded into 0006 (the skeleton: fs/ needs them to build at all) by `--fixup` + `rebase --autosquash`; 0010 rebased clean on it | 10 min |

`cargo xtask reused 11c35f7 66f0d49` also lists, among files we follow: `fs/util/prompt/userspace.rs` (b0d594dee,
systemd-ask-password's build-time path: Linux only, nothing to mirror in `windows_user/prompt.rs`) and
`os/linux_user/mod.rs` (30c91c19f, `pub mod iattr` from `../iattr.rs`). `os::iattr` is used only by kernel-only
modules today (`fs/posix/acl.rs`, `xattr.rs` behind `cfg(kernel)`), so windows_user does not add it yet; the commit
says the inode "is about to be userspace's too", so the next update will likely need `#[path = "../iattr.rs"] pub
mod iattr;` in `windows_user/mod.rs`. Not added now: no caller, minimal diff.
