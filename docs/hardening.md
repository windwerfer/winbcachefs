# Hostile images

> **Last reviewed:** 2026-12-05 · **Last updated:** 2026-12-05 · **Change:** major (first version, adapted from PhotoCraft's parser-hardening and fuzzing documents) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04)

An image from the internet, a failing USB stick and a deliberately corrupted file are all
untrusted input to a program that reads them as a filesystem. PhotoCraft's rule applies: parser
safety is broader than "does not crash". A reader must also bound memory, CPU time, recursion,
output expansion and the number of objects it creates.

Upstream's `fs/` is written for a kernel where a damaged filesystem is something fsck repairs, and
the userspace build is built with `panic = "abort"` (`bcachefs-tools/Cargo.toml`), so a panic ends
the process. Both facts make this a safety property to establish with tests, not to assume.

**Status: nothing here is implemented.** Rows SAFE-1…SAFE-6 in [scorecard.md](scorecard.md) track it.

## Review checklist

For every count, offset, size or length read from an image (adapted from PhotoCraft's list):

1. Parse into a type that represents the on-disk field without truncation.
2. Validate semantic limits before allocating.
3. Use `checked_add`, `checked_mul`, or a deliberately safe saturating comparison.
4. Verify a range lies inside the device or buffer before slicing.
5. Charge decoded bytes, objects and recursion depth against a budget.
6. Return a specific error; never panic and never loop forever.
7. Test zero, maximum, maximum plus one, truncation and inconsistent declarations.

Applied to bcachefs these are, at least: superblock field sizes and section counts; bkey size and
format fields; btree node sizes and key counts; journal entry lengths; extent pointer counts;
compressed and uncompressed sizes (a decompression ratio cap, and the output bound known before the
call); directory depth and snapshot ancestor chains (skiplists and parent loops); device counts and
member indexes; xattr and symlink lengths.

## What we do and do not change

`fs/` is upstream's, so **fixes for upstream code go upstream**, as small separate patches with a
regression image, never as drive-by edits in our branch (AGENTS.md §1.2). Our own code (front end,
backend, name mapping) is held to the checklist and to the lint set in the workspace `Cargo.toml`.

## Tests

- **Hostile corpus.** Truncated, bit-flipped, oversized-count and future-version variants of the
  normal corpus images ([test-images](contracts/test-images.md)). Every one must end in a clean
  error, within a time and memory limit, with a non-zero exit code and no panic (SAFE-2).
- **Regression rule.** A crash fix ships with the minimized image that crashed, plus provenance
  (which commit, what mutation, no personal data), added to the hostile corpus.
- **Fuzz targets** (SAFE-4): superblock parse, btree node read, journal entry parse, extent and
  dirent decode, each as its own `cargo-fuzz` crate outside the main workspace (it needs nightly and
  sanitizers). A time-limited run with no findings is evidence of that run only, not proof the
  parser is secure. Fuzzing runs on demand first, scheduled later.
- **Limits.** The front end sets maximum values for open handles, directory entries returned per
  call, path length and read size, and tests the boundaries.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: the review checklist applied to bcachefs, corpus and fuzz plan |
