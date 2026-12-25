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
- 2026-12-19, session docs-handoff1: the 2026-12-19 entry goes at the bottom of decisions.md, though its header says
  "newest first". Reason: every entry since 2026-12-13 was appended at the bottom; the header and the order disagree
  and are left for the manager.
- 2026-12-19, session docs-handoff1: the old crate-table entry of decisions.md (phase 1) has its "(HANDOFF, Open)"
  pointer changed to "(answered: see 2026-12-19)"; nothing else in it. Reason: the brief asked for the stale pointer
  to be fixed; the new entry and dependencies.md say what was answered.
- 2026-12-19, session docs-handoff1: the unsafe report's last line cites AGENTS.md rule 1.9, not code-quality rule
  4 as the audit proposed. Reason: rule 4 allows a safety comment but does not require one; rule 1.9 now does.
- 2026-12-19, session docs-handoff1: SAFE-6's new count of sites without a safety comment is a script over
  `cargo xtask unsafe-report`: a comment on the site's line or in the two lines above counts. Reason: there is no
  `SAFETY:` convention in the port to grep for; `docs-handoff2`'s generated `docs/unsafe.md` can make it exact.
- 2026-12-19, session docs-handoff1: the Wine client error of `returning_from_main_never_hangs` and the repro.sh
  idea go to wine-exit-hang.md, not to G17. Reason: G17 lists what CI skips or ignores; this test passes.
- 2026-12-19, session docs-handoff1: D3 of the audit (post-setup.sh cloning upstream master) is not carried over.
  Reason: `.devcontainer/post-setup.sh` now checks out the pin from `UPSTREAM`.
- 2026-12-19, session docs-handoff1: the ROADMAP keeps its `## Measured sessions` heading over the one link line.
  Reason: links to `ROADMAP.md#measured-sessions` elsewhere (history, the manager's notes) still land.
- 2026-12-19, session docs-handoff1: a pin bump's reused-files review goes into a "Reused files, OLD to NEW"
  section of upstream-update.md; the one of 11c35f7 to 66f0d49 stays in upstream-trial.md. Reason: the audit's
  proposal; upstream-trial.md already holds that list.
- 2026-12-19, session docs-handoff1: `bcachefs-tools/` (gitignored) was made by cloning the main checkout's clone,
  checking out the pin and applying `patches/`, not by `scripts/apply-patches.sh`. Reason: no network fetch; verify's
  kit harness needs the applied clone.
- 2026-12-19, session canary2: `corpus.py hostile` looks for every row's image before any row runs, with or without
  `--subset`. Before, it stopped at the first missing image after running the rows before it, so "a missing image
  stops before anything runs" held only for `v1.40-plain`, the first row (the new subset test with `v1.37-empty`
  missing caught it). Reason: the plan's test asks for exactly that; message and exit code are unchanged.
- 2026-12-19, session canary2: `--subset` is a flag that may stand anywhere among `hostile`'s arguments, as
  `--rerun ROW` may. Reason: one parse loop for both; `check --subset` keeps its fixed place.
- 2026-12-19, session canary2: the canary's `hostile` job sets `CARGO_TARGET_DIR` to `${{ github.workspace }}/../target`
  (as `frontend`), so the oracle is `$CARGO_TARGET_DIR/release/bcachefs`, not the plan's
  `bcachefs-tools/target/release/bcachefs`; it runs with `defaults.run.shell: bash` (`-eo pipefail`, so a `| tee`
  to the log keeps the command's failure), passes STATE as `$RUNNER_TEMP/hostile-state.jsonl` so the artifact has the
  shards, and its hostile step fails with "not run: no bcw.exe" when the corpus stage did not build bcw.exe.
  Reason: one target directory for the job; the step logs' tails and state are what the artifact is for; the summary
  then tells "front end does not build on master" from a crash.
- 2026-12-19, session canary2: the hostile subset stays at its 7 rows; plan decision 2 option b (more empty rows) is
  not taken. Reason: the catch check (patch 0005 removed, 15 patches on 66f0d49) crashed on
  `v1.37-empty/flip-15-block16128` at `fs/sb/io.rs:351`, 223 of 224 variants clean, so the subset catches the up1b
  regression as it is.
- 2026-12-19, session docs-handoff2: `docs/unsafe.md` is regenerated by `cargo xtask unsafe-report --write` (and
  `--check`), not a new subcommand; it covers the report's default directories (`xtask`,
  `bcachefs-tools/os/windows_user`). Reason: one command owns the unsafe scan; `--write` and `--check` take no
  other option, so the file never depends on `--dir` or `--base-dir`.
