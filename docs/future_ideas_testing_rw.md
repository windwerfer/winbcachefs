# Future ideas: write and repair testing

> **Not planned (SAFE-1 / [G14](gaps.md#g14-write-support)).** winbcachefs is read-only (decision
> 2026-12-13). This file keeps the 2026-12-21 discussion of how write or repair support *would* be
> tested, if that is ever decided. It sets no phase, gate or date. Coding sessions do not need it. The
> read-only baseline is [future_ideas_testing_ro.md](future_ideas_testing_ro.md).

Premise of the discussion: the core is untouched. Writes would go through a thin translation layer
(WinFsp callbacks → bcachefs `fs/` APIs) and the Windows OS backend (BIOs, barriers, flushes). The tests
would prove that this glue gives the same semantic results as Linux, and that crash consistency holds.

## Sequencing that was discussed

1. **Offline repair / fsck first** (lowest risk).
   - A corpus of small damaged images, some constructed, some made by killing the Linux process
     mid-write (`unclean` is the read-only precedent).
   - Dry run (`-n` / `nochanges`): fix the btree in memory, let the user browse it read-only, then
     optionally apply.
   - The four-way comparison: Linux old, Linux new (after a rebase), Windows old, Windows new. Any
     semantic divergence is flagged.
2. **Simple live writes** after repair is solid: create, write, truncate, unlink, rename. The emphasis
   would be on locking, transaction boundaries, journal flush timing, and RMW for unaligned writes and
   tail zeroing.
3. **Full semantics** later: delete-on-close, share modes, Cache Manager interactions.

## How it would be tested

- **Post-write semantic oracle:** after a mutation on Windows, list and export, and compare with the
  same operations done by Linux userspace or a clean Linux kernel mount, on the small-image corpus.
  The shared corpus's four-way table ([plan](agents/plan-shared-corpus.md#7-the-four-way-differential-hook))
  would carry over.
- **Crash consistency:** kill the Windows process at random points during writes, then open read-only
  or repair, and compare the result with what Linux recovers. Small images keep this fast.
- **Semantic, not byte-identical:** allocation, journal sequence numbers, `fs.current_time()` and node
  packing differ between runs. Two identical writes on Linux already give different images. Compare
  contents, structure and normalized metadata only.
- **OS backend contract tests:** barriers and flushes issued exactly when the core asks; completions
  fire, in order; no write amplification from the glue (counters).
- **Repair verification:** browse the fixed tree read-only before applying; repair to a second image or
  folder; expect the same semantic result as Linux repair.
- **Scale:** about 100 small special-case images per commit; one or two larger (about 2 GB) complex
  images before a release. The Linux ktest suite is a source of ideas, but it does not exercise the
  Windows backend or WinFsp glue.

## What it could and could not catch

- **Catchable:** wrong semantic results, most durability bugs (through crash tests), rebase
  regressions, many translation-layer mismatches.
- **Hard to catch:** rare races under high concurrency, subtle Cache Manager interactions, long-term
  fragmentation, bugs that only show at multi-TB scale.
- **Not ours:** sector-level correctness of written blocks is the core's, if the BIO, barrier and flush
  contract is honoured.

## User reporting and recovery (idea)

- A metadata dump (relevant btree and journal parts) is enough for most debugging; shipping a 2 TB drive
  is not.
- UI idea: "This looks wrong, we may have damaged data. Upload a metadata dump? Try repair (read-only
  preview first, then apply to a second drive or folder if you confirm)."

## Pitfalls

- **False positives from non-determinism:** always compare semantics, never raw images.
- **Windows semantics in the glue:** AllocationSize vs EndOfFile, delete-on-close, oplocks, Cache
  Manager writeback timing: each needs an explicit test.
- **Durability contract:** a backend that does not honour barriers and flushes loses data even if the
  core is perfect.
- **Locking and timing:** live writes are far more concurrent than reads. Small-image crash tests help
  but do not cover everything.
- **Rebase cost:** every carried patch is re-validated; the four-way check is the main defence.
- **Over-testing sectors:** unnecessary if the BIO contract holds; spend the effort on semantic, crash
  and barrier tests.
- **Trust:** user data is at stake, so the suite would have to be extensive and run on every commit
  before write support could be called usable.

## Repository notes

- Platform repositories stay separate (build systems, CI and risk differ). The shared corpus
  repository is the one shared piece ([plan](agents/plan-shared-corpus.md)).
- The core stays untouched: only the OS layer and a thin translation layer.
