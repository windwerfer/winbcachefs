# How to run Claude Code on this project

A manager loop with conservative permissions, adapted for filesystem work.

## Principles

- **One fresh session per task.** Do not `--continue` a previous
  session for a new step. Put the whole brief in
  `/home/vscode/winbcachefs-manager/prompts/<task>.md`; briefs are kept
  outside the repository. The brief is small and names a single step.
- **The manager writes the prompt, starts the run and verifies; the
  owner (Thomas) pushes.** Claude does not push.
- **Usage is gated** before start and watched during the session, by
  `scripts/run-gated.sh`. Default weekly cap 0.40; start only if
  five-hour utilization is below 0.60. While the session runs, a
  watchdog stops it at 80% of the five-hour window (or at the weekly
  cap) and resumes the same session for a short wrap-up. The manager
  may set FIVE_STOP=0.85 only for a session known to be small. See
  [Usage gate and watchdog](#usage-gate-and-watchdog) below.
- **`NEED_MANAGER` pauses the loop.** If the JSON result (including a
  wrap-up result) or the newest HANDOFF section (up to the first
  `---` line) contains `NEED_MANAGER`, do not start the next task.
- **Worktrees** if the main checkout is dirty or two tasks might edit
  the same tree.
- Commit identity and the two `Assisted-by` trailers are in AGENTS.md
  section 4; `.claude/settings.json` turns Claude Code's own lines off.
- **Doc bookkeeping is capped** at one HANDOFF section and one
  devlog entry per session; statuses go in `scorecard/*.toml` (the
  scorecard and the ROADMAP stage gates are generated from them), and
  only contracts keep a revision table. The budget goes to code.
  HANDOFF is not a reference: it holds what the next session needs,
  and every durable decision, choice or finding goes to `docs/`.

## Recommended invocation (this cloud box, phases 0–1)

The permission set is conservative on purpose: this is filesystem
code, acceptEdits is enough to write the tree, and it avoids a blanket
bypass if a prompt or hook ever goes
wrong. `allowedTools` does not include a web/browser tool unless a
task explicitly needs public docs.

```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=3600000
export GIT_PAGER=cat
export GIT_EDITOR=true

# scripts/run-gated.sh probes usage, starts the session with a known
# --session-id, watches usage on the live stream-json, and wraps up
# if a cap is reached:
# The brief is kept outside the repository:
scripts/run-gated.sh TASK /home/vscode/winbcachefs-manager/prompts/TASK.md
```

The script's own Claude invocation is equivalent to:

```sh
claude -p "$(cat /home/vscode/winbcachefs-manager/prompts/TASK.md)" \
  --session-id <uuid> \
  --permission-mode acceptEdits \
  --allowedTools "Bash Edit Write Read Glob Grep MultiEdit TodoWrite" \
  --output-format stream-json \
  --verbose
```

A usage wrap-up is the same permissions and tools, with `--resume <uuid>`.
The final `result` event is copied to `prompts/TASK.json` (and
`prompts/TASK.wrapup.json` after a wrap-up) so the supervisor checklist
below still applies.

Start long runs with `setsid nohup` (or the gated script under
`setsid nohup`) so a hangup does not kill the session. Watch with a
blocking wait on the process, not a tight poll, until it exits or
`NEED_MANAGER` appears.

If a task is blocked on a permission prompt, the supervisor can rerun
that **same** command only after deciding the mode should be looser;
do not quietly switch to `--dangerously-skip-permissions` as a
workaround. Skipping permissions remains an option if acceptEdits
proves unusable, still bound by AGENTS.md device rules.

Copy `proposal/settings.json` to `.claude/settings.json` in the repo
before the first run.

## Prompt shape

A good prompt includes:

1. Where to work (repo path, worktree, branch; "do not check out a
   branch another worktree holds").
2. What to read first: AGENTS.md, HANDOFF top, decisions, glossary,
   layout, the relevant upstream file.
3. **One** task, with a definition of done.
4. Verify commands for this phase.
5. Git rules: identity, the two `Assisted-by` trailers, no push,
   non-interactive git. Commit after each finished step. Keep the newest HANDOFF
   section current as you go (state and exact next step), not only at
   the end; append devlog. Leave half-done work uncommitted and listed
   in HANDOFF; do not stash it (a usage stop may end the session).
6. `NEED_MANAGER` instructions.

Do not put tokens, passphrases, or host serial numbers in the prompt
file.

## Supervisor checklist after each session

1. Confirm the process exited and inspect the JSON result
   (`result`, cost if present). If `NEED_MANAGER` or `BLOCKED`, pause
   and report.
2. Run `scripts/verify.sh` (phase-aware). Fix or send back a follow-up
   session if the gate fails.
3. Read the new HANDOFF top section: goal, done, questions, SHAs, what
   actually ran; the session's choices are in `choices.md`.
4. `git status` / `git log` in both this repo and `bcachefs-tools` if
   the port was touched. Commits must use the right author and end with
   the two `Assisted-by` trailers.
5. Confirm there was no `git push` and no write to a real device.
6. Append the session's row to "Measured sessions" in
   [ROADMAP.md](../../ROADMAP.md#measured-sessions), from the gated log.
7. Only the owner (Thomas) pushes, after a green verify.

## Usage gate and watchdog

`scripts/run-gated.sh <name> <prompt-file>` is the only way a briefed
session should be started. It does three things.

**Start gate.** A short Haiku probe (`claude -p "say ok" --output-format
stream-json --verbose --model haiku`) reads `five_hour` / `seven_day`
`utilization` from `unifiedWindows`. The session starts only if
`seven_day` is below the weekly cap and `five_hour` is below
`FIVE_START`. There is no `claude usage` command; this probe is used
only before start, and as a fallback if the live stream goes quiet.

**In-session watchdog (token-free).** The session is started with
`--session-id <uuid> --output-format stream-json --verbose`. After each
model call the CLI emits a `rate_limit_event` whose
`rate_limit_info.unifiedWindows.{five_hour,seven_day}.utilization`
fields are the same 0–1 fractions as the probe (documented CLI
stream-json output; no extra tokens, no credentials, no internal
endpoints). The watchdog reads those events as they arrive. If no
fresh reading has appeared for `WATCH_INTERVAL` seconds, it retries
the Haiku probe; a failed fallback probe is logged and retried, and
does not stop the session.

When `five_hour` reaches `FIVE_STOP` (default 0.80), `seven_day`
reaches the weekly cap, the stream reports a rejected rate limit, or
the result is a 429 / `usage_limit_reached`, the script signals the
Claude process (SIGINT, then SIGTERM, then SIGKILL) and resumes the
same session id with a short wrap-up prompt: no new work; commit
finished work in small commits with the repo identity; leave half-done
changes uncommitted (do not stash) and list them in HANDOFF; update
`HANDOFF.md` and `log/devlog.md`; stop. The wrap-up has its own
ceiling (`FIVE_WRAPUP_STOP`, default 0.90) and a wall-clock timeout
(`WRAPUP_TIMEOUT`, default 600 s).

Do not print raw account payloads in logs beyond those two utilization
numbers, a timestamp, and the stop reason.

**Environment (defaults in brackets)**

| Variable | Default | Role |
|---|---|---|
| `WEEKLY_CAP` | 0.40 | seven_day cap for start and stop; only applied while `now < CAP_UNTIL_EPOCH` |
| `CAP_UNTIL_EPOCH` | unset | required for `WEEKLY_CAP` to take effect; otherwise the cap is 0.40 |
| `FIVE_START` | 0.60 | do not start if `five_hour` is already at or above this |
| `FIVE_STOP` | 0.80 | end the session at this five-hour utilization. `FIVE_STOP=0.85` is allowed only for sessions the manager knows will be small |
| `FIVE_WRAPUP_STOP` | 0.90 | kill the wrap-up at this five-hour utilization |
| `WATCH_INTERVAL` | 60 | seconds between fallback probes, and max age of a stream reading before one is attempted |
| `STOP_GRACE` | 30 | seconds to wait after SIGINT before SIGTERM |
| `TERM_GRACE` | 10 | seconds to wait after SIGTERM before SIGKILL |
| `WRAPUP_TIMEOUT` | 600 | max seconds for the wrap-up resume |

**Exit codes**

| Code | Meaning |
|---:|---|
| 0 | session finished; no `NEED_MANAGER` |
| 2 | pre-start usage probe failed |
| 3 | weekly cap already reached; session not started |
| 4 | five-hour window already ≥ `FIVE_START`; session not started |
| 5 | `NEED_MANAGER` in the session or wrap-up result, or in the newest HANDOFF section |
| 6 | stopped at a usage limit and the wrap-up finished |
| 7 | stopped at a usage limit but the wrap-up failed or was killed |

Outputs land under `prompts/<name>.*`: `.json`, `.err`, `.stream.jsonl`,
`.session-id`, and on a usage stop `.wrapup.json`, `.wrapup.err`,
`.wrapup.stream.jsonl`, `.stop-reason`. Those files are gitignored.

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
