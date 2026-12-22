# HANDOFF: session bti-s3 (+ bti-s3b), winbcachefs switched over to bcachefs-test-images (2026-12-21)

## Goal
Brief bti-s3 (S3 of [plan-shared-corpus](docs/agents/plan-shared-corpus.md)): pin `bcachefs-test-images` at
0a67790 in `CORPUS`, fetch it with `scripts/corpus-fetch.sh`, keep only the check half of `corpus.py` (it runs
`bti build`/`pack`/`mutate`), delete the moved files, update scripts, CI and docs. bti-s3 stopped at the usage
limit after 073423c and d62815c; bti-s3b reviewed its uncommitted edits (kept, with fixes; rewrote the tests) and finished.

## Result: done, gates passed, committed
- `corpus.py`: check half only. Builds with `bti build` (profile `windi-full`, `windi-subset` with `--subset`,
  `windi-bundle --reuse` for the bundle; the damaged rows by `--row` too), reads `WORK/index.json` (row flags,
  images, BLOCKED/failed, base rows), counts bti's self-checks as checks, packs with `bti pack` and adds
  `bundle.json` (`images`, `answers`, `order`), lists hostile variants with `bti mutate --list`. Reader
  expectations stay here (`READER`, `REFUSALS`, `DAMAGED`, `Exit`); goldens moved to `scripts/corpus/expect/`.
  Of bti's library only `manifest.py` is imported (plus `fuzz/seed.py`'s generator imports: choices.md).
- Deleted: `scripts/corpus/{trees,superblock}.py`, `manifests/` (incl. `dev-encrypted.tsv`), `build-writer.sh`,
  `writer-fix.patch`, `crates/bcw-fixture/` (not a workspace member, so `Cargo.toml`/`Cargo.lock` unchanged).
