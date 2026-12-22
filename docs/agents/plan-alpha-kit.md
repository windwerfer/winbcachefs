# Plan: one kit for one run on the real Windows PC

Closes W1, W5 and W7 ([stage gates](../../ROADMAP.md#stage-gates)). Planned on 2026-12-22 by reading only; nothing here
is built yet. Delete this file when the kit has run and its results are recorded. The owner has
answered its questions (at the end).

## The kit

One zip, estimated at 56 MB from file sizes: the self-test as it is (33 checks), a larger bundle, the hostile part, the
Python pinned in `scripts/winvm/winvm.lock`, and one readable `run-all.ps1` that runs everything, can be started again
after a stop, and writes one `bcw-result-*.txt`. Image files only, no administrator rights. It needs about 2.2 GB free;
the script asks for 4 GB.

- **W1, W5: in the bundle,** because only the bundle compares `show-super` with the oracle. Add `v1.0-empty`, `v1.1-empty`,
  `v1.9-empty`, `v1.24-empty`, `v1.33-empty`, `compress-lz4`, `compress-gzip`; `bundle` must take the corpus writer.
  Expected: `old_version_rows = 6`, `compressed_rows_verified = 3`. The old versions are empty filesystems; the W1 note
  says so.
- **W7: all 640 variants** (20 rows of 32), sent as base images plus the change list of `bti mutate --list`, made on Linux
  from the same images. On the PC the bits are flipped in one working copy and flipped back; after each row its sha256
  equals the base's. Truncations use a fresh copy.
- **The judge is `corpus.py`** (new `check-hostile`): `list -R`, `export`, `subvolumes`, 120 s each. Clean means an allowed
  exit code *and* the same exit code, output and exported hashes as recorded on Linux. Crash, hang, different from Linux
  and could not start are counted apart.
- **W7 is `yes` only with** 640 variants, 640 clean, 0 of each bad kind, all base images unchanged. An exit 0 with an
  answer that differs from the undamaged image's is a bad kind of its own (owner, 2026-12-22), also if Linux agrees.

## Found on the way

- `bundle` records the Linux answers with a debug `bcw` (`scripts/port-tests.sh`); `bcw.exe` is a release build. On
  `v1.24-empty`, `flip-05-block16128`, the debug build panics (`attempt to subtract with overflow`,
  `fs/alloc/buckets.rs:1032`, reproduced 2026-12-22). A release build has no such check; what it does there was not
  run. Record the answers with a release build, and note the panic in [G7](../gaps.md#g7-hostile-images).
- On a hang `hostile_one` calls `wineserver -k`, which Windows does not have.
- `docs/hardening.md` wants a non-zero exit for every hostile variant; the contract and the code allow 0. The contract
  names two commands, the code runs three. The W7 note says 576 variants, the last run had 640.
- `/var/tmp/bcw/bundle` is too old for today's `check-bundle` (no `index.json`): build a new one.

## Briefs, in order

| # | One result | Done when | Separate review |
|---|---|---|---|
| B1 | the bundle has the W1 and W5 rows, answers from a release build; CI's call without a writer still works | `check-bundle` under Wine passes with the counts above | light |
| B2 | the bundle carries the hostile part; `check-hostile`, resumable by row, hang handling for Windows; the panic in G7 | unit tests with a fake crash, hang and wrong output; under Wine 640 of 640 clean and equal to Linux | yes |
| B3 | `run-all.ps1`, one zip, the owner's guide in English and German | the harness runs it end to end, with a stop and a resume; `cargo xtask verify`; then `scripts/verify.sh 1` once | yes |
| B4 | the kit from the merged commit passes in the VM; times and sizes recorded | `RESULT: PASS`; a crashing and a hanging test program are reported without blocking | light |
| B5 | the owner ran it, a worker recorded it | `cargo xtask verify` | no |

## Risks the kit must handle

- **Antivirus** blocks `bcw.exe`: stop with "could not start"; never ask for an exclusion.
- **Crash dialog:** set Windows' error mode in the runner; the 120 s limit is the backstop. B4 proves it.
- **Long paths:** a short scratch folder and `\\?\` paths; `snapshots-deep` never ran on Windows.
- **Sleep** looks like a hang: ask Windows to stay awake; the guide says to plug in.
- **A real hang** counts as one; an extra run is reported beside it, never instead.
- **Account names** in paths are replaced in the result file, and the raw file is never committed.

How long the hostile part takes on Windows is not measured; B4 measures it.

## Answered by the owner

On 2026-12-22 ([decisions](decisions.md)): the kit may contain the pinned Python; W7 is `yes` when all 640 variants pass,
with the note that this covers these variants and not every image; the test-images contract may change to match.
