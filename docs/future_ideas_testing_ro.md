# Future ideas: read-only testing and the shared corpus

Notes from the 2026-12-21 testing discussion, read-only part. Ideas, not commitments. The rules are in
[test-images](contracts/test-images.md) and [hardening](hardening.md), the state in
[scorecard](scorecard.md). Write and repair testing is in
[future_ideas_testing_rw.md](future_ideas_testing_rw.md) (not planned).

## Why read-only testing is the baseline

- Reads do not mutate, so a reader that refuses to write cannot corrupt data. What remains to test is
  that it reads the right thing and fails cleanly.
- The engine (`fs/`) is the same on Linux and here, so the Linux build is the strongest oracle. A
  seeded generator is the second: it catches a bug that both builds share.
- The corpus, the manifests and the Wine and real-Windows runs already work this way.

## What we test, and with what

- **Differential:** `bcw.exe` (Wine or real Windows) against the generator's manifest and against
  Linux (native `bcw`, the oracle's `show-super`) on every image. Compare semantics (tree, contents,
  modes, normalized times), never image bytes.
- **Corpus coverage:** format versions, lz4/gzip/zstd, encryption, multi-device, erasure coding
  (devices), unclean images, big directories, casefolding, snapshots and subvolumes.
- **Hostile and refusal rows:** future version, unknown feature bit, corrupt and truncated images. Each
  is refused or read with a clean exit code, never a panic or hang, and the image is unchanged.
- **Windows specifics:**
  - Raw paths: `\\.\PhysicalDriveN` and `\\.\HarddiskNPartitionM` are **opened read-only**, not
    refused (patch 0018; W13, real PC 2026-12-16).
  - Names Windows cannot hold (reserved DOS names such as `CON`, `nul.txt`, `com1`, and
    `<>:"|?*`, trailing dot or space) are listed and readable by `cat`. `export` refuses them (exit 7)
    and writes nothing (`names` row).
  - Passphrase prompting at a console; share modes once a mount exists.
- **Fuzzing** of the reader (`fuzz/`), seeded from the corpus.
- **Real devices:** whitelisted test partitions only, with the kernel write counter and the
  first/last GiB hashed before and after (SAFE-1).

## Pitfalls

- Even for reads, compare normalized listings. Times made at open (`lost+found` on an empty old
  image) and unclean images are judged against the Linux build, not the generator.
- No core changes: a divergence that needs an `fs/` fix is upstreamed or kept as a small, documented
  OS-layer patch.

## The shared corpus

Plan: [docs/agents/plan-shared-corpus.md](agents/plan-shared-corpus.md) (proposal, owner sign-off
pending). In short:

- One generator repository, `bcachefs-test-images`, for winbcachefs and androidbcachefs. It holds the
  seeded trees, image, refusal, damaged and hostile generators, the fixture writer, and the committed
  manifests. Images are never in git: each user builds them into `/var/tmp` with its own pinned
  `bcachefs` binary (`--bcachefs-bin`).
- Each user keeps its own runners and expectations. Here that is `bcw.exe` under Wine and on Windows,
  `realdev`, the kit and the scorecard.
- One manifest schema (today's `trees.py` TSV, frozen as v1), plus a projection to Android's TSV.
- Profiles select rows: `smoke` (Android's default, fast), `windi-subset`, `windi-full`,
  `old-versions` (W1), `compression` (W5), `snapshots` (W6), `refusals` (SAFE-5).
- Pinned by commit in a `CORPUS` file, like `UPSTREAM`, with the checkout at
  `${BCW_CORPUS:-../bcachefs-test-images}`.
- The hook for a read-only upstream rebase is a four-way table: old and new upstream, each on Linux and
  on the platform, against the same generator truth.
