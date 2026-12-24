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
- **One heavy job at a time, at the lowest priority** ([decision](decisions.md), 2026-12-22): the owner works on the same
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
  not pushed (it did on 2026-12-22). The owner pushes that repository first.

## Reading images

- **A locked image without a passphrase asks on the inherited stdin,** `show-super` too, and looks like a hang.
  Always give the engine a pipe or a file as stdin.
- **Images are not byte-identical between builds** (times, UUIDs, allocation). Compare manifests, never images.

## Windows

- **Wine and the VM prove nothing about alpha** ([decision](decisions.md), 2026-12-16): a row stays `partly` until
  it ran on the owner's real PC.
- **Windows offers to format or initialise a bcachefs disk.** That erases it: say no.
- **PowerShell for the owner's PC** is a readable `.ps1` file with every step explained, never `-EncodedCommand`.

- **Wine 10.0 (Debian) dies at the start when `TMPDIR` is set,** to anything, even `/tmp` or nothing: `free(): invalid
  pointer` or `double free or corruption`, exit 134, for `wine cmd /c ver` as for `bcw.exe`, in a new prefix too
  (2026-12-24). It is Wine, not `bcw`. Run Wine without it (`env -u TMPDIR`); `TEMP` and `TMP` do no harm.

## This machine

- **Heavy writing belongs on that SSD, not on the internal drive** (owner, 2026-12-24): builds, images and scratch files go to `/var/tmp/NAME`. `/tmp` itself
  stays on the internal drive: on 2026-12-23 the SSD dropped out, and what was in `/tmp` was all that went on working.
- **The test SSD holds `/var/tmp` and `/vm`** (since 2026-12-22: partitions 1-4 are the test partitions `nvme1` to
  `nvme4`, 12 GB each; partition 5 is the rest). Unplugging it takes every project's build output and the VMs
  away. It goes to a Windows PC only with the container stopped, and only when the owner decides so.
- **`realdev.sh prepare-nvme` does not notice that the SSD is in use.** It looks for the partition's device number in
  `/proc/self/mountinfo`, where btrfs shows another one. It only formats partitions 1-4, but it erases all four:
  never keep the only copy of something there.
- **The SD card is retired.** `testdrive.sh path` without `nvme`, and `realdev.sh run` without `--on`, look for it
  and fail. The recorded results in `scorecard/realdev-results.toml` are the card's.
- **The shell is zsh:** `$var` is not split into words and an unmatched `*` is an error. Quote globs.
- **`tmp/` is an ignored leftover** the owner wants kept. Do not read it for facts, do not delete it.