- `realdev.py` keeps its cases' format arguments, trees via `bti gen`; `prepare_nvme.py`, `scripts/real/manifest.py`
  (`bti/` beside it in the kit, else the checkout's), `fuzz/seed.py` follow.
- Scripts: `lib.sh` `use_corpus`, `corpus_short`, `build_writer`, `build_fixture`; `verify.sh` (images in
  `BCW_IMAGES`, since `BCW_CORPUS` is now the checkout), `port-tests.sh` (`fixture` builds `bc-fixture`),
  `realdev.sh`, `real/kit.sh` (copies `lib/bti/` whole), `winvm/corpus.sh`. CI (`ci.yml`, `fuzz.yml`,
  `sonarcloud.yml`) runs `scripts/corpus-fetch.sh`, which clones the pin to `../bcachefs-test-images`.
- Tests rewritten for the new shape: `scripts/corpus/fakebti.py` fakes what `bti build` leaves; the real `bti`
  runs for `list`/`gen`/`mutate`/`pack`. New `RealdevFormats` checks realdev's cases against bti's device rows.
- Docs: test-images contract (major, decision 2026-12-21), development.md, gaps G6, scorecard TEST-1/2/4,
  upstream-update.md, sonarcloud.md (e10 dropped), choices.md.

## Verification (this box, `. /var/tmp/bcw/env.sh`, `BCW_CORPUS` = `/var/tmp/bti-s3/bcachefs-test-images`, a clean clone at 0a67790)
1. `cargo xtask ci`: exit 0. `cargo xtask verify` (with `BCW_BUNDLE` the new bundle): exit 0, `CORPUS: bcachefs-test-images
   at 0a67790`, kit harness self-test 33 of 33. `cargo xtask scorecard --check`, `roadmap --check`: current.
2. `BCW_IMAGES=/var/tmp/bti-s3/images BCW_FIXTURE_TARGET=/var/tmp/bti-s3/fixture-target scripts/verify.sh 1`: exit 0
   (1 h 39 min). Python tests OK (131; 136 after `RealdevFormats` was added, rerun with `scripts/pycover.py`: OK);
   `build_fixture` built `bc-fixture` against `bcachefs-tools/` (11 unit + 4 oracle tests pass); `bti build`: 30 rows,
   30 done; **20 images, 26404 of 26404 checks**; hostile **20 rows, 640 variants, 640 clean, 0 crash, 0 hang**.
   `corpus-results.toml`: every count equal except `checks`/`passes` 26403 -> 26404; `hostile-results.toml` unchanged.
   The NVMe script tests were skipped (no `../.devcontainer` beside this worktree).
3. `BCW_FIXTURE=... scripts/port-tests.sh bundle /var/tmp/bti-s3/bundle-work $ORACLE /var/tmp/bti-s3/bundle`: images 9,
   **562 of 562**; then `scripts/port-tests.sh check-bundle /var/tmp/bti-s3/bundle ...` under Wine: **562 of 562**
   (561 before + bti's unclean self-check, which `windi-bundle` includes).
4. `BCW_BUNDLE=/var/tmp/bti-s3/bundle scripts/real/harness/check.sh`: kit self-test **33 of 33** (Wine, pwsh 7.4.22).
5. `actionlint .github/workflows/*.yml` (shellcheck on PATH): exit 0. `shellcheck scripts/corpus-fetch.sh`: clean.
6. `corpus-fetch.sh` by hand: pinned clean checkout accepted; another commit and a dirty one refused (exit 1);
   `BCW_CORPUS_UNPINNED=1` accepted with a note; a missing checkout clones GitHub's repository, which **has no
   0a67790 yet** (refused). Nothing ran on Windows or on a device.

## Open / notes for S4
- **CI needs the push:** `corpus-fetch.sh` clones `https://github.com/windwerfer/bcachefs-test-images.git`. Until
  0a67790 is pushed there, every CI job that fetches it fails. Push bcachefs-test-images before (or with) this branch.
- The full check's `checks`/`passes` rose 26403 -> 26404 and the bundle 561 -> 562: bti's unclean self-check is
  now counted. Every other count is equal; floors unchanged.
- `bc-fixture` has no `version` subcommand (`index.json` `engines.fixture.version` is null), as S2 noted.
- The NVMe drive's script tests were skipped by `verify.sh` in this worktree (no `../.devcontainer` here).

## Commits
073423c (decision), d62815c (`CORPUS`, `corpus-fetch.sh`, xtask pin check), 31bc635 (the switchover), and this
records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes bcachefs-test-images (0a67790) and this branch; then S4 (Android rows, abfs projection, `bti matrix`).

---

# HANDOFF: session corpus-plan, shared test-image repository planned; testing notes split (2026-12-21)

## Goal
Brief corpus-plan: (1) `docs/agents/plan-shared-corpus.md`, the plan to move the test-image generator to
`bcachefs-test-images` for winbcachefs and androidbcachefs (`andi`); (2) split `docs/future_ideas_testing.md`
into `_ro.md` and `_rw.md`. Plan and docs only: no code, script, patch or `bcachefs-test-images` change.

## Result: done, gates passed, committed
- `docs/agents/plan-shared-corpus.md`: the split (what makes an image moves; what judges a reader stays), the
  repository layout, the `bti` CLI (`--bcachefs-bin`, `--writer-bin`, `--fixture-bin`; BLOCKED, not skipped),
  rows and profiles for both users (`smoke` default), `index.json`, manifest schema v1 (= `trees.py` today,
  frozen) and the byte-exact projection to Android's TSV, Android's next kinds (GPT/MBR, `damaged-dirent`,
  `symlinks`), the four-way table, pinning by a `CORPUS` file + `${BCW_CORPUS:-../bcachefs-test-images}`
  (not a submodule), sessions S1-S5 with gates, open questions Q1-Q7 (owner) and A1-A7 (`andi`).
- `docs/future_ideas_testing_ro.md` (raw `\\.\` paths open read-only for W13; reserved names refused by
  `export`, exit 7) and `docs/future_ideas_testing_rw.md` (marked not planned, SAFE-1 / G14);
  `docs/future_ideas_testing.md` removed (nothing linked to it).
- Inspected read-only: androidbcachefs at e3d6809 (`make-test-image.sh`, `tree-manifest.py`,
  `smoke-walk/src/manifest.rs`, its test-images contract). `bcachefs-test-images` is empty (no commit).

## NEED_MANAGER
Before S3 (S1 and S2 work only in `bcachefs-test-images` and could start once the owner opens it for them):
1. Q1: amend the 2026-12-05 decision and `test-images.md` "Storing and pinning": generator + manifests in the
   corpus repository and a `CORPUS` pin, instead of stored images and `xtask/images.sha256`. Recommended: yes.
2. Q2: is `windwerfer/bcachefs-test-images` public (CI checkout without a secret)? Recommended: public, GPL-2.0.
3. Q3: this plan names androidbcachefs (the brief asked for it), against the 2026-12-13 practice of leaving
   other projects unnamed. Recommended: allowed in `docs/agents/` and the testing notes only.
4. May S1 commit in `/workspaces/bcachefs/bcachefs-test-images` (branch, no push)?
Q4-Q7 and A1-A7 (for `andi`): the plan's "Open questions".

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh` (16 patches on 66f0d49), then `cargo clean -p xtask &&
cargo xtask ci && cargo xtask verify && cargo xtask scorecard --check && cargo xtask roadmap --check`: all exit 0
(verify: kit harness self-test 33 of 33). Nothing ran on Windows or a device; no image was built.

## Commits
54fab2c (plan, notes split) and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `corpus-plan`, answers the NEED_MANAGER points, and passes A1-A7 to `andi`. Then session S1 of
the plan (bootstrap `bcachefs-test-images`, no engine).

---

# HANDOFF: session docs-readmes, READMEs and dev docs brought up to date (2026-12-21)

## Goal
Brief docs-readmes: (1) the test state in `README.md`, `docs/contracts/README.md`, `scripts/real/README.txt`;
(2) current-state docs that still put `.devcontainer/` in the repo (moved out in 88dd981). Docs only.

## Result: done, gates passed, committed
- `README.md`: status now 20 test images (`scripts/verify.sh 1`) plus the real-PC run of 2026-12-21 at ff671ea
  (self-test 33/33, bundle 9 images 561/561, linked to `docs/real-windows-results.md`); FEAT-5 row added;
  "snapshots and subvolumes" and "`\\.\` paths are refused" dropped from "Not there yet" (W13 linked);
  real-PC hash evidence in "Is it safe"; the `windows-latest` jobs "have no result yet" instead of "nothing has
  passed on Windows"; dev container at `${BCW_DEVCONTAINER:-../.devcontainer}`.
- `docs/contracts/README.md` (index, no contract changed; status line and history row): enforcement column of
  test-images (20 rows, the bundle, floors) and windows-semantics (manifests, `bcw subvolumes` goldens).
- `scripts/real/README.txt`: the self-test's expected `RESULT: PASS (33 checks)`.
- `.devcontainer/` paths: AGENTS.md (§1.1), CONTRIBUTING.md, docs/development.md, docs/real-windows-test.md,
  docs/agents/nvme-testdrive.md, docs/agents/layout.md (tree), docs/agents/choices.md (the w6-s4 line now says
  w6-s5 moved realdev.sh). History records untouched.

## Open
- `docs/contracts/windows-semantics.md` "Tests" still says the `names`, `casefold`, `big-dir` images do not exist
  yet; they do. A contract, so it needs a dated decisions.md entry: left for the owner.

## Verification (box)
`source /var/tmp/bcw/env.sh; scripts/apply-patches.sh`, then `cargo clean -p xtask && cargo xtask ci &&
cargo xtask verify && cargo xtask scorecard --check && cargo xtask roadmap --check`: all exit 0 (verify: kit harness self-test 33 of 33).
Nothing ran on Windows or a device.

## Commits
See `git log docs-readmes`: one docs commit and this records commit. Uncommitted: nothing.

## Exact next step
Thomas pushes `docs-readmes`.
