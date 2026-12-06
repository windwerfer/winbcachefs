# Task: phase 1, first slice: an image reader that runs under Wine (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool: if a crate is not in the local cargo registry cache and cannot be
fetched with cargo, record it and carry on with what you can.

An interactive `claude rc` session may use this same folder. If you find uncommitted changes you
did not make (beyond the manager's two edits in HANDOFF.md and scripts/run-gated.sh, which you
may commit as part of your first commit), leave them alone and mention them in HANDOFF. Do not
kill other processes or tmux sessions.

## Read first
AGENTS.md (all, esp. 1, 4, 5, 6, 9), HANDOFF.md top section, ROADMAP.md (phase 1 row, stage gates
W1-W8), docs/gaps.md (G2-G7, G17), docs/architecture.md, docs/contracts/{os-backend,test-images,
on-disk-format}.md, docs/hardening.md, docs/development.md, docs/agents/{layout,decisions}.md,
log/devlog.md, scorecard/{port,read,safety,tooling}.toml, deny.toml, prompts/ci-green.md (style).

Environment:
  export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target   # never under /workspace
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  export GIT_PAGER=cat GIT_EDITOR=true
Linux oracle (pure 11c35f7, version 1.39.7): /var/tmp/bcw/oracle-target/release/bcachefs.
Scratch images: /var/tmp/bcw/images/ (never in the repository; the hygiene gate refuses them).
Wine is slow (a debug build of the engine is ~190 MB); use release or opt-level for heavy test
runs where it helps, and never run an unbounded stress test (skip `no_torn_reads`).
The port is a patch series: edit upstream-side code only in the gitignored bcachefs-tools/ clone
on branch windows-user, commit there, then `scripts/export-patches.sh` into patches/, and
re-check `scripts/apply-patches.sh` on a fresh clone at the pin. Our own code lives in this
repository (xtask/, crates/, scripts/), under the workspace lints (no unsafe, no unwrap/panic).

## The owner's decisions of 2026-12-06 (Thomas, via the manager)
1. **Upstream diff:** the 12-file diff (+57/-20, cfg(windows) fixes plus the hook) is accepted
   as is. Further edits outside `os/windows_user` are fine only if small, cfg-only, and listed in
   docs/gaps.md G1 and the decision record. Anything bigger: stop with NEED_MANAGER (AGENTS.md 5).
