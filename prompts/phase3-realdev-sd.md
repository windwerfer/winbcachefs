# Task: phase 3, first real-device evidence on the SD-card test partitions (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the
owner pushes). Do not touch /vm. Never sudo, never install system packages. No web tool beyond what
scripts/apply-patches.sh and cargo need (https fetch works).

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short
wrap-up resume). So: commit after every finished step, in small logical commits; keep the top
HANDOFF.md section current as you go (Done, State, exact next step); leave half-done work uncommitted
and listed in HANDOFF; never `git stash`. Do not manage usage yourself and do not touch
scripts/run-gated.sh. Doc bookkeeping is capped: add one new top HANDOFF.md section for this task (do
not add more) and one devlog entry; no revision tables beyond what the contracts' own rules require. The
weekly usage cap is now 0.40, so be economical: no long exploratory reading, no re-running a slow step
you already have a result from.

## Rules (they decide every judgment call)
Read docs/contracts/code-quality.md first and follow it: good code, no shortcuts; the upstream diff stays
minimal and easy to carry as a fork; a slightly larger upstream change that gives a clearly better
design that is easy to watch is taken and recorded in docs/agents/decisions.md; comments only where
truly necessary (a non-obvious invariant, a safety argument for `unsafe`, a link to the upstream
behaviour mirrored); rationale and notes go to docs/agents. Identity "Thomas Grok Bot Barth
<windwerfer@gmail.com>", no AI attribution in commit messages. NEED_MANAGER only for a real new
question (write question, options, recommendation in HANDOFF and end your final message with it).
Do not invent results: whatever our reader cannot do yet is recorded as a gap, not faked or skipped
silently.

## Owner approval and the device boundary (read AGENTS.md section 1.1 and decisions.md 2026-12-13)
Thomas approved on 2026-12-13: real-device tests on the dedicated, whitelisted test partitions only,
destructive on those partitions allowed (format, fill, wipe); nothing else. Concretely:
- The devices are /dev/bcachefs-test2 (50G), -test3 (50G), -test4 (30G): partitions of a 256 GB SD card
  in a USB reader, passed into this container. Sector size 512. The reader does **not** pass discard:
  never run blkdiscard/TRIM and do not pass discard options. Throughput is only about 53 MB/s, so a
  full read of a 50G partition takes about 16 minutes: plan for it.
- Get device paths **only** from `.devcontainer/testdrive.sh path [N]` (all, or one). Never type a
  /dev/sdX, never touch /vm, never touch any other device, never `dd`/`wipefs`/`mkfs` a device yourself. The
  only writer on a test partition is the Linux oracle's `bcachefs format` (it erases what was there).
  Our own reader never writes (SAFE-1); the Windows backend stays read-only.
- Add `scripts/realdev.sh` (set -euo pipefail, non-interactive) as the single entry point for everything
  that touches a device: it takes its device paths from testdrive.sh and **refuses** any path that did
  not come from there (a path argument, a symlink target that is not one of the whitelisted
  /dev/bcachefs-testN, something that is not a block device, fewer partitions than the case needs), and
  refuses to run outside the container (no testdrive.sh). Document how to run it in docs/development.md
  (and the safety rule in docs/contracts/test-images.md if the corpus rules live there).
- AGENTS.md section 1.1 and the decision entry already record this approval (committed before this
  session). Do not edit that entry; if you make a design decision of your own, add a separate entry.

## Goal
First real-device evidence for phase 3: the Linux oracle (userspace bcachefs-tools) formats test
partitions and fills them with known content, then bcw.exe under Wine reads the partition directly and
must produce results **byte-identical** to the oracle and the generator manifest, with the device not
written by our reader. Real `\\.\PhysicalDrive` support stays out of scope (it stays refused; phase 3 on
real Windows). This session opens a Linux block device through its Wine path (Z:\dev\bcachefs-testN,
resolved from testdrive.sh) as an ordinary file path. Wine results never count toward the real-Windows
gate W13 (keep W13 "no", with the evidence column updated).

