# winbcachefs roadmap

**Stage: pre-alpha** · phase 0 (the cross-compile spike) is done: `bcachefs-kernel` checks for windows-gnu with stubs, the CLI does not build · alpha is ~150–415 agent-hours away, a read-only beta ~320–855 h (estimated, uncalibrated)

> **Last reviewed:** 2026-12-06 · **Last updated:** 2026-12-06 · **Change:** minor (phase 1 slice 2: corpus rows, safety items, stage gates W1-W5, W8 under Wine) · **Target:** bcachefs-tools at 11c35f7 (2026-12-04), readable on Windows

One-page summary of how close winbcachefs is to "a Windows user can read a bcachefs filesystem". It
is a summary: the ranked work list is [gaps](docs/gaps.md), the measured checklists are the
generated [scorecard](docs/scorecard.md), the capability map is [parity](docs/parity.md), the
promises are [contracts](docs/contracts/README.md), and the shape is [architecture](docs/architecture.md).
Numbers that change every session (rows done, rows missing) are **not copied here**; read them in the
scorecard so they cannot drift.

Hours are agent wall-clock hours for one agent working sequentially, including tests, summed from the
estimates in [gaps](docs/gaps.md). They are **uncalibrated guesses**, wide on purpose; PhotoCraft
calibrated against 1,004 merged PRs and we have none. Recalibrate after phase 0.

## Phases

Each phase has a definition of done (DoD) and must leave `main` green. Phase status is the one
hand-maintained status in this repository; everything finer is in the scorecard.

