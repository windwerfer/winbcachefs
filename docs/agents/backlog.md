# Backlog

The work queue, in order. Keep items short, link the plan or gap, delete an item once it is merged. Every known
shortfall, queued or not, is in [gaps](../gaps.md).

## 1. The shared test images, S5

Add the kinds `symlinks`, `damaged-dirent`, `partition-gpt`, `partition-mbr` and the profile `android-next` to
`../bcachefs-test-images`: [plan](plan-shared-corpus.md), sections 6 and 9 ("S5"), with its gate. S1 to S4 are done.
`symlinks` should also cover the kind `links` of androidbcachefs's image script (that repository's S4 handoff says
why). Afterwards, each on its own:

- move the `CORPUS` pin to the new commit and adopt the rows we want here; each raises a floor. The owner must push
  `bcachefs-test-images` before this repository's `main`;
- androidbcachefs switches its image script to `bti`. That is that project's work, not ours.

## 2. Alpha: one kit for one run on the real Windows PC

W1, W5 and W7 are `partly` ([stage gates](../../ROADMAP.md#stage-gates)). Missing on a real PC: the versions 1.0 to
1.33 (W1), lz4 and gzip (W5), the hostile corpus (W7, [G7](../gaps.md#g7-hostile-images)). Put all three into one
kit, proved under Wine and in the VM first, so that the owner runs it once. How large the hostile part gets, and how
it runs without Python on that PC, is the first question: start with a worker that only plans.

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
