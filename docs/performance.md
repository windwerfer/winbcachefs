# Performance

> **Last reviewed:** 2026-12-05 · **Last updated:** 2026-12-05 · **Change:** major (first version: the measurement rules, no measurements) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04)

**No performance number exists for this project yet, and none may be written down until it is
measured under the rules below.** PhotoCraft's performance documents are the model: one document
per change that moves a number, with output equivalence and a timing method precise enough for
someone else to repeat. Its scorecard also shows `not run` and `not measurable yet` instead of an
invented figure; so does ours.

## What we will measure

| Id | Scenario | Phase | Budget |
|---|---|---|---|
| PERF-1 | Open an image and print the superblock | 1 | none yet: set after the first measurement |
| PERF-2 | List a 100,000-entry directory | 1 | none yet |
| PERF-3 | Read a 1 GiB file, uncompressed, from an image on local SSD | 1 | none yet |
| PERF-4 | Same, zstd- and lz4-compressed | 1 | none yet |
| PERF-5 | Mount to first listing in Explorer | 2 | none yet |
| PERF-6 | Sequential read through the mount versus the same image on Linux | 2 | none yet |

A budget is set only after a baseline exists, and a scenario the code cannot run is marked
`not measurable yet` with the reason.

## Method (required for every number)

1. **Record the machine:** CPU, core count, RAM, storage type, OS and version, Windows build or Wine
   version, `rustc -Vv`, upstream SHA, our SHA, release profile.
2. **Release builds only.** Debug timings are not reported.
3. **Warm and cold are different rows.** State which; drop caches (or use a fresh VM boot) for cold.
4. **Alternate before and after:** at least five runs per side, interleaved (before, after, after,
   before, …), on an otherwise idle machine. Report each run, the median, and the load average at
   the start. A run on a busy machine is labelled *contended* and is not a baseline.
5. **Output equivalence first.** A performance change must produce byte-identical output on the
   corpus (compare listing and file hashes against the oracle); say so, with the hashes.
6. **Cloud box numbers are not Windows numbers.** Wine timings describe Wine. A WinFsp or device
   claim needs a real Windows machine.
7. **Regression rule (once a baseline exists):** a scenario regresses when its median grows by more
   than 15% and by more than 1 ms against the baseline from the same machine class; machine classes
   are never compared.

## Writing a performance document

One file per change, `docs/perf/<topic>.md`, with: what changed and why it was slow (with the
evidence: profile, assembly, or counters); a note on public API and contracts untouched; the output
equivalence table (fixtures, hashes, maximum difference); the timing table (machine, method, every
run, median, speedup). Link it from the gap it affects.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: scenarios with no numbers, and the measurement method adapted from PhotoCraft |