- 2026-12-19, session docs-handoff2: a site's *Comment* mark in `docs/unsafe.md` is "a comment starts on the site's
  line or in the two lines above it", the rule the docs-handoff1 count used (50 of 60 without, unchanged). Reason:
  upstream comments are plain `//` without a `SAFETY:` tag, so the scan cannot judge content; the reviewer reads it.
- 2026-12-19, session docs-handoff2: `cargo xtask verify` checks `docs/unsafe.md` only when `bcachefs-tools/os/windows_user`
  is there, and otherwise says "not checked" as a note. Reason: the file is made from the applied series; the CI
  tooling job has no port tree, the box (`scripts/verify.sh`) does. Failing without it would fail every plain checkout.
- 2026-12-19, session docs-handoff2: the HANDOFF guard (`hygiene::baton_guarded`) covers the brief's list (README.md,
  ROADMAP.md, SECURITY.md, every tracked file under `docs/` outside `docs/agents/`, `scorecard/`) plus both
  `xtask/src/unsafe_scan.rs` and the new `xtask/src/unsafe_doc.rs`; CONTRIBUTING.md is not in it. The match is the
  word `HANDOFF`, case-sensitive. Reason: the brief names those files; `unsafe_doc.rs` writes `docs/unsafe.md`.
  The one hit, os-backend.md's 2026-12-19 history row, is reworded ("the *Windows status* table is the one list of
  stubs"); the rule itself is unchanged, so no new history row or decision.
- 2026-12-19, session w6-s1: `crates/bcw-fixture` has, beyond the plan's file list, `src/apply.rs` (the fs/ calls,
  so `main.rs` and the pure `ops.rs` stay free of them) and `.cargo/config.toml` (bcw's `RUSTC_BOOTSTRAP` list,
  without which fs/ does not build); it depends on `bcachefs-tools/fs` only, not on `bcw-core`, which it does not
  need. Exit codes: 0 done, 1 an op or the open failed, 2 usage or a refused image. New inodes are owned by 0:0.
- 2026-12-19, session w6-s1: the image check refuses `/sys/` as well as the plan's `/dev/`, `/host-dev/` and
  `/proc/`, on the path as given and on its canonical form, so a symlink to a device is refused before
  `metadata()`'s "not a regular file" would be reached.
- 2026-12-19, session w6-s1: CI's `port-native` job runs `port-tests.sh fixture` with `BCW_ORACLE` set to the
  series' own Linux `bcachefs` it has just built (as `port-corpus` uses it for format), so the image tests run in
  CI; checked on the box with that build (`/var/tmp/w6-s1/tools-target/debug/bcachefs`): 3 of 3 passed.
- 2026-12-20, session w6-s2b: `scorecard/floors.toml` gets a new floor `snapshot_rows = 2` next to the raised
  images/list/hash/super/unchanged/passes, as each other row kind (`casefold_rows`, `encrypted_rows`) has one.
- 2026-12-20, session w6-s2b: the canary (upstream master) passes no `FIXTURE`, so its `snapshots` row is BLOCKED
  there (the canary job is left unchanged; building the fixture on master is its own step). `ci.yml`'s
  `port-corpus` builds it and passes it. Directory mtimes are not compared for any row, so the model leaves them as generated.
