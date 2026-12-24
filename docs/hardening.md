# Hostile images

> **Last reviewed:** 2026-12-20 · **Last updated:** 2026-12-24 · **Change:** minor (a repaired superblock; details of findings in the engine are kept outside until they are reported; panics only Windows has; an export's checks of a damaged file; `list` and `export` go on past what cannot be read; damage that `fs/` reads past ends with an error; the hostile run compares answers; a damaged btree root is an error or a recorded loss; a pointer to another btree node no longer loops for ever; fuzzing per target in CI) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15)

An image from the internet, a failing USB stick and a deliberately corrupted file are all
untrusted input to a program that reads them as a filesystem. Parser
safety is broader than "does not crash". A reader must also bound memory, CPU time, recursion,
output expansion and the number of objects it creates.

Upstream's `fs/` is written for a kernel where a damaged filesystem is something fsck repairs, and
the userspace build is built with `panic = "abort"` (`bcachefs-tools/Cargo.toml`), so a panic ends
the process. Both facts make this a safety property to establish with tests, not to assume.

**Status (2026-12-06):** the hostile corpus, the refusal rows, the review below and the fuzz targets
exist; what each proves is in the scorecard rows SAFE-1…SAFE-7 ([scorecard.md](scorecard.md)), and
what is still open in [G7](gaps.md#g7-hostile-images).

## Review checklist

For every count, offset, size or length read from an image:

1. Parse into a type that represents the on-disk field without truncation.
2. Validate semantic limits before allocating.
3. Use `checked_add`, `checked_mul`, or a deliberately safe saturating comparison.
4. Verify a range lies inside the device or buffer before slicing.
5. Charge decoded bytes, objects and recursion depth against a budget.
6. Return a specific error; never panic and never loop forever.
7. Test zero, maximum, maximum plus one, truncation and inconsistent declarations.

Applied to bcachefs these are, at least: superblock field sizes and section counts; bkey size and
format fields; btree node sizes and key counts; journal entry lengths; extent pointer counts;
compressed and uncompressed sizes (a decompression ratio cap, and the output bound known before the
call); directory depth and snapshot ancestor chains (skiplists and parent loops); device counts and
member indexes; xattr and symlink lengths.

## Review of 2026-12-06 (SAFE-3)

What was read, against the checklist above, and what it found. Upstream's own parsers (`fs/`) are not
reviewed here: they are exercised by the hostile corpus and the fuzz targets, and fixes go upstream.

| Where | Input-sized value | Bound | Result |
|---|---|---|---|
| `crates/bcw/src/engine.rs` `read_aligned` | read length | at most 1 MiB per call (`MAX_IO`), rounded up to the block size; the block size comes from the superblock, which upstream validates before anything is read | ok |
| `crates/bcw/src/unlock.rs` `check_kdf` (2026-12-13) | scrypt's N, r and p, from the superblock | 1 GiB of memory, 32 times the work upstream's `format` asks for; more is refused before a key is derived (upstream's `derive_passphrase()` would abort on the allocation), row `scrypt-huge` | ok |
| `engine.rs` `readlink` | a symlink inode's `bi_size` | was read whole into memory: a hostile inode claiming 2^63 bytes looped reading zeroes into a growing buffer. Now refused above 4096 bytes (Linux's `PATH_MAX`), `Class::Read`, unit test `a_symlink_longer_than_any_target_is_refused` | **fixed** |
| `engine.rs` `readdir` | names per directory | one `Vec` per directory, bounded by the dirents the image holds | ok (bounded by the image) |
| `crates/bcw/src/walk.rs` `walk` | directory depth and cycles | iterative (no recursion); a directory reached twice is a damaged image, an error, and not entered again | ok |
| `lib.rs` `cat`, `export.rs` `export` | a file's `bi_size`, the sum over an export | streamed 1 MiB at a time, never held whole. An output limit (default 64 GiB, holes counted; `--max-output BYTES`, `--no-limit`) is checked before anything is written: `cat` against the file's size, `export` against the sum of every file's, so a damaged inode claiming exabytes exits 8 (`Class::TooBig`) with nothing written. `export` writes zero blocks sparse (`bcw_core::sparse`; sparse on Linux, allocated on Windows until FSCTL_SET_SPARSE is reachable without `unsafe` in our crates). Tests: `sparse` and `cli::tests::output_limits` (bcw-core), `within_limit` (bcw), the corpus `output-limit` check (Wine and Linux) | **fixed** (2026-12-06) |
| `os/windows_user/compress.rs` lz4 | match length, offset, literal run | output never past the caller's buffer (`min(out.len())`), every length `checked_add`, offset 0 or before the start refused, each loop step consumes input; tests `hostile_streams_fail_cleanly` (1500 bit flips per codec, truncations) | ok |
| `compress.rs` zlib (miniz_oxide) | output size | non-wrapping output buffer of the caller's size; a stream that would write more ends as an error, not a reallocation | ok |
| `compress.rs` zstd (ruzstd) | window size | `set_max_window_size(8 MiB)`; test `zstd_refuses_a_huge_window` (a 2 GiB window) | ok |
| upstream `bio_uncompress` (`fs/data/compress.rs:371` at 11c35f7) | decompression ratio | an extent's compressed and uncompressed sizes are refused above `encoded_extent_max` before any codec runs, and the codec's output buffer is that size: the ratio is bounded by construction | ok (upstream) |
| `compress.rs` codecs | input copies | each copies its input out of the volatile buffer once: at most the extent's compressed size, itself bounded as above | ok |

## Review of 2026-12-20: damaged subvolumes

W6 S3 (plan `w6-snapshots`): our code that meets subvolumes, against the checklist, on images that
`bcw-fixture --damage` breaks on purpose (the corpus `DAMAGED` rows, copies of the `snapshots` row;
each command's exit code and message checked under Wine and on Linux, image unchanged).

| Where | Input-sized value | Bound | Result |
|---|---|---|---|
| `crates/bcw/src/walk.rs` `walk` | a directory `fs/` cannot read (a subvolume dirent to a missing subvolume, row `dangling-subvol`; a deleted subvolume key, row `drop-subvol`) | exit 6, no hang, nothing exported (since 2026-12-22 the rest is, [below](#review-of-2026-12-22-going-on-past-damage)); but the message ("reading a directory: ENOENT_bkey_type_mismatch") did not say which directory. It now names it ("/keep: reading a directory: ..."); the two rows failed before the fix | **fixed** |
| `walk.rs` `walk` | a subvolume dirent back to subvolume 1 (row `subvol-loop`) | a directory reached twice is an error (exit 6); `list` of the directory and `cat` through the loop still read | ok |
| `crates/bcw/src/engine.rs` `subvolumes` | subvolume keys, each root's path | one line per key the image holds; an ID above `u32::MAX` is refused; the path is upstream's `namei::inum_to_path()`, which stops at a loop or a broken backpointer with a note in the path, not an error. Run on every hostile variant | ok |
| upstream `dirent::readdir` | a DT_SUBVOL dirent whose subvolume is missing | the directory ends there; the names after it are still reached by path. Upstream behaviour, recorded in [G7](gaps.md#g7-hostile-images), not patched | open (upstream) |

## Review of 2026-12-22: going on past damage

`list` and `export` no longer end at the first entry that cannot be read ([G5](gaps.md#g5-image-reader)). What keeps
a hostile image from using that:

| Where | Input-sized value | Bound | Result |
|---|---|---|---|
| `walk.rs` `walk` | entries that fail | each dirent is looked at once and each directory entered once, whether it fails or not: the work is bounded by the image, as for an undamaged one | ok |
| `report.rs` `Report` | lines on stderr | `bcw`'s own that name an unread entry: 100, an unwritten one: 100, one of a kind not supported: 100, then one that says so; the count goes on. A path in them is cut in the middle to 1024 characters. **Not bounded:** the log of `fs/`, a line or more for each failure (100,000 dirents without an inode: 14.2 MB, all but some 200 lines of it the engine's), and `export`'s line for each time out of the host's range. Both are bounded by the entries the image holds | partly |
| `report.rs` `Kept` | what an export's list names | 16 MiB kept in memory, which is also the most `bcw-skipped.txt` gets; past it entries are counted, and the list says so. Symlinks and special files give way to what could not be read or written, so any number of them hides no damaged file. The list takes no name an entry of the image has there, and overwrites no file; one that cannot be written is said | ok |
| `names.rs` `escape` | characters that show nothing or reverse the text after them (U+202E: `exe.pdf` for `fdp.exe`) | written as `\xHH` wherever `bcw` prints a name, `list` included; `cat` and `export` take that form back, and the name on the disk stays the image's. Visible look-alikes are not escaped | ok |
| `names.rs` `escape_host` | control characters in host paths | an exported name may hold U+007F to U+009F, which a terminal can take as a command: escaped in every path `bcw` prints, as in the image's own. The log of `fs/` is not ours and not filtered | ok |
| `walk.rs` `walk` | path length | a directory whose path is over 32,767 UTF-16 units, Windows' limit, is not entered and named as not read: the memory for nested ones is not the square of any depth | ok |
| `export.rs` `export` | names, total size | both checked over all that was found before anything is written: a name Windows cannot hold exits 7, a sum over the output limit 8, with nothing written. Of a damaged image a single file over the limit is left out and named first | ok |
| `export.rs` `part_file` | the name of a file read in part | `.incomplete`, or for one that cannot be verified `.unverified` before the last ending, then `-2` to `-100`; if that is longer than 255 (UTF-16 units on Windows, else bytes) the name is cut before its ending; never one a file on the disk has or an entry of the image, exported or not; an entry in a directory that could not be read to its end is not known. Without a name nothing is kept | ok |
| `doubt.rs` `Extents` | the extents of each exported file, once more: their sum, those past its end, those with a checksum that are marked as never written | one walk over keys of that file alone; saturating sums; an answer is used only on an image that is damaged anyway | ok |
| `export.rs` `in_pieces` | the size a damaged file claims | a file of which nothing was read gets no length; one that has no room is skipped, as its size may be the damage, and the export goes on. A wrong size that nothing else shows still ends it with a full disk | partly |
| `origin.rs` `damaged` | the btree nodes behind each exported file | each node on the way to the file's own keys, held while it is looked at, at most 4 levels; for a large file as many leaves as its extents fill. A node that cannot be read counts as damaged | ok |
| `rescue.rs` `salvage` | bad places in one file (`export --rescue`) | a piece of 1 MiB that fails is read again in parts, cut where its extents end: one read for each extent, or for each block of data without a checksum. Halving it instead read good data between many bad places up to eight times. Where the extents cannot be read either, a piece is read in 16 steps, and after 4 such pieces in a row without data in one read each. A file over the output limit is left out as without the flag | ok |
| `export.rs` `to_rescue` | the size of a file that `--rescue` alone looks at to see whether it is good | good files do not count towards the output limit, so their size bounds nothing: only pieces with data are read, never holes. The disk written to gets no more than the limit. The time grows with the data the image's extents name, which shared extents can name many times | ok |

## Fuzz targets (SAFE-4)

`fuzz/` (outside the workspaces): five targets, each overlaying its input on one
on-disk structure of a seed image and reading the whole image through bcw (`list -R`, `export`):
`superblock` (the primary superblock; the harness makes its crc32c again so mutations reach
`validate()` instead of all failing the checksum and falling back to a backup copy), `btree_node`
(the inodes btree's root node), `extent` (the extents btree's root node), `dirent` (the dirents
btree's root node) and `journal` (the journal bucket that is replayed of an image killed mid-format). Seeds: `fuzz/seed.py ORACLE`.

The harness makes the checksums inside a `btree_node` or `journal` region again after the mutation: each
bset's, each journal entry's, of every type that needs no key (`fuzz/src/lib.rs`). One input in eight, chosen
by a hash of its bytes, keeps the checksums the mutation left, so that path stays fuzzed too and an artifact
replays as it was found. `extent` and `dirent` regions are btree nodes as well and are not repaired yet. The
replay mode prints how many inputs `fs/` found a wrong checksum in, and leaves the input it was reading as
`input` beside its copy of the image. Seeded mutations without a checksum error (2026-12-22):

| Target | Mutations | Without the repair | With it |
|---|---:|---:|---:|
| `btree_node` | 400 | 105 | 355 |
| `journal` | 150 | 18 | 130 |

A wrong checksum does not always end the reading: a btree node with no other copy is parsed all the same
(`NodeValidate::err` in `fs/btree/validate.rs`), and if no journal entry with a flush is left, `fs/` uses the
newest entry (`fs/init/recovery.rs`): unverified until patch 0009, which validates it.

Until 2026-12-22 the `journal` target never touched the journal. `show-super` prints a bucket range with an
exclusive end; `seed.py` took the end for the last bucket and picked the btree node behind the journal. The
region is now the bucket of the newest entry with a flush, the one that is replayed.

```sh
python3 -I fuzz/seed.py /var/tmp/bcw/oracle-target/release/bcachefs     # prints BCW_FUZZ_SEEDS=<dir>
export BCW_FUZZ_SEEDS=<dir>                                              # the targets read the seeds there
cd fuzz && cargo fuzz run --sanitizer none --features libfuzzer superblock -- -max_total_time=60
cd fuzz && cargo run --release --bin superblock -- 100                    # without libFuzzer: 100 seeded mutations
```

cargo-fuzz 0.13.2 builds them on stable Rust 1.100 with `--sanitizer none` (no AddressSanitizer: that
needs nightly). `.github/workflows/fuzz.yml` (SAFE-7) runs daily and on demand, a job per target: `journal` and
`btree_node` 30 minutes each, `extent` and `dirent` 10, `superblock` 5. `scripts/fuzz.sh` does it, there and by hand:
it goes on after a finding, names each finding's panic, shrinks the corpus with `-merge=1`, and fails if there was
any finding, or if a process was killed and left no input (libFuzzer only counts that; seen by killing one). The corpus and the seed images it belongs to are kept from day to day. An input is a region of its own
seed image, and `seed.py` makes other images each time, so an input is replayed with the images it was found with:
the upload `fuzz-<target>` holds both ([how](development.md#fuzzing)).

First run (2026-12-06, this box, 61 s per target, no finding; evidence of that run only): superblock
381 inputs, btree_node 363, journal 137, extent 363, dirent 360; about 6 inputs a second, as every
input opens the whole filesystem. The replay mode ran 40 seeded mutations per target, all clean.

Second run (2026-12-22, the same box, 25 to 28 min per target, the harness as above, cargo-fuzz's default build: release
with overflow checks and debug assertions): `btree_node` 6942 inputs, no finding; `journal` 4257 inputs, three findings, all from
damaged journal entries. They are fixed by patches 0007 to 0009, and one from the hostile corpus by 0006. The tests are in the
series: `fs/sb/members.rs` for 0006, and `src/wrappers/fs.rs` for the others, which open images they make and damage.
`port-tests.sh native` runs both.

Third run (2026-12-22, the same box, with the four fixes, both targets at once, 20 min each, starting from the
second run's corpus): `journal` 1330 inputs, 581 of them that corpus; `btree_node` 2898, 601 of them that
corpus. No finding. The three inputs above no longer panic.

Fourth run (2026-12-23, a cloud computer with 4 cores, at 6ba3432, 9 runs, 85 minutes together): 70,953 inputs over the five targets, no crash, time-out or
lack of memory. The number is from its session's report; the run was not repeated here.

A review of 0006 to 0009 the same day fuzzed on and damaged the entries of btree roots by hand. What it found is fixed by patches
0010 to 0012: such a root is now a recorded loss, and `bcw` ends with an error. **Not caught:** some damage to a root's entry that no
other journal entry repeats; that btree looks as if it never had a root.

Fourth run (2026-12-22, the same box, with patches 0006 to 0012): `journal`, 30 min, 5344 inputs, one finding, a timeout
and no panic: a damaged inode claims 4.4 GB of holes, and `export` wrote their zeroes for 37 s, as its limit of 64 GiB
allows. The harness now exports 256 MiB at most, so an export above that is refused before anything is written, and
what it would have read is not fuzzed.

Fifth run (the same day and box, the same patches, the lower limit, both targets at once, 15 min each, on from the
corpus of the runs before): `journal` 2602 inputs, `btree_node` 3582, no finding. The inputs saved from the runs and
the review above, all of `journal`, were replayed one by one: each ends cleanly, within a second. `extent`, `dirent` and
`superblock` have no recorded fuzz run since the first.

## A pointer to another node (2026-12-22)

A damaged pointer inside a btree can name a node that belongs somewhere else. Since patch 0013 such a pointer is an error
(`btree_need_topology_repair`), and the read ends. Its tests are in `src/wrappers/fs.rs`; no healthy filesystem was refused.

## A superblock the open repairs (2026-12-24)

`fs/` drops a partial entry at the end of a superblock section when it reads one, and says so. With the first version of patch
0005 the superblock was then refused all the same, and `bcw` ended with exit 4; now it is checked at its new length and read.
`bcw` exits 0: the superblock is repaired in memory, a partial entry holds nothing `fs/` could use, and no file is touched by
it. That is what it does for the engine's other notes on a superblock it can read, such as a newer minor version or a copy
that could not be read. The message is on stderr. A section that says it is empty or longer than the superblock is still an
error, exit 4. Tests: two in `fs/sb/io.rs`, and `corpus.py check`'s part `repaired-super`: `show-super`, `list -R` and `export`
give what they give of the undamaged image.

## Panics only Windows has (2026-12-24)

`fs/` prints a stack trace in some of its messages about a damaged filesystem. `save_tsk()` of `os/windows_user` was an
`unimplemented!()`, so such an image ended `bcw.exe` with exit 9 where the Linux build ends with exit 6. The corpus row
`above-leaves` found it, with a damaged key above the leaves of `inodes` and of `dirents`: a walk down that btree finds
no child for its position, and `node_gap_err()` (`fs/btree/traverse.rs`) says so with a trace. Now no frames are saved
and the message ends without a trace, as it does for a thread that is gone on Linux. The other callers print or keep
what was saved and cope with nothing. Test: `os::stacktrace::tests`, under Wine.

The other panics in `os/windows_user`, tests aside, and why a damaged image does not reach them (read on 2026-12-24;
`crates/bcw` has none):

| Where | What | Why not |
|---|---|---|
| `compress.rs`, five functions | lz4, zlib and zstd compression | called only by `attempt_compress()`, for `write_extent()`. A read starts a write only to promote or to heal itself, and `InFlight::tryget()` refuses both on a filesystem that is not read-write; `bcw` opens read-only, without changes |
| `sys.rs`, `sysinfo()` | `GlobalMemoryStatusEx()` failed | the computer's answer, not the image's |
| `urcu.rs`, `queue()` | the thread for RCU callbacks does not start | once in a process, whatever the image |

## What we do and do not change

`fs/` is upstream's, so **fixes for upstream code go upstream**, as small separate patches with a
regression image, never as drive-by edits in our branch (AGENTS.md §1.2). Our own code (front end,
backend, name mapping) is held to the checklist and to the lint set in the workspace `Cargo.toml`.

## Tests

- **Hostile corpus.** Truncated, bit-flipped, oversized-count and future-version variants of the
  normal corpus images ([test-images](contracts/test-images.md)). Every one must end in a clean
  error, within a time and memory limit, with one of bcw's exit codes and no panic (SAFE-2). An exit 0
  must come with the undamaged image's answer; another is a wrong answer, counted apart from crashes and hangs.
- **Damaged btrees.** `corpus.py check` damages one btree of a copy of the `snapshots` image at a time: a loss that can
  change the answer must end with exit 6 and name the btree, one that cannot must stay exit 0
  ([G7](gaps.md#g7-hostile-images)). It also damages the entries of a journal of which several are replayed, and reads
  filesystems whose format was killed before their btrees were written: those are not damaged, exit 0.
- **Rescue.** `corpus.py check` exports copies of `snapshots` with one file's data damaged, one inode missing and the row's
  24 bit flips, and one of `v1.40-plain` with a large file damaged past its first MiB: each file must be the undamaged
  image's or be named as unread, unless the image is said to be damaged; a part has a name of its own.
- **Regression rule.** A crash fix ships with the minimized image that crashed, plus provenance
  (which commit, what mutation, no personal data), added to the hostile corpus.
- **Fuzz targets** (SAFE-4): superblock parse, btree node read, journal entry parse, extent and
  dirent decode, each as its own `cargo-fuzz` crate outside the main workspace (stable Rust; an
  AddressSanitizer run would need nightly). A time-limited run with no findings is evidence of that run only, not proof the
  parser is secure. Fuzzing runs daily (`fuzz.yml`).
- **Limits.** The front end sets maximum values for open handles, directory entries returned per
  call, path length and read size, and tests the boundaries.
