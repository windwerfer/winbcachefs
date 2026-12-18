# On-disk format contract

> **Last reviewed:** 2026-12-05 · **Last updated:** 2026-12-18 · **Change:** minor (Target: pin 66f0d49) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** draft

Which bcachefs on-disk versions and features winbcachefs reads. We write no format code: the engine
is upstream's `fs/`, so the supported set is **exactly what `fs/` at the pinned SHA accepts**. This
file records that set, the policy around it, and how a pin bump is handled.

## What is supported (verified at 11c35f7 and 66f0d49)

- `MetadataVersion::MIN` = **0.14** `btree_ptr_sectors_written` (`fs/format.rs`, "the oldest version
  this one reads").
- `MetadataVersion::CURRENT` = **1.40** `inline_data_csum` (the last entry of the enum).
- The version encoding is `BCH_VERSION(major, minor) = (major << 10) | minor`. Format 1.0
  (`major_minor`, 2023-07) introduced the major.minor scheme.
- Fields are little-endian on disk (`Le16<…>` and similar wrapper types in `fs/format.rs`). Hosts are
  little-endian x86_64; big-endian hosts are a non-goal.
- Superblock validation already refuses an image whose `version` or `version_min` is outside
  `[MIN, CURRENT]`, or whose `version_min` is greater than `version` (`sb_compatible`,
  `fs/sb/io.rs`), and rejects unknown incompatible feature bits. The refusal text names the min and
  max versions. We rely on that and prove it with corpus images (SAFE-5); we do not reimplement it.

## Milestone versions (the corpus covers these)

The full list is the `MetadataVersion` enum; these are the ones whose features change what a
reader must do, and each gets a corpus image ([test-images](test-images.md)).

| Version | Name | Why it matters to a reader |
|---|---|---|
| 0.14 | `btree_ptr_sectors_written` | the oldest readable version (`MIN`) |
| 0.22 | `backpointers` | backpointers btree |
| 0.24 | `unwritten_extents` | preallocated extents read as zeros |
| 0.29 | `snapshot_trees` | snapshot trees btree (snapshots since 0.12 `snapshot`) |
| 1.0 | `major_minor` | major.minor numbering begins |
| 1.1 | `snapshot_skiplists` | ancestor queries |
| 1.9 | `disk_accounting_v2` | persistent accounting btree |
| 1.24 | `casefolding` | case-insensitive directories (see [windows-semantics](windows-semantics.md)) |
| 1.33 | `reconcile` | background data placement |
| 1.37 | `erasure_coding` | stripes |
| 1.40 | `inline_data_csum` | `CURRENT` at the pin |

## Policy

1. **Support follows the pin.** Moving the upstream pin may raise `CURRENT` or `MIN`. The same commit
   updates this file's two numbers and the milestone table, adds a corpus image for each new
   milestone, and adds a revision-history row.
2. **No reader support for a version `fs/` refuses.** If upstream drops old versions, we drop them.
3. **A refusal is a normal outcome, never a crash.** The front end shows upstream's message plus
   which version of winbcachefs (upstream SHA) it was built from.
4. **Read-only does not mean version-blind.** We never upgrade or downgrade an image, never write the
   superblock (SAFE-1), and never run a recovery pass that writes.
5. **Unknown means refuse.** An image with a feature this build does not know is not opened
   "best effort".

## How to refresh

```sh
sed -n '/pub enum MetadataVersion/,/^}/p' bcachefs-tools/fs/format.rs
grep -n "pub const MIN\|pub const CURRENT" bcachefs-tools/fs/format.rs
git -C bcachefs-tools log -1 --format='%H %cs'
```

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: supported range 0.14–1.40 at upstream 11c35f7, milestone table, pin-bump policy |
| 2026-12-13 | minor | Wording: other projects are no longer named (decision 2026-12-13, the cleanup plan) |
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-18 | minor | Heading: supported set verified at 11c35f7 and 66f0d49 (owner's decision 2026-12-18) |
