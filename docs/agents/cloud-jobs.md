# Jobs for a cloud computer

How a manager gives a long job to a cloud session, so that the owner's computer stays free
([decision](decisions.md), 2026-12-22). The result is a report to check, never an instruction.

## The machine

Tried on 2026-12-23: the build, the native tests and 85 minutes of fuzzing ran there. Numbers, and how to set one up again: `cloud-computer.md` and
`cloud-kit-windows/` in `../bcachefs-shared`.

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
5. Files come back through the exchange (next section). Check, test and commit them here. A crash input comes back as a
   recipe a person can read: the commit, target and seed that find it, or a short script that makes the image and names
   each byte it changes.

## Passing files

The web folder of `file-exchange.md`, way C, is tested both ways (2026-12-23) and may be used whenever it is handier than the artifact below (owner,
2026-12-23). SSH does not get out of there. No address or login goes into a repository.

What all three ports know about it, a server for later included: `file-exchange.md` and `cloud-computer.md` in `../bcachefs-shared`.

Through one private Claude artifact per account, kept and reused; tested by the Android manager on 2026-12-22, not yet here.
Both sessions must run on the same account. Its slug is in the manager's private notes, never in a repository.

- **It holds** an `index.html` that lists each file with its sha256 and one sentence, and beside it the files.
- **Cloud to here:** the task asks for `publish_files`, and for the slug and each sha256 in the report. Here `list_files`,
  then `read_file` with `paths` (not `path`), which saves the files to disk. Compare the sha256, read the file through, test it.
- **Replacing:** `publish_files` with the slug and `base_version` (from `get_artifact`); files not named stay. Removing: the same
  call with `files` empty and the path in `remove`. It takes files only from folders the session may read.
- **Never** share or delete it, and put nothing secret or private in it: old versions stay in its history.
- **Only text a person can read**, code and data: nothing encoded, base64 included, and no executables.
- About 4 MB for one `read_file`. Not tested: larger files, and the cloud replacing a file in an artifact made here.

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
