# Choices made by sessions

AGENTS.md section 5 says: "Everything else: decide, record the choice in `docs/agents/choices.md` (one dated
line), mention it in HANDOFF, keep going."
This file collects those choices, the ones a session made itself without asking the owner.

It is separate from [decisions.md](decisions.md), which holds the owner's decisions. A choice here
does not change a decision there; reversing or widening an owner's decision still needs the owner.

Each entry is dated, names the session, the choice and the reason. Entries are appended, newest at
the bottom; an older entry is not edited. A later choice that replaces one says which.

Entry shape:

```
- YYYY-MM-DD, session <name>: <the choice>. Reason: <why>.
```

## Entries

- 2026-12-19, session canary1: the canary's `frontend` job compares, per workspace (`crates/bcw`, `fuzz`), only
  upstream's `[patch.crates-io]` entries for crates named in that workspace's refreshed `Cargo.lock` against the
  workspace's whole table, instead of the plain table diff the plan named. Reason: bcw and fuzz carry only `funty`
  because they link neither `fuser` nor `walkdir`, so the plain diff differs every night (run at 66f0d49); the
  filtered one still reports a fork upstream adds or changes for a crate they link and an entry upstream drops
  (scratch `bitvec` line and dropped `funty`: reported; a crate they do not link: not reported).
- 2026-12-19, session canary1: `frontend` sets `CARGO_TARGET_DIR` to `${{ github.workspace }}/../target` and
  `CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS` for the job. Reason: `runner.temp` is not available in a job's
  `env`; a target outside the checkout keeps `git diff` of the locks clean; the per-target flag keeps `+crt-static`
  off the Linux steps, as in `port-corpus`.
- 2026-12-19, session canary1: every `frontend` stage after apply runs when apply succeeded, also when `locks`
  failed. Reason: the plan's gating; a failed lock refresh then also shows as failed `--locked` stages, which the
  summary lists together.
