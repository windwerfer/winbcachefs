# Open Backlog & Follow-Ups

Operational work queue that bridges [ROADMAP.md](../../ROADMAP.md), [docs/gaps.md](../gaps.md), and [docs/scorecard.md](../scorecard.md). Keep items short, link the owning plan or gap id, and drop entries once merged.

## Active Sequence: Shared Test Corpus (`bcachefs-test-images`)

Plan: [plan-shared-corpus.md](plan-shared-corpus.md).

- **S1–S4 (merged locally):** `bcachefs-test-images` `main` is at `aa73c5c` (generator, manifests, `bc-fixture`, Android rows + `abfs` format, `bti diff`, `bti matrix`); `winbcachefs` S3 consumer switch is at `3d89994` (`CORPUS` pins `0a67790`).
- **S5 (next):** add `symlinks`, `damaged-dirent`, `partition-gpt`, and `partition-mbr` kinds plus the `android-next` profile in `bcachefs-test-images`.
- **Android switch (after S5):** `androidbcachefs` switches `scripts/make-test-image.sh` to a thin wrapper over `bti` in its own session.
- **Push order:** push `bcachefs-test-images` `main` **before or with** `winbcachefs` `main`, because `winbcachefs/CORPUS` pins `0a67790` and CI fetches it from GitHub.

## Remaining Alpha Items (Real Windows Required)

Alpha is defined as tested on a real Windows PC, not Wine or a VM.

- **W1:** older on-disk format versions compatibility.
- **W5:** `lz4` and `gzip` compression verification.
- **W7 / G7:** hostile corpus and fuzzing verification on real Windows.

## Queued Follow-Ups

- **D1:** Linux kernel cross-check of `snapshots.img`.
- **W12 / W13:** multi-device NVMe `replicas=2` test on raw test partitions (see [nvme-testdrive.md](nvme-testdrive.md)).
- **Docs cleanup:** update the stale Tests section in [docs/contracts/windows-semantics.md](../contracts/windows-semantics.md).
- **Upstream rebase trial:** periodic rebase check against newer upstream `bcachefs-tools` (currently pinned at `66f0d4964a367d006e91e6a592eef4785eec3de5`, v1.40.2; see [upstream-trial.md](upstream-trial.md)).