| Phase | Name | Status | Where it runs | DoD |
|---|---|---|---|---|
| 0 | Spike | ✅ done (2026-12-06) | cloud box | `UPSTREAM` pins a SHA and `patches/` applies cleanly on it; the spike report lists every `x86_64-pc-windows-gnu` build error by module; the hook is a few lines; `fs/` compiles with every stub listed; the open decisions in [architecture](docs/architecture.md#open-decisions) for compression and RCU are recorded |
| 1 | Image reader | 🟡 slice 2 done (2026-12-06): W1–W5, W7, W8 under Wine; W6 blocked | cloud box, Wine | alpha gate below passes on the corpus, byte-identical to the Linux oracle and the generator; hostile corpus never panics; floors set |
| 2 | Read-only mount | ⬜ not started | Windows VM (needs hardware) | WinFsp licence decision recorded; names contract frozen; Explorer lists a volume and copies a file out hash-equal; no write to the image after a killed process |
| 3 | Real devices and hard features | ⬜ not started | Windows machine | encrypted, multi-device and erasure-coded images read; a real USB device read read-only after the owner's explicit approval |
| 4 | Upstream | ⬜ not started | owner-led | small diff offered on [#983](https://github.com/koverstreet/bcachefs-tools/issues/983) with results; feedback incorporated |
| 5 | Write support | ⬜ not started | Windows machine | behind a cargo feature, experimental; an image written by Windows passes Linux fsck; never to a real device without approval |

Legend: ✅ done · 🟡 in progress · ⬜ not started.

## Stage gates

Adapted from PhotoCraft's "alpha gate": the workflows a user would run, checked end to end, so the
stage cannot be claimed on breadth alone. Any **no** keeps the project at the lower stage.

| Workflow | Needed for | Works end to end? | Evidence |
|---|---|---|---|
| W1 Show the superblock of an image of any milestone version | alpha | yes (Wine) | bcw.exe show-super equals the oracle's on images of 1.0, 1.1, 1.9, 1.24, 1.33, 1.37 (empty) and 1.40 (corpus check, 2026-12-06) |
| W2 List a directory and stat its entries | alpha | yes (Wine) | `list -R` equals bcw on Linux and the generator on 15 images, incl. a 5000-entry directory and casefolded lookups (2026-12-06) |
| W3 Read one file; hash equals the oracle | alpha | yes (Wine) | `cat` hashes equal bcw on Linux and the generator on every row with files (2026-12-06) |
| W4 Export a whole tree; every file equals the oracle | alpha | yes (Wine) | `export` of every exportable row equals the generator (and bcw on Linux for the unclean row); the names row refused as designed (2026-12-06) |
| W5 Read compressed files (lz4, gzip, zstd) | alpha | yes (Wine) | compress-lz4/gzip/zstd rows: extents of each codec present, every file equal; lz4 and gzip written by the corpus writer, as upstream's format panics on them (G6) |
| W6 Read subvolumes and snapshots | alpha | no | blocked: no way to make subvolumes without a mounted bcachefs on the box, and bcw follows subvolume 1 only ([G6](docs/gaps.md#g6-image-corpus-and-the-linux-oracle)) |
| W7 Refuse a future-version or hostile image cleanly | alpha | yes (Wine) | refusal rows (future versions, unknown features) refused with exit 4; hostile run of 480 variants over 15 rows: 480 clean, one first-pass hang under load unreproduced and its row rerun clean (SAFE-2, G7) (2026-12-06) |
| W8 Open an unclean image read-only | alpha | yes (Wine) | unclean row (oracle killed mid-format): opened with its journal keys overlaid in memory, equal to bcw on Linux, image bytes unchanged (2026-12-06) |
| W9 Mount in a real Windows VM; Explorer lists it; copy a file out | beta | no | none yet |
| W10 Names that collide or are reserved on Windows come out right | beta | no | none yet |
| W11 Read an encrypted filesystem | beta | no | none yet |
| W12 Read a multi-device filesystem | beta | no | under Wine only: the multi-2dev row (two member files) reads equal; not on real Windows |
| W13 Read a real USB device, read-only | beta | no | none yet |

**Alpha** = W1–W8 under Wine against the corpus. **Beta** = alpha plus W9–W13 on real Windows. Wine
results never count toward W9, W13 or any WinFsp or device claim.

## Current focus

Ranked; each item links to its gap. Pick from the top unless the brief says otherwise.

1. **Snapshots and subvolumes (W6)** ([G6](docs/gaps.md#g6-image-corpus-and-the-linux-oracle)): a
   small writer over fs/'s create path to make the image, then `DT_SUBVOL` traversal in bcw; the last
   alpha gate row. The reader shape, codecs and RCU were decided on 2026-12-06 and are done.
2. **Image corpus and oracle** ([G6](docs/gaps.md#g6-image-corpus-and-the-linux-oracle)): generator,
   manifests, Linux oracle, so every later claim is measurable. 20–50 h.
3. **OS port core** ([G2](docs/gaps.md#g2-os-port-threads-time-memory-stubs),
   [G3](docs/gaps.md#g3-sync-primitives-and-c-libraries),
   [G4](docs/gaps.md#g4-read-only-block-device-backend)): 75–210 h.
4. **Image reader** ([G5](docs/gaps.md#g5-image-reader)) and **hostile-image limits**
   ([G7](docs/gaps.md#g7-hostile-images)): 50–130 h.
5. **Hostile-image follow-ups** ([G7](docs/gaps.md#g7-hostile-images)): the sparse-file bomb in
   `cat`/`export`, checksum-aware btree and journal fuzz targets, a first run of the fuzz workflow on a
   GitHub runner (SAFE-7).

## What's next, with estimates

| Milestone | Scope | Estimate |
|---|---|---:|
| Phase 0 done | G1 | ≈1 h actual (was 8–25 h estimated) |
| Alpha | phase 0 plus G2–G7 | 150–415 h |
| Read-only beta | alpha plus G8–G12, G15, G16 | 320–855 h total |
| Upstream-ready | beta plus G13 | +30–80 h and the owner |
| Write support | G14 | +300–800 h, experimental |

Human decisions the plan waits on: the WinFsp licence call, the Windows machine, the corpus
repository, any real-device test, and contact with upstream.

## Progress log

| Date | Entry |
|---|---|
| 2026-12-06 | Phase 1 slice 2: lz4/gzip rows (upstream's format panic traced; a patched writer writes them, the pure oracle reads them), old milestones, unclean, casefold, big-dir, two-member rows: bcw.exe under Wine equals bcw on Linux, the oracle and the generator on 15 images (10466 checks); future-version and unknown-feature images refused; an unclean-open hang fixed (norecovery); five fuzz targets and a fuzz workflow; W1–W5, W8 pass under Wine, W6 (snapshots) blocked, W7 waits for the full hostile run |
| 2026-12-06 | Phase 1 first slice: Rust RCU, Win32 layer, read-only backend, Rust decompressors, `bcw` front end; bcw.exe under Wine equals the Linux oracle 1.39.7 and the generator on 3 images (195/195 checks), 96 hostile variants clean; lz4/gzip rows blocked by an oracle panic, snapshots, old versions, unclean still to do |
| 2026-12-06 | Phase 0 spike: patch series on 11c35f7; `bcachefs-kernel` passes `cargo check` for windows-gnu; 131 of 134 engine tests run under Wine (2 fail on the RCU stub, 1 skipped); Linux oracle 1.39.7 built |
| 2026-12-05 | Progress documents adopted from PhotoCraft: ROADMAP, gaps, parity, contracts, performance method, hardening, generated scorecard checked in CI |
| 2026-12-05 | CI on `main`: tooling gate, hygiene verify, unsafe report, audit and deny, CodeQL, dependency review, SonarCloud wiring, Dependabot |
| 2026-12-05 | Repository created with agent rules, decisions, glossary and run scripts; upstream bcachefs-tools cloned at 11c35f7 |

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First version: phases 0–5, stage gates W1–W13, current focus, estimates summed from gaps.md |
| 2026-12-05 | minor | Current focus: fuzz CI workflow item, deferred until parsing code exists |
| 2026-12-06 | minor | Port is a patch series, not a submodule (decision 2026-12-05) |
| 2026-12-06 | major | Phase 0 done: status, current focus, progress log, phase 0 estimate replaced by the measured hours |
| 2026-12-06 | minor | Phase 1 first slice: status, progress log |
| 2026-12-06 | minor | Phase 1 slice 2: stage gates W1–W5, W8 (Wine), W6 blocked, W12 Wine note; current focus; progress log |
