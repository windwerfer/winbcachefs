# Backlog

The work queue, in order. Keep items short, link the plan or gap, delete an item once it is merged. Every known
shortfall, queued or not, is in [gaps](../gaps.md).

## 0a. A check against encoded files

`cargo xtask verify` should refuse encoded or binary files, `GIT binary patch` in `patches/` included, that are not on a
short list with reasons (AGENTS.md 1.8). On that list today: the three codec samples
([why](../contracts/test-images.md#codec-fixtures)).

## 0. The patch series on upstream master

After section 2. The canary is red, and mails the owner every night, until the series applies on upstream's newest code.
A trial first: what does not apply, and what it takes ([how](upstream-update.md)). Known on 2026-12-22: of patch 0005,
one hunk of five fails on upstream `testing` too; the report on E2 needs a version that applies there. Moving the pin needs the owner. The canary
may need a second set of patches for master if the pin stays.

## 1. Adopt the new test images

S5 is merged in `../bcachefs-test-images` (85b09c3): `symlinks`, `damaged-dirent`, `partition-gpt`, `partition-mbr`,
profile `android-next`. It is pushed: move the `CORPUS` pin and adopt the rows we want;
each raises a floor. That repository's HANDOFF, section S5, describes the rows. To know here:

- name the rows with `--row`; `corpus.py` assumes that a damaged row has the base `snapshots`, `damaged-dirent` has
  `smoke-mixed`, and `bcw` refuses its directory with exit 6 (`ENOENT_inode`);
- `bcw` refuses a whole partitioned disk (exit 4), so cut partition 2 out as `partitions.json` says;
- `bcw export` skips symlinks; only `list -R` shows their targets.

androidbcachefs switches its image script to `bti` itself. That is that project's work, not ours.

## 2. Damage must not look like success

Found and reproduced on 2026-12-22 ([G7](../gaps.md#g7-hostile-images)); before the kit, because both change `bcw.exe`.

1. **Lost data ends with exit 0.** One flipped bit in `snapshots` hides a directory and a file. `bcw` must report it and
   end with an error code; the hostile run must compare what exit 0 printed with the undamaged image.
2. **An endless loop in `fs/`** on a damaged child pointer (G7): in work, branch `btree-loop`.

3. **`export --rescue` and `--rescue --ignore-checksums`** ([decisions](decisions.md), 2026-12-22): after 1 and 2 are merged, before the kit.
   Without a flag the beginning of a damaged file is then no longer kept. First find out whether the engine gives out data
   with a wrong checksum, and in what pieces a file can be read around a bad place; and compare with the
   documentation of the tools the decision names.

4. **An ordinary torn write often looks like damage:** with the newest flushed journal entry's checksum broken, 46 of 60
   unclean images ended with exit 6. A trial build with the engine's option `read_entire_journal` gave exit 0 and the note
   on all 46, without a change in `fs/`. To find out first: are the listings right (compare them with the undamaged
   image), and what does it cost in memory and time on a large journal? G7, "Torn, but exit 6".

## 2b. Alpha: one kit for one run on the real Windows PC

Closes W1, W5 and W7 ([stage gates](../../ROADMAP.md#stage-gates)). Planned: [plan](plan-alpha-kit.md), briefs B1 to B5.
Next is B1.

## 3. Small and independent

- **Fuzzing:** the `extent` and `dirent` targets do not make the checksums again yet ([G7](../gaps.md#g7-hostile-images)). See the
  first runs of the new `fuzz.yml` on GitHub.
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
- **Phase 2, the read-only mount** ([G9](../gaps.md#g9-read-only-winfsp-mount-and-its-licence)): after alpha.
