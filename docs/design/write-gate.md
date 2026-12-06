# Design note: the gate before write support (phase 5)

Status: notes, nothing implemented. Review finding 13 (2026-12-06). Write support opens only by
the owner's decision (AGENTS.md 5); these are the conditions to put in front of that decision.

## The gate

**A Linux `bcachefs fsck` of every image Windows wrote is clean.** Not "Windows reads back what it
wrote" (the same engine would share a bug), but the Linux build of the same pin, and later the
kernel, checking the result. Every write test ends with that fsck.

## What has to hold first

1. **Flush and FUA.** fs/ issues `REQ_PREFLUSH` and `REQ_FUA` for the journal and the superblock.
   On Windows: a preflush is `FlushFileBuffers` on the handle before the write; FUA is either a
   write on a `FILE_FLAG_WRITE_THROUGH` handle or the write followed by `FlushFileBuffers`. Raw
   devices with `FILE_FLAG_NO_BUFFERING` still need the flush for the device's own cache. A test
   must show the order holds (journal entry durable before the superblock that points past it).
2. **Crash consistency under process kill.** On a Windows VM (never Wine for this claim): write
   in a loop, kill the process at random points (`TerminateProcess`), and after each kill: the
   image opens, recovery replays the journal, Linux fsck is clean. Hundreds of kills, seeded.
   Then the same with a VM reset (power cut) for the flush ordering.
3. **Mount semantics.** WinFsp rename (replace-if-exists, directory rename across parents),
   case sensitivity (bcachefs casefold directories against Windows' case-insensitive callers),
   delete-on-close, sharing modes, timestamps. Each a test against the windows-semantics
   contract.
4. **percpu and RCU under write load.** The write path takes many more threads and grace
   periods: percpu commit charge with the write workers running, and the RCU's grace-period
   latency (see performance.md) measured under a write benchmark.
5. **No device until all of the above** on image files; then a named scratch USB only.

## What it does not need

A kernel driver, Disk Management integration, or formatting from Windows (format stays a Linux
job until a later decision).
