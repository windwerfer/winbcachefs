# Design note: a bio queue behind `submit_bio` (phase 2/3)

Status: design note, nothing implemented. Review finding 12 (2026-12-06).

## Today

`os/windows_user/blkdev.rs`: `submit_bio()` reads with `FileExt::seek_read` on the submitting
thread and calls the bio's `bi_end_io` before it returns. Correct and simple; fine for `bcw` and
the corpus. A mount (phase 2) has many readers at once (WinFsp's dispatcher threads, btree node
reads, readahead), and every read then serialises behind the one that is waiting on the disk.
linux_user's answer is io_uring (`os/linux_user/blkdev.rs`), with a synchronous fallback.

## What a mount needs

1. **Parallel reads**: several bios in flight per device, completions on another thread, as
   io_uring gives Linux. fs/ already expects `bi_end_io` from any context.
2. **Raw devices (phase 3)**: `\\.\PhysicalDriveN` or a volume needs `FILE_FLAG_NO_BUFFERING`
   (else the cache manager doubles memory and hides errors), and then every offset, length and
   buffer address must be a multiple of the sector size (`IOCTL_STORAGE_QUERY_PROPERTY`'s
   `BytesPerPhysicalSector`, or `FSCTL`/`IOCTL_DISK_GET_DRIVE_GEOMETRY_EX` for the logical size).
   bio buffers from fs/ are page-aligned in practice, but the backend must check, and bounce an
   unaligned bio through an aligned buffer instead of failing.
3. **Read-only stays structural**: the queue has no write opcode (SAFE-1; write support is not planned).

## Options

| | Thread pool + `seek_read` | Overlapped I/O + an I/O completion port |
|---|---|---|
| How | N worker threads take bios from a queue and do today's synchronous read | `FILE_FLAG_OVERLAPPED` handle, `ReadFile` with an `OVERLAPPED` per bio, one or two threads in `GetQueuedCompletionStatus` calling `bi_end_io` |
| In flight | N (the pool size) | as many as the device queue takes |
| unsafe | none new (std's `seek_read`) | an `OVERLAPPED` and the buffer must stay put until completion: raw pointers across FFI, a small `unsafe` surface in one file |
| Close to io_uring | in behaviour only | in shape: submit, then reap completions |
| Cost | ~150 lines | ~300 lines, harder to test under Wine (Wine implements IOCP, but timing differs) |

**Recommendation:** start with overlapped I/O and one completion port per process, because it is
the shape the Linux port has (submit and reap), it scales with the device rather than a thread
count, and `FILE_FLAG_NO_BUFFERING` alignment rules are the same either way. Keep the synchronous
path as the fallback (as linux_user keeps one) and for tests. Measure both with the phase 2
read benchmark before deciding for good ([performance](../performance.md): no number without a
measurement).

## Interface

Unchanged: `submit_bio(bio)` queues and returns; completion calls the bio's endio from the
completion thread. `plugged()` can batch submissions. Nothing in fs/ changes.

## Tests

The existing `blkdev` tests (image reads, refusals) run against both paths; a test with many
concurrent bios on an image checks every completion arrives once; an alignment test with an odd
buffer checks the bounce path. Wine runs them; a raw-device run is phase 3, on a named scratch
device only (AGENTS.md 1.1).
