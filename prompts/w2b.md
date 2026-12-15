# Session W2b: finish W2, then the heap corruption on `unclean` under Windows

Read AGENTS.md, the top of HANDOFF.md (session W2 stopped by the watchdog) and docs/agents/winvm.md first. All standing rules apply: code-quality contract, path-limited commits, author and committer "Thomas Barth <windwerfer@gmail.com>", both Assisted-by trailers, never push, never edit scripts/run-gated.sh, never sudo, SD card untouched, nothing from /vm in git. Restore `clean` before VM work; leave the VM stopped at the end.

## Manager's decision on W2's NEED_MANAGER
Option (a): a minimal patch in patches/ so JournalReplay::alloc() (fs/journal/read.rs) allocates with the same layout ThinBox/RcuFreeing frees with (or frees with the layout it allocated with; pick whichever is the smaller, clearly correct upstream diff). This is a real Rust UB bug upstream (dealloc with a layout different from alloc), not a Windows hack: write the patch message so it can go to Kent unchanged later, and add a gap entry "report upstream in phase 4". No Windows-own allocator, no ignoring layout.

## Items (commit after each)
1. Finish W2 item 2: the uncommitted scripts/winvm/console.py and scripts/corpus/test_corpus.py. Add the control (cmd's echoing `set /p` shows what is typed, so the test can see echo), wire console.py into corpus.sh after check-bundle, run it from `clean`, commit with exact results. Close or update G11.
2. The heap corruption: reproduce first (a regression test that fails before the patch: native with a checking allocator or Miri if practical, else in the VM), then the patch from the decision above. `scripts/winvm/corpus.sh` must reach 452 of 452 in the VM, and `scripts/verify.sh 1` must pass to the end natively (log under /var/tmp, run in the background).
3. If time permits: pin the OpenSSH package on the answer-file stick (Microsoft's GitHub release, verified sha256) so a rebuild does not wait about 80 min.
4. HANDOFF top (current state only), devlog, ROADMAP sessions row, gaps/works with only proved facts.

## Gates
- `cargo xtask ci` and `cargo xtask verify` exit 0 before each commit.
- corpus.sh 452/452 in the VM; verify.sh 1 exit 0.
- `git status` clean at the end.
