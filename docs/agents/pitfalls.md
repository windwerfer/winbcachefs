# Pitfalls

What broke, or will if nobody knows. Short entries: what, why, what to do. What CI skips and why is in
[gaps G17](../gaps.md#g17-known-ci-exceptions); how Wine ends a process is in [wine-exit](wine-exit.md).

## Builds and gates

- **`scripts/verify.sh 1` runs for well over an hour** (1 h 39 min on 2026-12-21). A foreground command of an
  agent's shell ends after 10 minutes, so start it in the background, output to a log file with the exit code
  written at its end, and read only that end.
- **`cargo xtask verify` takes 4 to 10 minutes,** nearly all of it the real-Windows kit's harness under Wine; the first
  run in a new worktree also builds everything. Run it in the background beside `cargo xtask ci`. `BCW_SKIP_KIT=1`
  skips the harness for a quick look, never for the run before a commit.
- **Build output, images and scratch files go to `/var/tmp/NAME`,** not to `/tmp`: a build takes several GB, `/tmp` is often in memory
  or on a small disk, and the worktree, its build and its leftovers can then be deleted together.
- **One heavy job at a time, at the lowest priority** ([decision](decisions.md), 2026-12-22): somebody may be working on the same
  computer. `scripts/heavy.sh COMMAND` takes the lock that all worktrees share; `cargo` does so by itself once `env.sh` is
  loaded. It is also what keeps two Wine gates apart: every checkout shares one `WINEPREFIX`, and `scripts/corpus/corpus.py`
  ends with `wineserver -k`, which kills the Wine programs of any other run. Waiting counts against the 10 minutes of a
  foreground command, so start heavy jobs in the background. Never call plain `flock` on that lock around `cargo` in a
  loaded shell: it would wait for itself.
- **A test that fails only because of a timeout** may just have run at low priority. Report it to the owner; do not weaken it.
- **Two checkouts must not share a `CARGO_TARGET_DIR`:** the `xtask` binary remembers the checkout it was built in
  and then checks the wrong one. `scripts/env.sh` gives each worktree its own.
- **A new worktree has no `bcachefs-tools/`** (git-ignored), and `cargo xtask verify` then fails in the kit's harness
  with "failed to load manifest for dependency `bcachefs-kernel`". Run `scripts/apply-patches.sh` there once.
- **The corpus is used at the `CORPUS` pin,** not as `../bcachefs-test-images` happens to be. `scripts/env.sh`
  keeps a clone at the pin. `BCW_CORPUS_UNPINNED=1` is only for trying a new corpus commit before moving the pin.
- **CI fetches the pin from GitHub.** `main` goes red if `CORPUS` names a commit of `bcachefs-test-images` that is
  not pushed (it did on 2026-12-22). Push that repository first.

## Reading images

- **A locked image without a passphrase asks on the inherited stdin,** `show-super` too, and looks like a hang.
  Always give the engine a pipe or a file as stdin.
- **Images are not byte-identical between builds** (times, UUIDs, allocation). Compare manifests, never images.
- **Which keys lie together in a set of a btree node differs from build to build too,** so a check that damages one key can fail
  on 1 or 2 of 100 builds with `bcw` right each time (2026-12-22, 2026-12-25). A lost key can bring back the state before
  it, not only remove something. Try such a check on some hundred builds, and on every set of the node (`damage.break_keys`).

## Windows

- **Wine and the VM prove nothing about alpha** ([decision](decisions.md), 2026-12-16): a row stays `partly` until
  it ran on a real PC.
- **Windows offers to format or initialise a bcachefs disk.** That erases it: say no.
- **PowerShell for a real Windows PC** is a readable `.ps1` file with every step explained, never `-EncodedCommand`.
- **A `bcw.exe` built on Windows is not the one we build here:** its source file names (`file!()`, `Location`) have `\` between
  their parts, so a text that holds one differs. Only CI's Windows jobs build there; Wine and the VM run ours. To get such a
  `bcw.exe` on Linux, give rustc `--remap-path-prefix=FS/btree/iter.rs=FS/btree\iter.rs` for each source file, FS being the
  absolute path of `bcachefs-tools/fs`, as `cargo` passes it; in `crates/bcw` the names start at `src/`.
- **Wine 10.0 (Debian) dies at the start when `TMPDIR` is set,** to anything, even `/tmp` or nothing: `free(): invalid
  pointer` or `double free or corruption`, exit 134, for `wine cmd /c ver` as for `bcw.exe`, in a new prefix too
  (2026-12-24). It is Wine, not `bcw`. Run Wine without it (`env -u TMPDIR`); `TEMP` and `TMP` do no harm.

## Real devices

- **`realdev.sh prepare-nvme` does not notice every mounted partition.** It looks for the partition's device number in
  `/proc/self/mountinfo`, where btrfs shows another one. It erases all four test partitions: never keep the only copy of
  something on that drive.
- **`realdev.sh run` without `--on` means the first test drive** (`/dev/bcachefs-testN`). Where only the NVMe drive is plugged in, it fails:
  name the partitions with `--on`.