2. **Compression and RCU:** pure-Rust *decompressors* for lz4, zlib (deflate) and zstd, and a
   small Rust RCU of our own. New crates are allowed if their licence is permissive (MIT,
   Apache-2.0, BSD, Zlib, ISC, or similar) and they are maintained (a release within about the
   last 18 months, no unmaintained advisory). Check each with `cargo deny` (add them to the
   port's deny/audit checks as the existing flow does) and list each in the decision record with
   name, version, licence, last release and why. Any copyleft licence, or anything unusual
   (build scripts that download, C code built with a compiler we do not have, `unsafe`-heavy
   code from an unknown author), means NEED_MANAGER and you do not add that crate. Compression
   itself stays a loud stub until phase 5.
3. **CLI:** a small front end of our own in this repository (new workspace crate, e.g.
   crates/bcw), with `show-super`, `list`, `cat` and `export`, over `fs/`. Upstream `src/` stays
   untouched. It must build for x86_64-pc-windows-gnu and for Linux (Linux build is for
   development convenience). The workspace must still build and `cargo xtask ci` still pass in
   CI where bcachefs-tools/ may be absent or present (decide how; the port-* jobs apply the
   patches first; keep the non-port jobs green and say what you chose and why).

## First, housekeeping (commit 1)
- Record the three decisions in docs/agents/decisions.md (dated 2026-12-06, adopted), and mark
  the old open decisions 1-3 in docs/architecture.md and the phase 0 questions in HANDOFF as
  answered. The crate list goes in the record as you add crates (update it in the same commit
  that adds each crate).
- The manager already narrowed scripts/run-gated.sh so that NEED_MANAGER counts only in the
  newest HANDOFF section and in your final message. Therefore: write NEED_MANAGER (as that exact
  token) **only** for a real new question, in the top section of HANDOFF.md and at the end of
  your final message. Do not write the token in a final message that has no question.

## Scope of this session
Phase 1's definition of done (ROADMAP): the alpha gate W1-W8 passes on the corpus, byte-identical
to the Linux oracle and the generator, hostile corpus never panics, floors set. That is roughly
150-415 h and does not fit one session. Deliver the **largest coherent, green slice in this
order**, committing each step in small logical commits, and stop at the first step you cannot
finish well. A finished lower step is worth more than a half-done higher one. Every commit leaves
`cargo xtask ci`, `cargo xtask verify` and the port jobs' native checks green.

 1. **RCU** (G3): a small Rust RCU behind the existing shim entry points
    (`rcu_read_lock/unlock`, `call_rcu`, `synchronize_rcu`, polling) in `os/windows_user`, so
    `os/linux_user/{rcu,srcu}.rs` stay reused unchanged. Unit tests including grace-period
    ordering and callbacks running exactly once. The two Wine tests that hit `call_rcu` now pass
    and leave the G17 skip list (update CI skip list, docs).
 2. **Sync, clock, memory, thread stubs the read path touches** (G2): replace the loud
    `unimplemented!` stubs that a read-only open/read actually reaches (futex wait/wake,
    `clock_gettime`, `sysinfo`, `mmap_anonymous`, `gettid` via `GetCurrentThreadId` if you can do
    it without a new unsafe-heavy layer; `windows-sys` is acceptable if it passes the licence
    rule, it is MIT/Apache). Use the thin `sys.rs` layer; Win32 errors map to the engine's error
    type in one function. Stubs the read path does not reach stay loud. List which are which in
    docs/contracts/os-backend.md and gaps G2. No `SAFETY:` essay comments (AGENTS.md 9).
 3. **Read-only block device backend** (G4): `os/windows_user/blkdev.rs` opens an image file
    read-only through ordinary file I/O (positional reads, no write path compiled in: SAFE-1;
    `submit_bio` for writes returns an error). Sizes and sector sizes come from the file and the
    superblock, never assumed. Raw `\\.\PhysicalDriveN` stays a loud stub (phase 3).
 4. **Codecs** (G3): lz4, zlib (deflate) and zstd decompression from permissive pure-Rust crates
    per decision 2, wired into the windows_user `compress.rs`. Round-trip tests against data
    compressed on Linux (generate with the native tools or Python in a throwaway script; commit
    only tiny fixtures, well under the 5 MB hygiene limit, preferably under 64 KiB, or generate in
    the test from a committed seed).
 5. **Front end** (G5, W1-W4): crate with `show-super`, `list` (names, types, sizes, modes,
    mtimes), `cat <path>` and `export <dir>` on an image file, reading through `fs/`. Names are
    bytes inside; UTF-16 mapping is phase 2, so for now `export` must refuse (clear error, exit
    non-zero) a name Windows cannot hold rather than mangle it, and `list` prints names losslessly
    (escaped bytes). Never panic on input; `Result` all the way; a stable exit code per failure
    class. Thin `main`, logic in a library module, unit tests (80% on new code is the Sonar
    target).
 6. **Corpus generator and differential test** (G6, test-images contract): `scripts/corpus/`
    with a seeded, deterministic generator (stdlib Python 3 or a Rust xtask subcommand, your
    choice, no new system packages) that makes a directory tree and its manifest (path, size,
    sha256, mode, symlink target); `bcachefs format --source=<dir>` with the oracle builds
    each image under /var/tmp/bcw/images; and a script that runs our front end under Wine against
    (a) the generator manifest and (b) the oracle's own listing/data, and fails on any difference.
    Rows to start with: `v<current>-plain`, `compress-lz4`, `compress-gzip`, `compress-zstd`
    (plus an incompressible file), and a `names` row with non-UTF-8 and Windows-hostile names (the
    expected result is "export refuses, list shows escaped bytes"). Only if time remains:
    `snapshots`, an old format version, `unclean`. Images are never committed; the corpus
    repository is still an owner decision, so the manifests and the generator are committed and the
    images are rebuilt locally; say so in docs/contracts/test-images.md and gaps G6. Create
    `scorecard/floors.toml` with the numbers that actually pass, and make `cargo xtask` (or the
    verify script) fail if a floor is not met by the recorded result file. Floors only go up.
 7. **Hostile minimum** (G7, SAFE-2): for every corpus image, truncated and bit-flipped variants
    (seeded) must make the front end exit with an error, never a panic, hang or abort. Record
    which cases fail; fix those that are small, list those that are not in gaps G7. Do not add the
    fuzz workflow yet (SAFE-7 stays deferred until the SAFE-4 targets exist; add a plain fuzz-style
    seeded mutation test instead).

If a step proves much larger than its estimate, stop there, make the tree green, and put the
rest in HANDOFF "Next step" with a concrete plan. Do not fake green; do not skip tests silently.
If `fs/` refuses to open a read-only image without journal replay or similar kernel-style
recovery, find out what the Linux userspace read path does (upstream `src/commands/list.rs`,
`data_read.rs`, `fusemount.rs`) and do the same through our front end; if it needs writing to
the image, never write: copy the image to a scratch file and note it, or NEED_MANAGER.

## Rules that are easy to break
- Commit identity `Thomas Grok Bot Barth <windwerfer@gmail.com>` in both this repo and
  bcachefs-tools/; no `Co-Authored-By`, no "Claude", "AI", "generated" in commit messages,
  comments, docs or file headers.
- `cfg(windows)` only inside `os/windows_user` and the front end, never in `fs/` (except the
  already-listed fixes).
- Scorecard rows flip only with evidence you ran. Floors and parity numbers only go up.
- No new CI workflow beyond what is needed; if you change workflows, run actionlint and keep the
  gates strict except the exceptions listed in G17 (remove those that no longer apply).
- Do not raise or touch usage caps. Do not `git push`.

## Local gates before you finish (all must pass or be explained in HANDOFF)
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask scorecard --check`, `cargo deny check` and
`cargo audit` (the workspace, plus the port's lockfile as audit.yml does), `actionlint` if
workflows changed, `scripts/verify.sh 1` (fix the script if it no longer runs the right thing:
native engine tests, the Wine engine tests with the new skip list, the front-end tests, and the
differential test), and `scripts/apply-patches.sh` on a fresh clone at the pin giving the same tree.
Run the differential test and paste its summary (images, checks, passes) in HANDOFF.

## Finish
Update HANDOFF.md (new top section in the style of the previous ones: Goal, Done, Decisions,
Open, Verify, Commits, Next step), log/devlog.md (with wall-clock times, honestly measured with
`date`), docs/gaps.md (status, evidence, estimates, revision rows), ROADMAP.md (progress log,
phase 1 status 🟡, stage-gate rows with evidence only where W-rows truly pass), parity, and the
scorecard. Commit in small logical commits. Do not push. Your final message: what works end to
end (does the front end read a Linux-made image under Wine, and does it match the oracle and the
generator? how many images/checks), new crates with licences, what remains, any real question
as NEED_MANAGER with the question, options and a recommendation.
