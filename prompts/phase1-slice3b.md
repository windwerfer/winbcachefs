# Task: phase 1, slice 3b: the code-quality contract, replacing the copied modules, the audits, and what slice 3 left open (one session)

Work in /workspace/bcachefs-windows on branch main. Do not push. Do not touch any other
repository under /workspace. Image files only, never real devices, never sudo, never install
system packages. No web tool.

An interactive `claude rc` session may use this same folder. If you find uncommitted changes you
did not make, leave them alone and mention them in HANDOFF. Do not kill other processes or tmux
sessions (the hostile run of slice 3 has finished).

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a
short wrap-up resume). So: commit after every finished step, in small logical commits; keep the
newest HANDOFF.md section current as you go; leave half-done work uncommitted and listed in
HANDOFF; never `git stash`. Do not manage usage yourself and do not touch scripts/run-gated.sh.
Doc bookkeeping is capped: one HANDOFF section and one devlog entry, no revision tables.

## Read first
The newest HANDOFF.md section (slice 3, stopped by the watchdog: Done, State, Next step),
prompts/phase1-slice3.md (the full brief of the slice whose open items continue here; its rules,
environment and local gates apply unchanged, including the identity "Thomas Grok Bot Barth
<windwerfer@gmail.com>", no AI attribution, NEED_MANAGER rules, `scripts/verify.sh 1` with the
differential at 15 images and 10466 checks or more), AGENTS.md, docs/agents/{claude-loop,decisions,layout}.md,
log/devlog.md, the design review /var/tmp/bcw/review.json (field "result"), xtask/src/drift.rs,
scripts/canary.sh, patches/.

## Owner's direction of 2026-12-06 (new; it overrides slice 3 where they differ)
"We prefer good code, no shortcuts. Upstream (Kent Overstreet) is an experienced low-level
programmer and will reject sloppy work. Keep the upstream diff minimal and easy to maintain as a
fork. But when a slightly larger upstream change gives a clearly better design that is easy to
watch, take the better design. Rewriting something beats keeping messy code."
This is the bar for every step below, and a bar for judging what you find.

## Scope: in this order, one commit per finished step
0. **The hostile hang of slice 3, first.** The sharded hostile run finished all 15 rows (state file
   /var/tmp/bcw/hostile3/state.jsonl, binary /var/tmp/bcw/hostile3/bcw.exe, wineprefix
   /var/tmp/bcw/hostile3/wineprefix, log /var/tmp/bcw/hostile3.log): 480 variants, 479 clean, 0 crash,
   **1 hang**: `v1.33-empty/flip-18-block257`, `export` (no exit within 120 s, while a verify run
   was loading the box). The manager reran it: the variant is regenerated deterministically with
   `corpus.variants()`/`corpus.mutate()` (seed row `v1.33-empty`, image
   /var/tmp/bcw/images/corpus-verify/v1.33-empty/v1.33-empty.img; a copy of the damaged image is at
   /var/tmp/bcw/repro/v.img), and `wine bcw.exe export v.img out` exited 0 in about 1 s in 60 serial
   runs, 24 parallel runs and 60 `list -R` + `export` pairs under 16 busy loops: 0 hangs of ~144.
   Note the run is not fully deterministic (the log says "journal seq 5 rewind_seq 6" in one run and
   "seq 4 rewind_seq 5" in another), which hints at a race or a timing-dependent path in the
   open/recovery or the allocator of this nochanges open. Your job, bounded (about the effort of
   one small step): (a) decide whether it is a real bug or a load flake: read the code path of
   `export` on this image (what the image looks like: it is an "empty" v1.33 image with one flipped
   bit in an area that makes the filesystem initialize new), run the rerun loop yourself a few
   hundred times in a scripted loop with stress (not at the same time as other heavy steps), and if
   you can see a plausible race (a lock, a waiting thread, a wait for the allocator or journal that
   can miss a wakeup) look at it; (b) if you find a real hang, fix it properly under the quality
   contract with a regression test; (c) if you cannot reproduce it and see no cause, record exactly
   that (counts, conditions) in docs/gaps.md G7 as "one unreproduced hang under load", add a
   timeout-with-stack-dump aid to the hostile run if it is small (so a future hang shows where it
   sits: for instance on timeout run the wineserver debug or write the last log lines), and rerun
   that one shard with the same bcw.exe to complete the scorecard run: append it to the state
   file (the later line for the same key wins), regenerate `scorecard/hostile-results.toml`.
   Flip SAFE-2 and W7 only if the final tally is 480 clean with the hang recorded in G7 and the
   row notes saying how it was settled (do not hide it). Commit.