- 2026-12-20, session w6-s3b: the `bcw subvolumes` golden is a corpus file per fixture row
  (`scripts/corpus/manifests/ROW.subvolumes`), checked by `corpus.py check` under Wine and on Linux, as the
  manifests are; there is no other golden mechanism to reuse. The `DAMAGED` rows run wherever the `snapshots` row
  is checked (so also in CI's `--subset`), and the hostile pass runs `subvolumes` on every variant beside `list -R`
  and `export`. `bcw subvolumes` prints the state only when not live, and the path as upstream's
  `inum_to_path()` gives it, note included.
- 2026-12-20, session w6-s4: `scripts/verify.sh` runs the NVMe drive's script tests from `$BCW_DEVCONTAINER`
  (default `../.devcontainer`, beside the main checkout, where 88dd981 moved it) and skips them, saying so, when the
  directory is not there (a worktree elsewhere). `scripts/realdev.sh` then still looked in `$ROOT/.devcontainer/`;
  w6-s5 moved it to the same `$BCW_DEVCONTAINER` on the owner's answer (decision 2026-12-20).
- 2026-12-21, session bti-s3 (S3 of plan-shared-corpus): `corpus.py` counts each of bti's self-checks in
  `index.json` as one check (they were the oracle's `list -b`/`fsck -n` checks before), so the totals rise by
  the one check bti adds, the unclean row's state. `check` asks bti for the damaged rows by `--row` as well,
  since the profile `windi-subset` has none and `check --subset` checked them before. `BCW_CORPUS` now names
  the bcachefs-test-images checkout, so `scripts/verify.sh`'s image directory is `BCW_IMAGES`. CI clones the
  pin beside the checkout with `scripts/corpus-fetch.sh` (the scripts' default path), not with
  `actions/checkout`. `fuzz/seed.py` imports bti's `build`, `superblock` and `trees` from the checkout's
  `lib/`: it makes images, it judges no reader. `realdev.py` keeps its cases' format arguments, member
  counts and extent patterns (bti lists device rows only as text). SonarCloud's e10 (`trees.py`'s chmods) is
  dropped with the file. The unit tests run the real `bti` (`list`, `gen`, `mutate`, `pack`) and fake only
  what `bti build` leaves (`scripts/corpus/fakebti.py`).
- 2026-12-22, workflow set-up: this repository keeps its own machinery (`cargo xtask verify`, the scorecard, worktrees)
  where macosbcachefs has scripts and a `works.md`: it is checked, and a second record of what is proved would drift.
- 2026-12-22, workflow set-up: `scripts/env.sh` replaces an untracked file in `/var/tmp`. A worktree gets a build
  directory of its own, and the corpus is a clone at the pin, so nobody needs `BCW_CORPUS_UNPINNED` any more.
- 2026-12-22, workflow set-up: the commit hook is a shell script beside the Rust check of the same lines, because a
  hook that first compiles `xtask` would be slow and would build inside the repository without `scripts/env.sh`.
- 2026-12-22, workflow set-up: the ROADMAP's "Current focus" names the goal only; the order of work is in the backlog.
- 2026-12-22, manager: beyond the design in the decision, `scripts/manager-turn.sh` takes two limits (5-hour and weekly,
  whichever is reached first); `hold` ends with the Claude session that started it (process and start time), when the
  turn is given up and when a newer `hold` starts; a refreshing `take` by the holder is allowed; a missing or damaged state
  is an error and only `init` creates one; a release note names leftovers by the word "uncommitted" and by worktree path.
  Reason: a forgotten process must not keep a turn alive, and no turn is taken by accident.
- 2026-12-22, session manager-turn: at a limit or without a reading, `wait` reads usage every 15 minutes, not 5, and does
  not give up. Reason: each reading spends the quota it measures, and at a full window readings may fail until it opens.
- 2026-12-22, session ci-findings: `scripts/ci-findings.py` is Python, not an xtask command: the standard library has
  HTTPS and JSON, xtask would need new dependencies for both. It reads the check runs of a run's check suite, not its
  jobs: one request then also says which jobs have annotations, so a pass takes about 15 of the 60 requests an hour.
  A finding wins over "could not check" in the exit code; only annotations can be accepted, never a red job.
- 2026-12-22, session canary-red: the canary's last step reads GitHub's whole `steps` context (`toJSON(steps)`) instead
  of a list of stages. Reason: a stage added later counts by having an `id`, and `scripts/test_canary_verdict.py` fails
  when a step with `continue-on-error` has none. A stage that was not run or was cancelled fails the job too: nothing
  in the canary is skipped for a good reason.
- 2026-12-22, fuzz-checksums: the checksums are made again by a step at the start of the target, not by a libFuzzer
  custom mutator: it is a function of the input alone, so an artifact replays without the mutator, the replay mode
  shares it, and it needs no `unsafe`. A hash of the input picks the one in eight that is left as it is: a control
  byte would have changed the seed format and would almost never have been mutated.
- 2026-12-22, fuzz-checksums: the fuzz crate depends on `bcachefs-kernel` directly (already in its lock through
  `bcw`), so checksums and header offsets are upstream's own and not a further copy.
- 2026-12-22, fuzz-checksums: keys lost from a btree that can't exist are flagged as btree 63 (`BTREE_ID_NR_MAX`), the
  one bit of the superblock's 64-bit masks that no btree has. Ignoring the ID would have hidden the loss.
- 2026-12-22, fuzz-checksums: a journal entry that ends partway through an element is refused, not rounded down as C
  did: what passes validation is read as its type from there on.
- 2026-12-22, fuzz-checksums: the regression tests make their images in code (`src/wrappers/fs.rs` in the series), so
  no image is in git and they can go upstream with the fixes.
- 2026-12-22, fuzz-checksums: the checks on btree roots reuse upstream's fsck error ids. A new id is an on-disk number,
  and upstream's next one would collide with it.
- 2026-12-22, fuzz-checksums: when two roots name one node, the node's own header decides whose it is; the other btree
  has lost its root, and its pointer is dropped without freeing the node.
- 2026-12-22, session lost-data: damage that `fs/` reads past ends with exit 6 (`Class::Read`), no new code: its meaning,
  "reading metadata or data failed", fits. Read are the btrees' lost-data bits, the nodes marked `need_rewrite_error`, the
  root errors, and whether the open repaired something; never a log line. Not counted, because in `fs/` only writing, fsck
  and accounting use them: `lru`, `freespace`, `need_discard`, `backpointers`, `stripe_backpointers`, `bucket_to_stripe`,
  `accounting`, `quotas`, `logged_ops`, `deleted_inodes`, `snapshot_trees`, `subvolume_children`, `reconcile_*`, `damage`; and
  `xattrs`, which bcw never shows. `alloc` and `bucket_gens` count only with several devices: `dev_ptr_stale()` compares
  their generations, and a wrong one can pass off a stale cached copy, which lies on another device than the data. A
  btree with an unknown ID counts. Strict on purpose: a node with a wrong checksum fails the command even if
  the answer is right, because nothing vouches for it.
- 2026-12-22, session lost-data (review): a journal entry with a wrong checksum is damage (exit 6) if recovery replays it, and
  not if it doesn't. The newest one left out for its checksum gives a note and exit 0, because every power cut can
  leave that. A btree without a root is lost, unless the journal holds keys of its leaves and none of its
  inner nodes: so every btree starts. The message is two lines, so that with a command's own error stderr has three
  of ours; the superblocks are read again only once there is damage, to tell a mark of earlier loss from a new one.
- 2026-12-22, session lost-data (rescue): a file that fails halfway keeps what was read of it as `NAME.incomplete`, because
  for a rescue the start of a file can be worth something; if nothing was read, or that name cannot be made, it is removed.
  It is written under its own name and renamed on failure, not the other way round: a rename for every good file costs
  time, and on Windows a virus scanner that holds a new file makes renames fail. The price: a killed `bcw` leaves the file
  it was writing under its own name. After an error of the target disk the file is removed, not kept: the image still has it.
- 2026-12-22, session lost-data (rescue): an error of the target for one entry (name too long, no permission) is named and
  the export goes on, exit 3 at the end, also if the image is damaged. A full disk, a quota, a read-only target and a file
  that is there already end it at once: the first three meet every other file too, and the last means that the directory
  belongs to something else. A time that cannot be set does not cost the file. 100 lines name unread entries: enough to
  see a pattern, and the count is exact.
- 2026-12-22, session lost-data (rescue): of a directory that cannot be read to its end, the names read before the error are
  given and the directory is named; if the directory asked for gives no name at all, the command ends as before.
- 2026-12-22, session lost-data (review of the rescue): supersedes "written under its own name and renamed on failure" above
  for files read in more than one piece (over 1 MiB): they get their name when they are whole, because a killed `bcw`
  must not leave a part that looks like the file. Small ones are still written at once: a rename for each costs time.
  A rename that fails is tried again for a second (a virus scanner), then the file keeps the part's name and is said to
  be whole, exit 3.
- 2026-12-22, manager: one file over the output limit is left out if the image is damaged or something is unread, and the
  sum of the rest is checked; an undamaged image is refused whole. `--no-limit` is not advised for a damaged image:
  it would write the absurd size.
- 2026-12-22, session lost-data (review of the rescue): which exit code wins: the error that ended the command (2, 3, 4, 5, 6,
  7, 8), else 3 for an entry not written, else 6. The walk ends at 32,767 UTF-16 units of a path; a printed path keeps
  1024 characters, so that one name of 255 bytes is whole even if each byte is escaped (`\xHH`).
- 2026-12-22, session lost-data (summary, on the owner's decision "export saves what can be read"): the list is stderr's 100
  lines and, if there are more, the whole of it in the file, so that nobody has to join two; if `bcw-not-copied.txt` is taken it is
  `bcw-not-copied-2.txt` and so on. Skipped symlinks and special files are in it, and stay exit 0. The damage message
  comes after both counts, whichever exit code wins. `DAMAGED`'s patterns for `export` changed with the message ("unreadable: ").
- 2026-12-22, session lost-data: `LOST`'s check of a damaged dirents key allowed no line the undamaged listing lacks. That failed on
  a new build of `snapshots` (26,487 of 26,488 checks; the same with the bcw before this work): the lost key was the one that
  says `snaps/s2/.stage/d.v2` was deleted, so `fs/` showed the file of the snapshot before, exit 6 and the damage said. The
  check now takes such a line if the undamaged listing has the same entry (kind, size, time, name) in another directory.
- 2026-12-22, session lost-data (final proof): `check_journal` and `LOST`'s damaged key failed on some builds of the images, with `bcw`
  right each time. The state before a torn entry must be that of an entry the writer flushed: with any other made to look
  flushed, `fs/` leaves out what the btrees got later while the journal no longer has it, and files are lost (exit 6). So the
  check uses the last two real flushes, and builds `unclean` again when its journal lacks them (1 of 60 builds) or has a killed
  writer's gap; that is decided from the image, before any reader is asked. A damaged key that another set of the node holds
  too changes no answer; the check wants exit 6 for it all the same, and goes on to the next set until a loss does change it.
- 2026-12-22, session lost-data (second review of the summary): adds to "the list is stderr's 100 lines" above. What was not
  read or not written comes before what was skipped, in the summary, in the list and in the use of the 16 MiB: 150 skipped
  symlinks had hidden two damaged files. The summary no longer says "all are listed": it says how many are, and an
  export that stopped names the path in summary and list. The list's name is one no entry of the image has in that
  directory, also none that could not be read: else the list passes for that file.
- 2026-12-22, session lost-data (second review): invisible and direction-changing format characters are escaped in `escape()`
  itself, so in `list` too, where a person is as easily deceived as in a message. What reads `list` back (`corpus.py`,
  `scripts/real/`, `bcw cat`) undoes `\xHH`, so the names it gets are the same bytes; no golden and no corpus tree has
  such a name. The price: an emoji joined with U+200D, and Persian names with U+200C, show `\xHH` in the middle.
- 2026-12-22, session lost-data (second review), the corpus checks: supersedes "the same entry in another directory" of
  `LOST`'s check above, which let a file in a wrong directory pass: it must be at the same path inside another subvolume.
  The state before a torn journal entry is known from the entry: its keys are unpacked and name what was made, so
  `damage.left_out()` reads them, and no reader or oracle is asked. Which of the older entries may differ is a count, not
  a list of names, as the dirents of older inodes may be in packed btree nodes only.
- 2026-12-23, manager: `bcw cat` still prints a damaged file up to the bad place and ends with an error: the strict rule is about files that get
  a name on the user's disk.
- 2026-12-22, session rescue (on the owner's decision "damaged files are copied only on request"; [plan](plan-rescue.md)): a file of
  which nothing can be read leaves no file with `--rescue` either, as one of zeroes helps nobody; its bytes count as missing.
  A part keeps the file's date. Where no `NAME.incomplete` can be made (a name of 255 bytes), nothing is kept and that is
  said: never the real name. The same goes for an image's own `NAME.incomplete`, damaged or left out: a part takes another
  name. The hint without a flag asks for another, empty folder, as an export ends at the first file that is there.
  A small file is read before it is made, so a damaged one never exists under its own name.
- 2026-12-22, session rescue: `cat` still prints what it reads of a damaged file up to the bad place and ends with exit 6; the
  decision is about `export`.
- 2026-12-22, session rescue: a file whose extents do not add up to its inode's `bi_sectors` is treated as damaged only when
  the image itself is known to be damaged. On another image the count proves nothing (`fsck` has a repair of its own for
  it), and refusing whole files for it would be worse. The price: a file with a harmless wrong count on a damaged image is
  called damaged; `--rescue` still copies all of it.
- 2026-12-23, session rescue (review, and the owner's wording of the end of an export): supersedes the entries of 2026-12-22 on the
  summary. The end has numbers, no names; `bcw-skipped.txt` is written whenever something was lost. Folders that cannot be read in full and
  what the target refused have lines of their own, as neither is a damaged file. "Some files may be damaged." stands where none was skipped.
  The bytes missing over all files are no longer summed: each file's are in the list. A part is named without its folder.
- 2026-12-23, session rescue: a file whose extents are in doubt keeps everything that was read, as `NAME.incomplete`; only a file of which no
  byte could be read is skipped by `--rescue`. A doubt says "up to", and that what was read may be wrong or at a wrong place.
- 2026-12-23, session rescue: an extent marked as never written but with a checksum or compressed counts as damage: only fallocate
  makes such extents, and never with a checksum. Used, as the count, only on an image known to be damaged.
- 2026-12-23, session rescue (owner: a file under its own name must be trustworthy): the nodes are looked at for each file, not collected as
  they are met: one that left the cache is read again, and none read later can make an earlier file wrong unnoticed. What cannot be tied
  to files (a damaged `snapshots` node, a replayed journal entry with a wrong checksum, a lost root, a repair at the open) leaves none
  verified. The names in a directory are looked at as a whole. A directory's own damaged inode does not: a file found through it is
  right. The superblock's mark of an earlier loss alone does not either, or no such image would give a file until its repair.
  Supersedes "Some files may be damaged." above: the end no longer says that.
- 2026-12-23, session rescue: a file is written as `NAME.incomplete` first and gets `.unverified` into its name when all of it is there, so
  that a killed export leaves no part under the better name. If no such name is free it stays `NAME.incomplete`, which is said.
- 2026-12-23, session rescue (owner: `--rescue` saves only what a normal export skips, `--all` adds the good files): it makes only the
  directories it needs, and does not mention symlinks and special files, as the export before did. A large file is read once to know whether
  it is good, unless the index says it already. The output limit still counts all files, as nobody knows before which are saved.
- 2026-12-23, session rescue-fix (second review): what kind a file is stands in its inode and in its directory. If both say symlink or
  special file it is reported as on a healthy image, whatever is damaged around it; else as a file that is damaged or cannot be verified.
- 2026-12-23, session rescue-fix (second review): a file past the output limit is a kind of its own in the list and at the end, exit 6 as the image
  is damaged. Whether it is damaged too is not said, as its size may be wrong. The hint names `--no-limit` also on a damaged image, after "if the
  size looks right". Supersedes "The output limit still counts all files" above: with `--rescue` alone each file to be saved is checked
  against what is left of the limit, and the others are looked at without reading their holes.
- 2026-12-23, session rescue-fix (second review): a name that is too long with `.incomplete` or `.unverified` is cut before its ending, to 255 UTF-16 units
  on Windows and 255 bytes elsewhere, whatever the target could take; an ending of more than 32 counts as part of the name then. The list has the
  whole name before the new one. Supersedes "a name of 255 bytes: nothing is kept" above, which now holds only where the target refuses the shorter name too.
- 2026-12-24, manager: on Windows a stack trace is empty (`save_tsk` returns 0) instead of a loud stub: `fs/` prints one in its message about a damaged
  btree node, so the stub was a panic on a damaged image (AGENTS rule 1.4). Binding `RtlCaptureStackBackTrace` would add unsafe code for addresses nobody can read.
- 2026-12-24, session general-docs: what is only about our computer, accounts and managers left this repository for `../bcachefs-shared/windows-setup/`
  (owner, 2026-12-24): the way the manager works, the set-up of the NVMe drive, cloud jobs, session timings, `manager-turn.sh` with its tests. `manager.md` stays,
  short: delegating, checking, merging. The ROADMAP's "Measured sessions" heading is gone, which supersedes the choice of 2026-12-19: nothing links to it.
- 2026-12-24, session sb-repair: both causes are in patch 0005, under its old title, not in a new patch after it: they are one walk in one function, and a new
  patch would renumber 0006 to 0024 in every document that names them.
- 2026-12-24, session sb-repair: `bcw` exits 0 when the open repaired the superblock, with the engine's message on stderr, as for its other notes on a superblock
  it can read (`future-minor-ok`). Exit 6 says that files may be missing or wrong, and here none can be.
- 2026-12-24, session old-inode: `bcw` looks up every inode itself (`Image::inode()`) instead of through `inode::find_by_inum()`, on clean images too: so every row
  tests the one way there is. A test refuses the other lookups in `crates/bcw/src`.
- 2026-12-24, session old-inode: `corpus.py` makes the image of the part `unplugged` from a killed `bc-fixture`, and takes back what the writer wrote of the
  inodes since. Reason: whether a killed writer has written them is chance, and then the test would prove nothing; so it failed in 9 of 9 images with the old `bcw`.
- 2026-12-24, session old-inode: `corpus.py hostile` gets the state before a torn write by asking the same `bcw.exe` about a copy with the newest flushed entry's checksum
  broken, not from the bytes of the journal. Reason: only so can every file and date be compared; that this state itself is right is `check_journal()`'s to prove.
- 2026-12-25, session lost-key: `LOST`'s damaged subvolume key takes a line whose path is upstream's note `(ERROR: disconnected at INODE.SNAPSHOT)`, if ID, flags and
  parents are the undamaged line's and names after the note are the end of its path. Reason: a lost newest key brings back the one before, whose snapshot lacks
  what was made since; exit 6 and the damage said are wanted as before. Not chosen: to go on to the next set, which would leave this answer unjudged.
