# Prior art: how the sibling projects run AI-driven work

Research notes from 2026-12-05 that the rules in `AGENTS.md` come from.

Upstream `bcachefs-tools` was cloned shallowly (gitignored) to
`/workspace/bcachefs-windows/bcachefs-tools` (23 MB source).

## Best practices taken from existing projects

### MirrorWire (`/workspace/mirror-app`, `/workspace/mirror-win`, `/workspace/mw-release-notes`, `/home/box/claude-loop`)

- Short `CLAUDE.md` that is just `@AGENTS.md`
  (`/workspace/mirror-app/CLAUDE.md`). Rules live in one place.
- `AGENTS.md` is binding; `docs/agents/` holds architecture, testing,
  roadmap, and an append-only `docs/agents/decisions.md`. If code and
  docs disagree, the doc is the bug report
  (`/workspace/mirror-app/AGENTS.md`).
- `.claude/settings.json` turns off commit/PR attribution and
  `includeCoAuthoredBy` (same file in neurofeed). Added after tools
  started appending AI co-author trailers.
- `HANDOFF.md`: **new top section per session** (goal, done, decisions,
  open questions, verify, SHAs, hardware steps, next step). Older
  sections stay. Sessions chain this way
  (`/workspace/mirror-win/HANDOFF.md` is the large example).
- `NEED_MANAGER` in HANDOFF and as the last line of the result pauses
  the loop (`/home/box/claude-loop/run.sh` looks for it in the JSON).
- Headless loop: one **fresh** `claude -p "$(cat prompt.md)"` per task,
  `--output-format json`, usage probe first. Current MirrorWire coding
  loop uses `--dangerously-skip-permissions`
  (`/workspace/mw-release-notes/run-gated.sh`). An earlier loop used
  `--permission-mode acceptEdits` plus an explicit `allowedTools` list
  (`/home/box/claude-loop/run.sh`).
- Usage gating: weekly cap default **0.80**; start only if five-hour
  utilization is below **0.60**; a session is assumed to use ~20% of the
  five-hour window (`run-gated.sh`, `rules-common.md`).
- `cargo xtask ci` as a single gate; report only what actually ran;
  never claim hardware works from a VM.