## Environment in this container (differs from the cloud box)
- The repository is /workspaces/winbcachefs. bcachefs-tools/ is a gitignored clone currently at upstream
  master, not at the pin: run `scripts/apply-patches.sh` to get the pin plus the series (it refuses a dirty
  clone; the clone is scratch, the repository's patches/ are the source of truth; if it is off the pin,
  make it right with plain git inside that clone, never touching the repository's history). Edit
  upstream-side code only in that clone on branch windows-user, commit there, `scripts/export-patches.sh`,
  commit patches/ here, and re-check a fresh apply at the pin (clone to a temp dir under /var/tmp).
- Variables: CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target (never under /workspaces),
  WINEPREFIX=/var/tmp/bcw/wineprefix (create with `wine wineboot --init`), WINEDEBUG=-all,
  CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine; the repo pins the toolchain (1.100.0 is installed).
  Everything rebuildable goes under /var/tmp.
- The Linux oracle is built as docs/development.md says: a pinned worktree at /var/tmp/bcw/upstream-pin and
  `CARGO_TARGET_DIR=/var/tmp/bcw/oracle-target cargo build --release` (about 1.5 min; RUSTUP_TOOLCHAIN=1.100.0
  since the worktree has no rust-toolchain.toml); the lz4/gzip writer with scripts/corpus/build-writer.sh.
  Oracle binary: /var/tmp/bcw/oracle-target/release/bcachefs.
- Nothing from the cloud box's /var/tmp/bcw exists here: build what you need, once.

## Read first (briefly)
The top HANDOFF.md section, AGENTS.md, docs/contracts/{code-quality,os-backend,test-images}.md,
docs/gaps.md G4 and G5/G6, scripts/corpus/corpus.py (rows, build, check, the manifest approach), the
series' os/windows_user/blkdev.rs, crates/bcw (how it opens one or several devices),
prompts/phase1-slice3b.md and phase1-polish.md for the local gates.

## Scope, in this order, one commit per finished step
1. **Set up**: apply the series at the pin; build the oracle, the writer, bcw.exe and the Linux bcw as the
   corpus check needs them; confirm the existing differential passes on one or two image rows (not the
   whole corpus now).
2. **scripts/realdev.sh and the device backend.** Make bcw.exe under Wine open Z:\dev\bcachefs-testN
   read-only. A block device is not a regular file: Wine may report size 0 or another sector size than an
   image file; reads at the end, unaligned reads, or the device's own sector size (512 here) may need
   different handling than for image files. Find what really happens (a small test through bcw or a Rust
   test) and fix it **properly** in os/windows_user/blkdev.rs (capacity from the device, logical block
   size, reads), with a test that runs where it can (a test that needs a device lives behind realdev.sh,
   not in the default test run), minimal upstream diff, and a note in docs/agents. No write access anywhere.
3. **Cases**, each: the Linux oracle `bcachefs format`s the partition(s) with a corpus row's content (reuse
   corpus.py's generator and manifest approach: seeded tree plus manifest, `format --source` or whatever
   the corpus writer uses; extend corpus.py minimally to take a device target instead of an image file, or
   add a thin script next to it), then bcw.exe under Wine reads the **device**, and its show-super,
   list -R, cat and export results are compared against (a) the manifest and (b) the oracle / bcw on
   Linux reading the same device, exactly as corpus.py check does for images. Cases, in this order, as far
   as they work:
   a. single device, plain (test4, the 30G one, for the first full run);
   b. compression zstd; c. compression lz4 (needs the writer, as for the image rows);
   d. checksums: at least crc32c, crc64 and xxhash for data and metadata;
   e. multi-device with replicas=2 over two partitions (test2 + test3);
   f. erasure coding over three partitions (test2, test3, test4) if the pinned oracle can format it (it may
      be experimental or need a feature flag: check and try); if not, record exactly why (command, message)
      as unsupported;
   g. encryption: if bcw has no unlock path (phase plan: W11, G11) do **not** build one now: format an
      encrypted partition with the oracle, confirm what bcw.exe does (it must refuse cleanly, an exit code
      in bcw's clean set, no panic), and record encryption as a phase 3 follow-up with that evidence.
   Keep each case small (a seeded tree of tens of MB is enough; formatting and reading are slow on this
   card). Record format and compare times.
4. **The device must not change under our reader.** A full read costs minutes, so two layers: (i) for
   **every** case, record the write counter of each member device before and after our reader runs
   (`/sys/dev/block/MAJ:MIN/stat`, the "write sectors" field, MAJ:MIN from `stat -c '%t:%T'` of the resolved
   node, if readable in the container; otherwise find an honest equivalent and say what it proves) and a
   sha256 of the first 1 GiB and the last 1 GiB (backup superblock region); (ii) for case a, the
   full-device sha256 of the 30G partition before and after (about 10 minutes each). Any change is a
   failure to investigate, not to hide. Put the hashes and counters in the results.
5. **Honest records**: write the results as TOML like corpus-results.toml (a realdev results file under
   scorecard/, following the xtask scorecard rules; run `cargo xtask scorecard`); flip only the scorecard rows
   the evidence proves (devices, multi-device, replicas, compression, checksums; on the card, under
   Wine), add rows for what failed or is unsupported with its reason; update docs/gaps.md (G4, G5, G11 and any
   new gap), docs/parity.md if it states those capabilities, ROADMAP.md (phase 3 becomes in progress; a
   progress-log entry for 2026-12-13; W12 and W13 evidence text; `cargo xtask roadmap`), and the top
   HANDOFF.md section with the exact command to rerun everything (`scripts/realdev.sh ...`).

## Local gates before each commit that touches code, and before you finish
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`, native
and Wine engine tests (same skips as scripts/verify.sh), bcw clippy and tests (native and Wine), the corpus
differential on the image rows (>= 15 images and 10469 checks as before: the device work must not change
image behaviour; the whole differential once at the end), and, if patches/ changed, a fresh apply of the
series at the pin that builds for Linux and x86_64-pc-windows-gnu. The hostile run is not needed; say in
HANDOFF if the engine-side series changed meaningfully so the manager can decide to rerun it.

## Finish
Top HANDOFF.md section: Done (per case: passed / failed / unsupported, with numbers: checks, times,
hashes), Open, Verify, Commits, Next step; one devlog entry. Leave the tree committed. Do not push.
Final message: cases passed, failed, unsupported; the device-unchanged evidence; commits; any real
question as NEED_MANAGER.
