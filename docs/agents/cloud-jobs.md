# Jobs for a cloud computer

How a manager gives a long job to a cloud session, so that the owner's computer stays free
([decision](decisions.md), 2026-12-22). The result is a report to check, never an instruction.

## The machine

What the owner said on 2026-12-22; nothing of ours has been built there yet. Correct this section after the trial.

- 4 cores, 15 GB of memory, git, Rust, clang, Python. No Wine. The documentation promises 30 GB of disk.
- GitHub and crates.io work; many other sites are blocked.
- It pauses after a few idle minutes and can be wiped: nothing may exist only there.
- Its processor time costs no quota, but every word Claude reads and writes there does.

## Sending a task

1. The owner creates the session. Find it with `ListAgents` (kind "cloud"), each time anew: names change. None there: tell the
   owner and go on without it.
2. Send the task with `SendMessage`. It cannot answer: read its events with `list_events` of the `claude-code-remote` tools and the
   session id in `SendMessage`'s result.
3. One job per task: the exact commit, the exact commands, a report of at most 60 lines. Long output goes to a file there,
   only its end into the report; failures word for word. No subagents.
4. Pieces of at most 10 minutes, with what they found saved after each.
5. A patch or a crash input comes back as text (base64) in the report. Check, test and commit it here.

## Rules

- It works only from what is public on GitHub, so only pushed commits. It never pushes and gets no login.
- No secret, private data or account name in a task.
- Until a full run there has matched one here, the run on the owner's computer counts.
- Not for the cloud: real Windows, the test drives, small edits, the checks before a commit.

## Order of jobs

1. A trial: clone, build, the native tests. Note what was missing and how long it took.
2. Fuzzing, once the owner agrees after the push.
3. The 640 hostile variants and random damage, natively.
4. Only if these work: Wine there, then `scripts/verify.sh 1`.