- Git worktrees for parallel sessions. Commit identity
  `Thomas Grok Bot Barth <windwerfer@gmail.com>`, no AI attribution,
  non-interactive git, `env -u GITHUB_TOKEN` for push/gh. **For this
  project the manager pushes, never Claude** (stricter than
  MirrorWire's "push to main" rule).
- Clean-room (D20) is a MirrorWire rule born of licence risk. **It
  does not apply here.**

### neurofeed / neurofeed-egui (`/workspace/neurofeed`, `/workspace/neurofeed-egui`)

- Binding git rules at the top of `AGENTS.md`: identity, never push to
  `main`, worktrees when the checkout is dirty
  (`/workspace/neurofeed/AGENTS.md`).
- `docs/decisions.md`: dated entries with reasons, append-only; do not
  reopen without a new entry (`/workspace/neurofeed-egui/docs/decisions.md`).
- Glossary / precise terms from day one (workspace map + contracts under
  `.ai/` and `docs/`; we propose an explicit `docs/agents/glossary.md`
  so agents do not invent words).
- File-size / complexity caps enforced by clippy
  (`too-many-lines-threshold = 100` in `clippy.toml`) — apply to **our**
  new code, never as a rewrite of upstream `fs/`.
- Golden tests for format and engine contracts
  (`crates/nf-feedback/tests/golden`); bless only with a reason.
- `.ai/` for live task notes, with finished work moved to
  `.ai/archive/` (`.ai/README.md`). PhotoCraft's lesson, and neurofeed's
  own appendix, replaced a single `.ai/active-task.md` with an
  **append-only `log/devlog.md`**, because sessions end abruptly and
  parallel agents trample a single "current task" file
  (`AGENTS.md` appendix; `/workspace/neurofeed/log/devlog.md`).
- "Never crash" outranks features; crash fixes need a regression test.
- Lessons file that records what PhotoCraft/SolidCraft tried and
  reverted (`docs/lessons-from-photocraft-solidcraft.md` §8–9): measure
  before perf claims, stale docs after a revert mislead the next agent,
  optional heavy features need a gate, typed contracts on day one.
- Headless: `claude -p … --permission-mode acceptEdits --allowedTools "Bash Edit Write Read Glob Grep MultiEdit TodoWrite"`
  with `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=3600000`, started with
  `setsid nohup`, watched with a blocking wait. Briefs stay small. The
  manager pushes.

### PhotoCraft (`/workspace/photocraft`)

- `AGENTS.md` (~160 lines): orientation table, workspace map, golden
  rules, "before you finish" command list, parallel-agent rules
  (`CARGO_TARGET_DIR=target/agent-<name>`, surgical edits to shared
  files).
- "Sessions can end abruptly, so the dev log plus a green tree is how
  the next agent picks up."
- `docs/decisions.md` is short ADR-style; most rationale lives in
  architecture docs and the devlog — keep the decision log for
  *frozen* choices only.
- User-docs have their own `docs/user/AGENTS.md` + `CLAUDE.md`. We do
  not need that split yet.
- Failures that became rules (from the neurofeed lessons file, with
  PhotoCraft commit evidence): unbenchmarked perf rewrites got
  reverted; docs left describing a reverted design; format work landed
  before oracle tests; silent default changes.

### Upstream bcachefs-tools (`bcachefs-tools/AGENTS.md`)

Rules any upstreamable patch must follow:

- `mem::forget` is banned unless something specifically requires it.
- Research first, design, then small implementations. Notes are
  first-class output.
- `.claude/` notes are untracked; a release `git clean -xfd` once
  deleted them, so Kent symlinks notes *out of the tree*. **Our**
  lasting notes belong in `docs/` and `log/devlog.md`, not only in
  untracked `.claude/`.
- Calibrate to risk: go slow in `fs/`; more autonomy in tools leaf
  code; discuss interfaces.
- Comments explain *why*, not what. No narrating doc comments. **No
  `SAFETY:` comments** (opposite of MirrorWire's unsafe rule). "Code
  that merely looks thorough is not good code" is clearly aimed at
  AI slop.
- Clean, orthogonal commits; commit working code before a refactor.
- Architecture we rely on: `os/` is "a port per build".
  `fs/mod.rs` already switches:

  ```rust
  #[cfg_attr(kernel, path = "../os/linux_kernel/mod.rs")]
  #[cfg_attr(not(kernel), path = "../os/linux_user/mod.rs")]
  pub mod os;
  ```

  That is the hook. `os/linux_user` is ~6.6k lines of Rust;
  `os/linux_kernel` is large and out of scope; `fs/` is ~192k lines.

### Claude on this box

- Binary: `/home/box/.local/bin/claude`, v2.1.326.
- Project settings in the sibling repos disable AI attribution.
- Home `~/.claude.json` holds account/session state (not logged here).
- `~/.claude/policy-limits.json` allows computer use and is otherwise
  uninteresting for this loop.
- No useful repo-level hooks or pre-commit hooks were in use; gates
  are `xtask ci` / scripts and GitHub Actions, not git hooks.

## Proposed layout

See [LAYOUT.md](layout.md). Short version: this repo is the control
plane; `bcachefs-tools/` is a (later) submodule of a `windows-user`
branch on a fork; Windows code lives in `os/windows_user/`; the
upstream diff stays a cfg path hook plus target-specific Cargo deps.
Put `CARGO_TARGET_DIR` on `/var/tmp/bcachefs-windows-target` (root
disk, ~121 GB free), not under `/workspace` (~30 GB free).

## Key rules (draft AGENTS.md)

See [AGENTS.md](../../AGENTS.md). The load-bearing ones:

- Image files only; no writes to real devices without a named owner go-ahead.
- Rebasable hook; do not reformat upstream `fs/` or `os/linux_*`.
- Upstream-bound code follows upstream AGENTS.md (comments,
  `mem::forget`, SPDX `GPL-2.0`).
- Hostile images must not panic; crash fixes need tests; goldens are
  blessed with a reason.
- Report only what ran; Wine is not a Windows kernel.
- GPL-2.0; check WinFsp licence before phase 2 (`NEED_MANAGER` if
  unclear). GPL-2.0-only + GPLv3 is a real risk.
- Commit as `Thomas Grok Bot Barth <windwerfer@gmail.com>`, no AI
  attribution. Manager pushes (`env -u GITHUB_TOKEN git push`). Claude
  never pushes.
- HANDOFF new top section; append `log/devlog.md`; `NEED_MANAGER`
  pauses the loop.
- One session, one briefed step.

## Claude Code run recommendation

See [claude-loop.md](claude-loop.md) and
[scripts/run-gated.sh](../../scripts/run-gated.sh).

```sh
export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=3600000
claude -p "$(cat prompts/TASK.md)" \
  --permission-mode acceptEdits \
  --allowedTools "Bash Edit Write Read Glob Grep MultiEdit TodoWrite" \
  --output-format json
```

Usage-gated, `setsid nohup` for long runs, supervisor runs
`scripts/verify.sh`, reads HANDOFF, and only then (maybe) pushes.
Prefer **acceptEdits** over MirrorWire's current
`--dangerously-skip-permissions` because this is filesystem work.

## Disk estimate

`/workspace` (`/dev/vdb`): ~30 GB free. `/` (`/dev/vdc`, also `/tmp`
and `/var`): ~121 GB free. `/home/box` sits on the tight disk.

| Item | Estimate |
|---|---|
| Shallow `bcachefs-tools` clone (already present) | **23 MB** |
| Full history later (for comfortable rebases) | maybe 0.2–0.5 GB |
| `x86_64-pc-windows-gnu` rustup target + MinGW | 0.5–1.5 GB (install on `/`) |
| Cargo registry crates | 0.5–1 GB |
| Native debug build of `fs/` (~192k LOC) + tools | **8–15 GB** (MirrorWire's much smaller debug `target` is already 8.7 GB) |
| `x86_64-pc-windows-gnu` debug build | **8–15 GB** |
| Release builds instead of debug | maybe 3–6 GB each |
| Test images, early on | well under 5 GB |
| Windows VM disk (phase 2) | 40–80 GB — **not on `/workspace`** |

Both debug targets at once can exceed the 30 GB on `/workspace`, which
is why builds must go to `/var/tmp/bcachefs-windows-target`. Phase 0–1
fit this box after MinGW and Wine are installed (neither is present
yet). A Windows VM, or both fat debug targets plus a growing image
library, is the signal to move to Thomas's machine.

## PhotoCraft deep study (2026-12-05)

PhotoCraft (`/workspace/photocraft`) is a ~540k-line Rust project built in weeks by many fresh agent
sessions (1,004 merged PRs by 2026-10-13). What it does, and where each part now lives here.

### What it does

- **Orientation table, not a wall of text.** `AGENTS.md` opens with a "Read | Why" table; 160 lines,
  rules in numbered golden rules, "Picking work" ranked, "Before you finish" as a command list.
- **Three-layer progress documents.** `ROADMAP.md` (one page: stage, two parity numbers, every
  dimension, what's next), `docs/target-app-parity.md` (methodology, weights, evidence),
  `docs/gaps.md` (ranked work list), plus per-dimension parity files (`file-format-parity.md`,
  `ui-parity.md`, `hardware-parity.md`, …) and generated `parity-checklist.md` and `scorecard.md`.
- **Dated status line and revision history on every one**
  (`Last reviewed · Last updated · Change · Target`), from the craftrules `progress-docs` standard.
- **Gap entries** with a fixed shape: Missing / Partial / Evidence / Impact / Estimate, ranked,
  each linked to a parity doc and to checklist ids (`TOOL-…`, `FILE-…`), with an hours estimate
  calibrated from merged PRs, and "Human" marking what an agent cannot finish.
- **A stage with a gate.** The alpha gate lists six core workflows run end to end; any "no" keeps
  the project pre-alpha. Estimates by audience.
- **Milestones M0–M12 with a definition of done each**, and a ranked "Current focus".
- **Scorecard generated from committed TOML** (`scorecard/*.toml`: id, target, status, issue, note)
  plus perf budgets and corpus floors; `cargo xtask scorecard --check` fails CI when stale. "Statuses
  must be true on main."
- **Never invent a number.** Budget scenarios the code cannot run carry `not_measurable` and a
  reason; a contended machine's baseline is labelled as such and refused by `--update-baseline`.
- **Measured-performance documents**, one per change: what was slow and the evidence (assembly,
  counters), no API change, an output-equivalence table (fixtures, FNV hashes, max delta), and a
  timing table (machine, rustc, interleaved runs, median).
- **Oracles and floors.** The CPU compositor is the oracle for the GPU path; real Photoshop-authored
  PSDs are the oracle for the PSD code; corpus floors (`pass_floor`, `roundtrip_floor`) only rise;
  corpora are pinned by commit with sha256 manifests (`xtask/src/corpus_pins.rs`, `xtask/*.sha256`),
  fetched not committed, opt-in by cargo feature, and a missing corpus fails loudly.
- **Enforced architecture.** `cargo xtask layers` rejects a dependency from a lower layer to a
  higher one; a native-format crate fails to compile when the document model gains a field.
- **Never-crash discipline.** Lints forbid `unwrap`/`panic` in non-test code; a `panic_hunt` test
  fuzzes every command with adversarial parameters; a parser-hardening checklist (checked
  arithmetic, bounds before allocation, zero/max/max+1/truncation tests) and a fuzzing policy
  ("a time-limited run with no findings is evidence of that run only").
- **Dated decision records** (`docs/decisions.md`) that explain a hard choice and its rejected
  alternative; the devlog and a green tree carry state across sessions (the devlog is local there).
- **Tooling hygiene.** `rustfmt.toml` with a `.git-blame-ignore-revs` for the bulk format commit,
  `clippy.toml` with `disallowed-types` and a cognitive-complexity threshold, nextest with a
  pinned version (advisory-driven), `fail-fast` and slow-test timeouts in CI, a nightly perf workflow
  that never runs on pull requests.
- **Parallel-agent rules.** Own `CARGO_TARGET_DIR`, edit only your files, new commands in new
  modules, manifests created atomically.

### What we took, and where it lives

| PhotoCraft | winbcachefs |
|---|---|
| Orientation table, "Picking work", "Before you finish" | `AGENTS.md` (orientation table, §8 Picking work, §3 gates) |
| One-page `ROADMAP.md` with stage, dimensions, upcoming, progress log | `ROADMAP.md` (phases 0–5, stage gates, current focus, estimates) |
| Alpha gate: core workflows end to end | `ROADMAP.md` › Stage gates (W1–W13) |
| Milestones with a DoD | `ROADMAP.md` › Phases |
| `gaps.md`, ranked, Missing/Partial/Evidence/Impact/Estimate, "Human" | `docs/gaps.md` (G1–G16) |
| Per-dimension parity documents | `docs/parity.md` (one file, sections per capability area; statuses delegated to the scorecard) |
| `scorecard/*.toml` and generated `docs/scorecard.md` with `--check` | `scorecard/*.toml`, `xtask/src/scorecard.rs`, `docs/scorecard.md`; verified inside `cargo xtask verify` |
| Status line and revision history on every progress doc | `xtask/src/progress.rs` (checked), `AGENTS.md` §10 |
| Format and protocol contracts with golden tests | `docs/contracts/` (OS backend, on-disk versions, test images, Windows semantics) and rule "bless goldens with a reason" |
| Corpus pins, sha256 manifests, fetch-not-commit, fail-if-missing | `docs/contracts/test-images.md` (design; implementation is TEST-1) |
| Oracle (CPU compositor, Photoshop PSDs) | Linux build plus seeded generator as the two oracles (`test-images.md`, `architecture.md`) |
| Floors only rise | `docs/contracts/README.md` rule 4, `AGENTS.md` §8 |
| Measured-performance documents; contended baselines; `not_measurable` | `docs/performance.md` (method, no numbers), `scorecard/perf.toml` |
| Parser-hardening checklist, fuzz policy, hostile inputs | `docs/hardening.md`, `scorecard/safety.toml` |
| Never-crash lints and `panic_hunt` | workspace lints, hostile corpus (SAFE-2), `AGENTS.md` §1.4 and §9 |
| Architecture "current state wins over plan", "rules from day one" table | `docs/architecture.md` |
| `cargo xtask layers` | planned as the upstream-diff gate (TOOL-10) |
| Dated decision records | `docs/agents/decisions.md` (six new entries) |
| Own code style vs upstream-compatible style | `AGENTS.md` §9 |
| Parallel-agent rules | already in `AGENTS.md` §4 (worktrees, own `CARGO_TARGET_DIR`) |

### What we did not take

- **Hours calibrated from merged PRs.** We have none; hours are labelled uncalibrated.
- **A devlog that is local and gitignored.** Ours is committed: the loop spans machines.
- **mdBook, contributor credits, release playbook, nextest, `.git-blame-ignore-revs`, a nightly perf
  workflow.** Each needs something we do not have yet (users, a release, a baseline, a bulk format
  commit); add them when the need appears.
- **A command registry or UI parity lists.** No equivalent here; the parity file is organised by
  bcachefs capability instead.

