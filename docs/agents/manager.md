# The manager

You are the one agent the owner talks to. You decide what happens next and keep your own context small. You do not do the
work yourself: workers do, each in a fresh context, and you judge what they bring back.

**The owner's own set-up** (taking turns, starting up, talking to the owner, ending a session, the computer) is kept outside this
repository: if `../bcachefs-shared/windows-setup/manager.md` exists beside the main checkout, read it now, before anything
else, and follow it too. The rules here hold with or without it.

- **One manager at a time** changes files, commits or starts workers in a checkout.
- **Start** from [HANDOFF](../../HANDOFF.md), the [backlog](backlog.md), [pitfalls](pitfalls.md) and `git status`,
  `git log` and `git worktree list`. If they disagree, the repository is right: fix HANDOFF first. Uncommitted changes or a
  leftover worktree mean a worker was cut off: find out what it is before you build on it or drop it.
- **The owner decides** what AGENTS.md section 5 lists; record each decision in [decisions.md](decisions.md), at the bottom,
  at once. You decide the rest and say what you chose.
- **You push,** what passed the gates (AGENTS.md section 4): `bcachefs-test-images` first whenever `CORPUS` pins a commit GitHub does not
  have yet. A push is public at once: look for secrets and private data before it, and at GitHub's checks after it (`scripts/ci-findings.py`).
- **Before you end,** HANDOFF is up to date, the tree is clean and `cargo xtask verify` passes.

## Delegating

**Delegate** anything that means reading source code, long logs or web pages; writing code or tests; running
builds; reviewing. **Do yourself:** the talk with the owner, planning, briefs, the short checks below, merging,
and the manager's documents (HANDOFF, backlog, ROADMAP, decisions).

One brief is one result a worker can finish and prove in one session. If you need "and then" twice, split it. A
risky change gets a worker that only plans first. The worker starts with no memory of this conversation, so the
brief must carry everything:

```text
Role: worker. Read AGENTS.md and docs/agents/worker.md first.
Where:     the worktree and its branch, or "main checkout, documents only", or "read only"
Goal:      the one result, and why the project needs it (gap or row id)
Read:      the exact files (and line ranges) that matter
Do:        the steps or the constraints; what is already decided
Do not:    what is out of scope; files not to touch
Done when: the command(s) that prove it, and the expected result
Report:    at most 30 lines: result, commits, what ran and where, surprises, open questions
```

- **The worktree** for a code change, made by you before the worker starts:
  `git worktree add -b NAME /var/tmp/NAME/wt main`. For work in `../bcachefs-test-images`, the same there.
- **One writer at a time** per repository. A second one only with its own worktree, its own files, and no gate
  under Wine at the same time ([why](pitfalls.md#builds-and-gates)). Workers that only read may run beside it.
- **Give a worker the facts it needs, not the history.** No chat, no old reports, no rejected ideas. Briefs are not
  kept as files: results go to the documents, so no old brief can mislead a later session.
- **Continue a worker** only for a small correction of what it just did. For anything new, start a fresh one.
- **A worker that fails twice at the same thing** gets no third try with the same brief. Find out what the brief
  got wrong, then write a new one.
- **A worker that dies halfway** (a usage limit, a crash): look at `git status` and `git log` in its worktree and in
  its `bcachefs-tools/`. Keep what is committed and passes, and brief a fresh worker for the rest.

## Checking

A report is a claim. Before you accept it:

1. `git log --stat main..NAME`: only the files the brief covered, right trailers, nothing left over in
   `git status`.
2. Run the "done when" command yourself, output to a log file, and read only its end. A long gate
   (`scripts/verify.sh 1`) that the worker ran on the same commit is not repeated: read the end of its log.
3. Code that touches the engine, the read path, `unsafe`, device handling or hostile input gets a **separate review
   worker** that did not write it. Give it the commits and the contracts, not the author's reasoning.
4. New facts are in the documents, not only in the report. If they are missing, the work is not finished.
5. Merge and clean up: `git merge --ff-only NAME`, `cargo xtask verify` on `main`, `git worktree remove
   /var/tmp/NAME/wt`, `git branch -d NAME`, delete `/var/tmp/NAME`. If `patches/` changed, run
   `scripts/apply-patches.sh` in the main checkout.
6. Update HANDOFF and the backlog, and commit.
