# Task: cleanup session C, resume (C1 rest, then C2)

This continues prompts/cleanup-c.md. Read that brief first: its rules, gates and scope apply unchanged. Work in
/workspaces/winbcachefs on branch main. Do not push. Do not edit scripts/run-gated.sh. No real-device writes. Leave
untracked files that are not yours alone. Never rewrite history, never `git stash`.

Identity for every commit: author and committer "Thomas Barth <windwerfer@gmail.com>". Every commit message ends with a
blank line and exactly these two trailers:
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
Commit path-limited (git commit -- <paths>). The watchdog may stop you at any moment: commit after every finished item
and keep the top HANDOFF.md section current.

## Where the last session stopped
The previous session C was stopped by the weekly usage cap after about three minutes, and its wrap-up was killed, so it
left no HANDOFF section.
- Committed: 8223017 "corpus: name bcw's exit codes, run Wine and native in one place" holds D3 (the `corpus.Exit` enum)
  and D9 (`run_both()`).
- Uncommitted in the working tree: finished but unreviewed D5 and D6 work in `fuzz/fuzz_targets/common.rs`,
  `fuzz/seed.py`, `scripts/corpus/corpus.py`, `scripts/corpus/realdev.py` and `scripts/corpus/superblock.py`.
  **Review it, finish it and commit it first**, path-limited, as one or two commits (D5, D6). Check that seed.py still
  prints a failed tool call's stderr, and that the corpus results and counts are unchanged.

## Then, in this order
1. D4, D8, D11, D12, D13 as prompts/cleanup-c.md describes, one commit per item where sensible. Check each first; if an
   item is not worth doing or not as described, leave it and say why.
2. C2: `cargo xtask reused OLD NEW` as prompts/cleanup-c.md describes.

## Observation to record
In the manager's verification run, the full image differential failed once: `encrypted: list, a wrong passphrase: exit -9 (native 4), want 4`
(20657 of 20658). Exit -9 means the Wine process was killed. A rerun passed 20658 of 20658, so it looks like a one-off.
Record it in the session C HANDOFF section as a flaky observation. Investigate it only if that is cheap; do not spend
the session on it.

## Gates
As in prompts/cleanup-c.md, plus `python3 -I fuzz/seed.py` if seed.py changed, and the full image differential if
scripts/corpus changed.

## Finish
New top HANDOFF.md section for session C (one only): Done per item with evidence, the flaky observation, Open, Verify,
Commits, Next step (C3). One devlog entry. Leave the tree committed. Do not push.