A. **New contract.** `docs/contracts/code-quality.md` with the paragraph above (verbatim) and the
   concrete rules that follow from it (what "shortcut" means here: copy-paste of upstream files,
   hacks and workarounds without a recorded reason, TODO-papering, overly broad `unsafe`, ignored
   errors; how the minimal-diff rule and the better-design exception are weighed: record each
   exception in decisions.md). Add the comment rule (owner's addition): no comments in code unless
   truly necessary or clearly helpful, for example a non-obvious invariant, a safety argument for
   `unsafe`, or a link to the upstream behaviour being mirrored. Notes, rationale and design
   discussion go into docs/agents (the AI docs), not into the code. The rule applies to our own
   code (crates/, xtask/, fuzz/, scripts/, os/windows_user and the new files of the series), not to
   upstream files. Reference it from AGENTS.md and docs/agents/decisions.md (a dated
   decision entry). Contracts keep their revision table; no other document gets one.
B. **Replace the copied modules instead of drift-checking them (supersedes slice 3 item 2).**
   `os/windows_user/{percpu,sched,workqueue,shrinker,spinlock,kernel}.rs` are copies of the
   upstream `linux_user` modules differing only in a few `rustix::…` imports. Change the `use
   rustix::…` lines in each upstream `linux_user` module to go through a per-OS `sys` shim (the
   shim lives in each OS's module and exposes the same names; keep each upstream edit as small and
   reviewable as possible, and check the better-design exception: if a slightly larger change gives
   a cleaner `sys` boundary that is easy to watch, take it, and say why in decisions.md). Reuse the
   upstream files from `windows_user` via `#[path]` like the other modules and delete the copied
   lines (about 2,050). Update the patch series (the three-kind layout from slice 3 stays: the
   upstream edits go in 0001, new files in 0002, Cargo tables and lockfile last), `scripts/apply-patches.sh`
   on a fresh clone at the pin must apply, Linux and windows-gnu must build, all tests incl. Wine
   engine tests and the 15-image / 10466-check differential must still pass. REMOVE the drift check
   that slice 3 committed (`xtask/src/drift.rs`, its step in `cargo xtask ci`, in build.yml, its
   scorecard/docs rows), since there is nothing left to drift; KEEP the nightly upstream canary
   (`canary.yml`, `scripts/canary.sh`, `cargo xtask canary-record`, CANARY-1) minus its drift step,
   and update the docs and the scorecard rows that mention drift (docs/parity.md,
   docs/development.md, docs/scorecard.md, scorecard/tooling.toml).
C. **Slice 3 items still open, in the order of the slice 3 brief, skipping item 2's drift check:**
   1. the hostile result: done in step 0. At the very end, if budget allows and the code changed,
      rerun the hostile run on the final bcw.exe (the shard key includes the exe hash, so all rows
      run again, about 50 min, in the background to /var/tmp/bcw/hostile4.log with its own state
      file); if the session stops first, leave the exact command in HANDOFF.
   2. slice 3 item 3's remaining docs (layout.md, development.md, the PORT note in scorecard/port.toml);
   3. item 4 percpu commit-on-demand and the commit-charge measurement hook;
   4. item 5 the deterministic corpus differential subset in CI;
   5. item 6 sparse output and the output cap for `cat` and `export`;
   6. item 7 doc bookkeeping cut and `cargo xtask roadmap` deriving the ROADMAP stage-gate table;
   7. item 8 the docs-only notes (WinFsp licence recommendation, bio-queue, write gate,
      FlushProcessWriteBuffers note, upstream style check).
   Apply the quality bar of A to each: no shortcuts inside these items either.
D. **Shortcut audit.** Audit the whole port for shortcuts like the copied modules: our crates
   (crates/, xtask/, fuzz/), `os/windows_user`, the scripts (scripts/, scripts/corpus/), the CI
   workflows, and the patch series. Look for copy-paste, hacks and workarounds without a recorded
   reason, TODO-papering, overly broad `unsafe`, ignored errors, magic numbers, duplicated logic.
   Include a comment cleanup pass over our own code under the comment rule of A: delete comments
   that restate the code, narrate history or hold design discussion; move any rationale worth
   keeping into docs/agents (decisions.md or the topic doc); keep invariants, safety arguments for
   `unsafe` and upstream-behaviour links. Do not touch comments in upstream files. Behaviour must be
   unchanged (gates run). Fix the clear ones (one commit per fix or per small group, gates run). List the rest, with
   file, line, why it is a shortcut, the proposed fix and its size, in `docs/agents/shortcut-audit.md`.
E. **Quality review.** Read-only (no code changes in this step): a code-quality review of coding
   style, maintainability and elegance, judged by the standard of what Kent Overstreet would accept
   upstream (small, readable, idiomatic to the surrounding code, no needless abstraction, clear
   error handling and safety comments). Save it as `docs/agents/quality-review.md`, with concrete
   findings (file:line, what, why, suggested fix) ranked by severity (high, medium, low), and a
   short verdict. Do the review of the upstream-facing patch series (patches/0001 and the
   `windows_user` parts that touch upstream) most carefully.

If the session ends early, a later step is simply open. D and E are only written after A, B and the
code items of C are done or you cannot finish them well; say so in HANDOFF.

## Finish
HANDOFF.md new top section (Goal, Done, Decisions, Open, Verify, Commits, Next step), one
log/devlog.md entry (times measured with `date`), docs/gaps.md, scorecard. Do not push. Final
message: which steps are done, partial or open, any real question as NEED_MANAGER.
