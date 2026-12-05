# How to run Claude Code on this project

This follows MirrorWire's manager loop and neurofeed-egui's conservative
permissions, adapted for filesystem work.

## Principles

- **One fresh session per task.** Do not `--continue` a previous
  session for a new step. Put the whole brief in `prompts/<task>.md`.
  The brief is small and names a single step (neurofeed practice).
- **The manager writes the prompt, starts the run, verifies, and
  pushes.** Claude does not push.
- **Usage is gated** before start, like
  `/workspace/mw-release-notes/run-gated.sh`: default weekly cap 0.80;
  start a session only if five-hour utilization is below 0.60 (a
  session is assumed to use about 20%). If five-hour utilization is
  already ≥ 0.80, wait for reset; if the weekly cap is hit, stop.
- **`NEED_MANAGER` pauses the loop.** If the JSON result or HANDOFF
  contains `NEED_MANAGER`, do not start the next task.
- **Worktrees** if the main checkout is dirty or two tasks might edit
  the same tree.
- Commit identity and no AI attribution are in AGENTS.md and
  `.claude/settings.json`.

## Recommended invocation (this cloud box, phases 0–1)

neurofeed-egui's permission set is the default here, even though
MirrorWire currently uses `--dangerously-skip-permissions` on this
same box. This is filesystem code; acceptEdits is enough to write the
tree, and it avoids a blanket bypass if a prompt or hook ever goes
wrong. `allowedTools` does not include a web/browser tool unless a
task explicitly needs public docs.

```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=3600000
export GIT_PAGER=cat
export GIT_EDITOR=true

# scripts/run-gated.sh already probes usage, then runs something like:
cd /workspace/bcachefs-windows
claude -p "$(cat prompts/TASK.md)" \
  --permission-mode acceptEdits \
  --allowedTools "Bash Edit Write Read Glob Grep MultiEdit TodoWrite" \
  --output-format json
```

Start long runs with `setsid nohup` (or the gated script under
`setsid nohup`) so a hangup does not kill the session. Watch with a
blocking wait on the process, not a tight poll, until it exits or
`NEED_MANAGER` appears.

If a task is blocked on a permission prompt, the supervisor can rerun
that **same** command only after deciding the mode should be looser;
do not quietly switch to `--dangerously-skip-permissions` as a
workaround. MirrorWire's skip-permissions path remains an option if
acceptEdits proves unusable on this box, still bound by AGENTS.md
device rules.

Copy `proposal/settings.json` to `.claude/settings.json` in the repo
before the first run.

## Prompt shape

A good prompt (see `/workspace/mw-release-notes/prompt-s-*.md` and
`/home/box/claude-loop/next.md`) includes:

1. Where to work (repo path, worktree, branch; "do not check out a
   branch another worktree holds").
2. What to read first: AGENTS.md, HANDOFF top, decisions, glossary,
   layout, the relevant upstream file.
3. **One** task, with a definition of done.
4. Verify commands for this phase.
5. Git rules: identity, no AI attribution, no push, non-interactive
   git, new HANDOFF top section, append devlog.
6. `NEED_MANAGER` instructions.

Do not put tokens, passphrases, or host serial numbers in the prompt
file.

## Supervisor checklist after each session

1. Confirm the process exited and inspect the JSON result
   (`result`, cost if present). If `NEED_MANAGER` or `BLOCKED`, pause
   and report.
2. Run `scripts/verify.sh` (phase-aware). Fix or send back a follow-up
   session if the gate fails.
3. Read the new HANDOFF top section: goal, done, decisions, questions,
   SHAs, what actually ran.
4. `git status` / `git log` in both this repo and `bcachefs-tools` if
   the port was touched. Commits must use the right author and must not
   contain AI trailers.
5. Confirm there was no `git push` and no write to a real device.
6. Only the manager pushes, with `env -u GITHUB_TOKEN git push`, after
   a green verify, when Thomas has a remote.

## Usage probe

MirrorWire's probe is a short `claude -p "say ok" --output-format
stream-json --verbose --model haiku` and then reads
`five_hour` / `seven_day` `utilization` from the `unifiedWindows`
field. Reuse that logic (see `proposal/scripts/run-gated.sh`). Do not
print raw account payloads in logs beyond those two numbers and a
timestamp.

## What this box can and cannot do today

Installed and fine for a spike: Rust 1.100.0 (upstream asks for
≥ 1.89, edition 2024), git, the shallow clone at
`bcachefs-tools/` (23 MB).

Not installed at the moment: the `x86_64-pc-windows-gnu` target,
MinGW (`x86_64-w64-mingw32-gcc`), Wine. Those belong on the root
disk (`/`), which has ample space. The supervisor or a first "setup"
session should install them with the usual user-level rustup plus
OS packages the box already allows.

No KVM Windows VM on this cloud box is planned; phase 2 moves to
Thomas's computer.
