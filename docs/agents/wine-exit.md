# bcw.exe killed by Wine at exit (exit -9)

Found 2026-12-14 (session C3-fix). Symptom: in the corpus differential, rarely, a bcw.exe under Wine exits with -9
(SIGKILL) after it has printed its whole answer. Seen twice in full runs, both on a locked image's
`list` with a wrong passphrase (`encrypted` in session C, `encrypted-zstd` in C3).

## What happens

1. bcw's work is done; `std::process::exit()` ends up in Wine's `NtTerminateProcess`. Wine stops every other
   thread with a signal whose handler calls `pthread_exit()`, wherever that thread is, then the main thread calls
   glibc's `exit()`.
2. That is not async-signal-safe. A thread stopped while it held a glibc lock (the loader's TLS lock inside
   `pthread_create`, a malloc arena inside `free`) keeps it. `pthread_exit()` loads `libgcc_s` with `dlopen` the
   first time, under the loader lock; `exit()` takes the same lock in `_dl_fini`. Three dumps showed three cycles
   of these locks (`dl_load_lock`, the TLS lock, a malloc arena) between the main thread, `shrinkers` and
   `rcu-callbacks`.
3. wineserver has already recorded the exit code. It polls the Unix process with signal 0 and sends SIGKILL about
   0.5 s later (it does so after every exit; a process already gone is not hurt). The parent sees -9.

Real Windows ends threads in the kernel; this cycle is Wine's. It needs one of our threads to be busy in libc when
the process ends: after a failed open, the teardown queues RCU frees, and `rcu-callbacks` is still running them.

## The fix

`bcw::engine::settle()`, called by `main()` before `exit`: if the engine was started, `rcu_barrier()`, so the
callback thread is idle (waiting on its condition variable) when the process ends. No retry, no longer timeout.

## Measured (Wine 10.0, this box)

`list -R` of `encrypted-zstd` with a wrong passphrase on stdin, each run a fresh Wine session (a wineserver per
run; with one server kept alive no hang was seen in 360 runs):

| bcw.exe | runs | -9 |
|---|---|---|
| before | 1790 (950 one at a time, 840 three at a time) | 13 |
| with `settle()` | 990 (three at a time) | 0 |

How it was traced, ptrace being denied here: an `LD_PRELOAD` shim in wineserver and the clients that logs
`kill()` and `exit()`, and on the fourth signal 0 to a live process sends every thread a real-time signal whose
handler writes its registers, `/proc/self/maps` and raw stack; `addr2line` on the return addresses. A shim that
called `backtrace()` in its constructor loaded `libgcc_s` early and hid the hang (0 of 840): do not use one.

A second exit failure, an access violation in Wine's heap that hangs the hostile corpus, is [wine-exit-hang.md](wine-exit-hang.md).
