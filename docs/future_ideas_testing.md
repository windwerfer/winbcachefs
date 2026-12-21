# Future Ideas: Testing Strategy for winbcachefs

**Date:** 2026-12-21
**Context:** Ideas gathered from discussion about adding write support (currently RO only), without touching the bcachefs core. Thin translation layer + OS backend only.

## 1. Testing for Read-Only Access (Current / Sensible Baseline)

### Why
- RO is low risk: no mutations, so data corruption is impossible if the reader refuses writes.
- Differential testing against the Linux userspace tools (or kernel mount) is the strongest oracle because the core is shared.
- Existing scorecard and corpus approach already works well (Wine + real Windows, manifests, semantic comparisons).

### How
- **Shared semantic corpus** (recommended separate repo, e.g. `bcachefs-test-images` or `bcachefs-corpus`):
  - Small images covering format versions, compression (lz4/gzip/zstd), encryption, multi-device, erasure coding, unclean shutdowns, large directories, casefolding, snapshots/subvolumes, etc.
  - Manifests with expected listings, sizes, content hashes, normalized metadata.
  - Generator script that rebuilds images with a pinned Linux oracle.
- **Differential check**: Windows build (Wine or real) vs Linux oracle on every image. Compare semantic content (tree structure, file contents, normalized times/attributes), not raw bytes.
- **Hostile / edge corpus**: Future-version, unknown-feature, corrupted-but-readable images that must be refused or handled gracefully without panics.
- **Platform-specific checks**: Windows path handling (`\\.\` refusals), share modes (if mount is added), encryption passphrase prompting.
- **Fuzzing**: Continue existing fuzz targets on the reader.
- **Real-device smoke**: SD card / partitions with write counters verified unchanged.

### Pitfalls to watch
- Non-determinism is less of an issue for pure reads, but still normalize timestamps if comparing listings.
- Keep the "no core changes" rule: any divergence that requires a core patch should be upstreamed or carefully documented as a small OS-layer workaround.

## 2. Testing for Write Access (If / When Added)

### Why
- Write support raises the stakes dramatically (user data loss risk).
- The core already implements COW, journal, btree transactions, extent allocation, etc. We only add a thin glue layer (WinFsp callbacks -> bcachefs `fs/` APIs) + Windows OS backend (BIOs, barriers, flushes).
- Goal: prove that the translation layer + OS backend produce the same semantic results as Linux, and that crash consistency holds, without modifying core logic.

### Recommended sequencing
1. **Offline repair / fsck path first** (lowest risk).
   - Corpus of small damaged images (some constructed, some produced by killing the Linux process mid-write).
   - Dry-run (`-n` / `nochanges`) mode: fix btree in memory, let user browse RO to verify, then optionally apply.
   - Four-way comparison: Linux current, Linux new (after rebase), Windows current, Windows new. Flag any semantic divergence.
2. **Simple live writes** after repair is solid.
   - Basic create / write / truncate / unlink / rename.
   - Heavy emphasis on locking, transaction boundaries, journal flush timing, and RMW for unaligned writes / tail zeroing.
3. **Full semantics** later (delete-on-close, share modes, Cache Manager interactions, etc.).

### How (detailed testing approach)
- **Post-write semantic oracle**:
  - After any mutation on Windows, export/list the filesystem and compare hashes + structure to the same operations performed by Linux userspace tools or a clean Linux kernel mount.
  - Run on the small-image corpus.
  - Four-way check on every rebase: Linux current / Linux new / Windows current / Windows new. Divergence is a flag (may require glue adjustment).
- **Crash consistency**:
  - Kill the Windows process at random points during writes.
  - Remount RO or run repair and verify recovery matches Linux expectations.
  - Use small images so this is fast and repeatable.
- **Semantic vs byte-identical**:
  - Do **not** expect byte-identical btree/journal/image. Allocation, journal sequence numbers, timestamps (`fs.current_time()`), and node packing are non-deterministic.
  - Compare semantic content only: file contents, directory structure, normalized metadata (ignore or normalize timestamps, generation numbers where appropriate).
  - On Linux, two identical complex writes from the same starting image will generally **not** produce byte-identical results (timestamps alone differ).
- **OS backend contract tests** (thin, focused):
  - Barriers and flushes are issued exactly when the core requests them.
  - Write completions fire correctly and in expected order.
  - No pathological write amplification introduced by the glue (optional counters/tracing).
- **Repair verification**:
  - RO-mode inspection: user can browse the in-memory fixed tree before applying.
  - Repair-to-elsewhere (second image/folder) for safe verification.
  - Expect identical semantic result to Linux repair if the glue is correct.
- **Scale**:
  - ~100 small special-case images for every commit (fast).
  - 1-2 larger (~2 GB) complex images before releases.
  - Existing Linux ktest suite is useful inspiration and covers core behavior, but is **not sufficient** by itself (it does not exercise the Windows OS backend or WinFsp glue).

### What we can / cannot catch
- **Catchable**: Wrong semantic results, most durability bugs (via crash tests), rebase regressions, many translation-layer mismatches.
- **Harder to catch**: Rare races under high concurrency, subtle Cache Manager interactions, long-term fragmentation patterns, bugs that only appear at multi-TB scale.
- **Lower layers**: Sector-level correctness of the actual blocks written is the core's responsibility (assumed correct if the BIO/barrier/flush contract is honored). We do not need to audit every sector for correctness.

### User reporting / recovery path
- Metadata dump (btree / journal relevant parts) is sufficient for most debugging; shipping a 2 TB drive is not feasible.
- UI idea: "This looks awkward / we may have damaged data. Upload metadata dump? Try repair (RO preview first, then apply to second drive/folder if you confirm)."
- Repair should produce the same result as Linux repair when the glue is correct.

## 3. Possible Angles and Pitfalls for Write Support

### Angles worth exploring
- Start with offline repair tools + damaged-image corpus. This validates the write backend (journal, btree commits) with minimal live locking complexity.
- Shared test corpus repo so Android and future macOS ports can reuse the same semantic baselines and each select applicable tests.
- Instrumentation / counters for write amplification and barrier frequency early, so performance surprises are visible.
- Four-way differential as the main rebase-safety net.

### Pitfalls
- **Non-determinism false positives**: Always normalize or compare semantic content. Raw image diffs will fail.
- **Windows semantics mismatches**: AllocationSize vs EndOfFile, delete-on-close, opportunistic locks, Cache Manager writeback timing. These live in the glue and need explicit tests.
- **Durability contract**: If the OS backend does not honor barriers/flushes correctly, data can be lost even if the core logic is perfect. Test this explicitly.
- **Locking and timing**: Live writes involve more concurrency than the RO path. Small-image crash tests help, but real multi-threaded workloads may still surface issues.
- **Upstream rebase cost**: Any small patches we carry must be re-validated. The four-way semantic check is the main defense.
- **Over-testing sectors**: Unnecessary if the BIO contract is correct; focus energy on semantic + crash + barrier tests.
- **Trust**: Because the risk is user data, the test suite must be extensive and run on every commit before write support is considered usable. The user's caution about "messing up someone's filesystem" is the right mindset.

## 4. Repository Structure Notes (Related)
- Keep platform repos separate for now (different build systems, CI, risk profiles).
- A shared corpus / test-images repo is sensible and already anticipated in the winbcachefs contracts.
- Core remains untouched; only OS layer + thin translation.

---

*This document captures the testing discussion so far. It is not a commitment to implement write support; it is a set of ideas for if/when that path is taken.*
