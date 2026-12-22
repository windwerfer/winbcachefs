# Backlog

The work queue, in order. Keep items short, link the plan or gap, delete an item once it is merged. Every known
shortfall, queued or not, is in [gaps](../gaps.md).

## 0. Two managers take turns

Decided on 2026-12-22 ([decisions](decisions.md)); build this first, in a worktree. One result: `scripts/manager-turn.sh`,
with tests, and the rule in [manager](manager.md) (start-up, usage, ending). The design:

- **State** in `$(git rev-parse --git-common-dir)/manager/`, so every worktree sees the same: the turn (holder, since,
  last sign of life, a one-line note) and an append-only log of handovers. Taking it is atomic (`flock`).
- **The holder's name** is the base name of `CLAUDE_CONFIG_DIR` (default `.claude`); it is written only to that
  folder. The limit comes from the manager's private notes as an argument; the script has no default and stores none.
- **Commands:** `status`; `take` (refused while the other holds it and is alive); `release NOTE` (refused with uncommitted
  changes or a worktree left over, unless the note names them); `hold LIMIT` (background: sign of life and a
  usage reading every 5 minutes, ends at the limit, or after three failed readings); `wait LIMIT` (background: reads usage
  only when the turn is free or stale, ends when this account may take it).
- **Stale** is 20 minutes without a sign of life: `take` then works only with `--after-crash`, once leftovers were looked at.
- **After `take`** a manager reads HANDOFF, the backlog and `git log` again: what it remembers is out of date.
- **Tests** use a fake `claude` and a fake clock: two takes at once, a stale turn, the limit, no reading, a refused release.

## 1. Adopt the new test images

S5 is merged in `../bcachefs-test-images` (85b09c3): `symlinks`, `damaged-dirent`, `partition-gpt`, `partition-mbr`,
profile `android-next`. Once the owner has pushed that repository, move the `CORPUS` pin and adopt the rows we want;
each raises a floor. That repository's HANDOFF, section S5, describes the rows. To know here:

- name the rows with `--row`; `corpus.py` assumes that a damaged row has the base `snapshots`, `damaged-dirent` has
  `smoke-mixed`, and `bcw` refuses its directory with exit 6 (`ENOENT_inode`);
- `bcw` refuses a whole partitioned disk (exit 4), so cut partition 2 out as `partitions.json` says;
- `bcw export` skips symlinks; only `list -R` shows their targets.

androidbcachefs switches its image script to `bti` itself. That is that project's work, not ours.

## 2. Alpha: one kit for one run on the real Windows PC

Closes W1, W5 and W7 ([stage gates](../../ROADMAP.md#stage-gates)). Planned: [plan](plan-alpha-kit.md), briefs B1 to B5.
Next is B1, once the owner has answered the plan's open question.

## 3. Small and independent

- **Mounted-disk check:** `scripts/corpus/prepare_nvme.py` does not see a mounted btrfs partition
  ([pitfalls](pitfalls.md#this-machine)); it should also compare the mount's source device. With a test.
- **Windows CI gates:** the two "tests on Windows" jobs passed on `main` at 3d89994. Once the bundle job has passed
  too, drop `continue-on-error` as [G17](../gaps.md#g17-known-ci-exceptions) says.
- **Canary:** it runs on GitHub now; record a result in row CANARY-1 (`cargo xtask canary-record`).
- **Contracts:** the *Tests* section of [windows-semantics](../contracts/windows-semantics.md) says images are missing
  that exist; [test-images](../contracts/test-images.md) names the retired SD card as the correctness drive. Both
  need a dated decision, the second also the owner's word on what replaces the card.

## 4. Later

- **D1:** cross-check `snapshots.img` against the kernel's bcachefs, on a Linux host that has it.
- **W12, W13:** `replicas=2` with all members and 4096-byte sectors on a real PC
  ([how](../real-windows-test.md#the-nvme-4k-test)). The drive now also holds `/var/tmp`: needs the owner.
- **Fuzzing:** checksum-aware btree and journal targets ([G7](../gaps.md#g7-hostile-images)).
- **Upstream rebase trial:** a newer upstream than the pin ([how](upstream-update.md)).
- **Phase 2, the read-only mount** ([G9](../gaps.md#g9-read-only-winfsp-mount-and-its-licence)): after alpha.
