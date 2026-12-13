# Task: phase 1, second slice: the missing corpus rows, safety items and floors (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool: if a crate is not in the local cargo registry cache and cannot be
fetched with cargo, record it and carry on with what you can.

An interactive `claude rc` session may use this same folder. If you find uncommitted changes you
did not make, leave them alone and mention them in HANDOFF. Do not kill other processes or tmux
sessions.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a
short wrap-up resume). So: commit after every finished step, in small logical commits; keep the
newest HANDOFF.md section current as you go (done, state, exact next step), not only at the end;
leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not try to detect or
manage usage yourself and do not touch scripts/run-gated.sh.

## Read first
AGENTS.md (all, esp. 1, 4, 5, 6, 8, 9), HANDOFF.md top section (the slice 1 handoff, its Open and
Next step), ROADMAP.md (phase 1 row, stage gates W1-W8), docs/gaps.md (G2-G7, G17),
docs/contracts/{test-images,on-disk-format}.md, docs/hardening.md, docs/agents/{layout,decisions}.md,
log/devlog.md, scorecard/{read,safety,tooling}.toml and scorecard/floors.toml, scripts/corpus/corpus.py,
prompts/phase1.md (style and rules; they all still apply: identity, no AI attribution, cfg(windows)
only in os/windows_user and the front end, workspace lints, no unwrap/panic/unsafe in our code).

Environment (same as slice 1):
  export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target   # never under /workspace
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  export GIT_PAGER=cat GIT_EDITOR=true
Linux oracle (pure 11c35f7, version 1.39.7): /var/tmp/bcw/oracle-target/release/bcachefs.
Scratch images: /var/tmp/bcw/images/ (never in the repository). Wine is slow: use release or
opt-level builds for heavy runs, never run an unbounded stress test (skip `no_torn_reads`).
The port is a patch series: edit upstream-side code only in the gitignored bcachefs-tools/ clone on
branch windows-user, commit there, run `scripts/export-patches.sh` into patches/, and re-check
`scripts/apply-patches.sh` on a fresh clone at the pin. Our own code lives in this repository.

The owner's decisions of 2026-12-06 (docs/agents/decisions.md) stand: the upstream diff stays small
and cfg-only; pure-Rust decompressors with permissive licences; our own CLI front end; upstream
`src/` untouched. A real new question is `NEED_MANAGER` (AGENTS.md 5). Write that exact token only
for a real new question, in the top section of HANDOFF.md and at the end of your final message;
never in a message without one.

## Scope: deliver in this order, one commit per finished step, stop at the first step you cannot finish well
1. **lz4 and gzip images** (W5, G6). The oracle panics at `fs/data/compress.rs:506` when you format
   with `--compression=lz4` or `gzip`. Find a way around it without changing the oracle's behaviour
   for the rest: for example format plain and then set the per-file or per-inode compression option
   (`bcachefs set-file-option`, or the `--source` path with a compression option) and let the data be
   rewritten, or `image create`, or hand-written extents via a small test harness. Whatever you pick,
   the image must really contain lz4 and gzip compressed extents (prove it: the oracle's `list`/
   debug output, or counting extents with compression type) and our front end must read it
   byte-identical to the oracle and the generator. If it truly cannot be done, record exactly why in
   G6 and the hostile/corpus doc, leave W5 partial and go on. Add corpus rows `compress-lz4`,
   `compress-gzip` to `scripts/corpus/corpus.py`.
2. **Missing corpus rows:** `snapshots` (subvolumes and snapshots, W6: list and read a file in a
   snapshot and in a subvolume), an old format version row (`--version` of an older supported
   milestone), `unclean` (an image copied while dirty, or one whose clean flag is cleared, W8: our
   front end opens it read-only without writing the image; check the image hash is unchanged after
   the run), `multi-device` (two image files, W12 is beta: only record what works), `casefold`, and
   `big-dir` (a directory with a few thousand entries, large enough to span several btree nodes).
   Each row: generator seed and manifest committed, image rebuilt locally, differential check run
   under Wine against the oracle. A row that cannot be built or read is a finding: record it in G6
   with the exact oracle or bcw error, do not fake it.
3. **Safety items** (scorecard/safety.toml, docs/hardening.md):
   - SAFE-5: a future-version row and an unknown-incompat-feature row (patch the superblock bytes
     of a copy, fix the checksum if needed); bcw must refuse with a clear message and a stable
     exit code, never panic. Evidence = a corpus check.
   - SAFE-3: review the allocation sizes and the decompression ratio bound in our own code and in
     the windows_user decoders (lz4, zlib, zstd) against the hardening checklist; add caps and
     tests for the ones missing. Record what you reviewed.
   - SAFE-4: fuzz targets (cargo-fuzz style, in a crate or directory of ours) for superblock,
     btree node, journal entry, extent and dirent parsing as far as they can be reached through our
     front end or library without changing upstream; at least a short time-limited run per target
     is evidence of that run only (say how long). If cargo-fuzz or nightly is not installed, write
     the targets, make them build as plain seeded-mutation tests, and say so.
   - SAFE-7: a fuzz CI workflow modelled on another project's if one is readable under /workspace
     (read only), time-limited, findings as artifacts; run actionlint. Only after SAFE-4 targets
     exist.
4. **Hostile run again** over every image of the corpus including the new rows (truncated and
   bit-flipped variants, seeded): 0 crash, 0 hang. Fix small findings, list large ones in G7.
5. **Floors and rows:** raise `scorecard/floors.toml` to the numbers that actually pass now (floors
   only go up), flip scorecard rows and the ROADMAP W1-W8 stage-gate rows only where you ran the
   evidence, and say in the row note what each covers. Out of scope: percpu memory measurement
   (phase 2) and the corpus repository decision (Thomas decides; the manifests and generator stay
   committed, images stay local).

## Local gates before each commit that touches code, and before you finish
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo deny check` and
`cargo audit` as in slice 1 when dependencies changed, `actionlint` if workflows changed,
`scripts/verify.sh 1` (native engine tests, Wine engine tests, front-end tests, differential test),
`scripts/apply-patches.sh` on a fresh clone at the pin giving the same tree if patches changed.

## Finish
HANDOFF.md new top section (Goal, Done, Decisions, Open, Verify, Commits, Next step), log/devlog.md
(wall-clock times measured with `date`), docs/gaps.md, ROADMAP.md progress log, scorecard. Do not
push. Final message: what works end to end (rows, images, checks, passes, hostile counts), which
steps are done and which are left, any real question as NEED_MANAGER.
