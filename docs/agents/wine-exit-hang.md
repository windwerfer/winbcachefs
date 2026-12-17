# bcw.exe faults in Wine's heap at exit (the hostile corpus's hang)

Found by session up1b (2026-12-17); diagnosed in session hang1 (2026-12-17). Not fixed yet: the options are at the end.
It is related to [wine-exit.md](wine-exit.md) (exit code -9) but is a different failure.

## Symptom

Sometimes a hostile-corpus run of bcw.exe prints its whole answer, then Wine prints

    wine: Unhandled page fault on read access to FFFFFFFFFFFFFFFF at address 00006FFFFFC6F27B (thread 0024), starting debugger...

and the run has not ended 120 s later: `hostile_clean` counts it as a hang. The faulting address is always in
ntdll.dll's `heap_free_block`: 0x…F27B, or 0x…F212 once. Every fault seen so far was on `export`. On main the
hostile gate (floor 576) can therefore fail on a run where nothing is wrong with what bcw.exe read.

Whether the fault turns into a hang depends on the Wine prefix. In the gate's prefix `/var/tmp/bcw/wineprefix`,
winedbg does not return and the run times out; this was seen through corpus.py's own runner. In a newly made private
prefix, winedbg ends at once and the run exits with code 5. The two prefixes have the same AeDebug settings, so why
they differ is not known; a guess is that winedbg waits on a crash dialog.

## Reproduction

```sh
EXE=$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe WINEPREFIX=/var/tmp/bcw/hang-prefix \
  scripts/wine-exit/repro.sh 400 IMG /tmp/repro.log          # one line per run: run cmd rc ms fault skips
awk '!/^done/ {n[$2]++; f[$2]+=$5; s[$2]+=($6>0)} END {for (c in n) print c, n[c], "runs", f[c], "faults", s[c], "skips"}' /tmp/repro.log
```

The script runs `list -R` and then `export`, which is what `corpus.hostile_one()` asks. It keeps one wineserver for
all runs, as the hostile run does, and uses `WINEDEBUG=-all,warn+heap,warn+sync`. `warn+heap` is what corpus.py's
Wine runner sets. `warn+sync` adds one line each time the exiting thread enters a lock that another thread still
holds; the `skips` column counts those lines. Any image with compressed data shows the fault. The traces below used
up1b's variant `compress-zstd/flip-03` (`/var/tmp/up1/repro/zstd-f03.img`, rebuilt by
`/var/tmp/up1/tools/variant.py`).

## Measured (Wine 10.0, Debian 10.0~repack-6, the dev container, 4 CPUs; main's bcw.exe, sha256 cdc29988…)

| Image, how | export: faults / runs | lock skips (export) | list: faults / runs |
|---|---|---|---|
| zstd-f03, one wineserver, `warn+heap` | 11 / 400 | | 0 / 400 |
| zstd-f03, one wineserver, `-all` (no heap checking) | 0 / 400 | | 0 / 400 |
| zstd-f03, a new wineserver per run, `warn+heap` | 1 / 200 | | 0 / 200 |
| zstd-f03, `warn+heap,warn+sync` | 10 / 400 | 57 (every fault among them) | 0 / 400 (1 skip) |
| compress-lz4, as built (no damage) | 2 / 400 | 5 | 0 / 400 |
| compress-zstd, as built (no damage) | 2 / 400 | 16 | 0 / 400 |
| v1.40-plain, as built | 0 / 400 | 0 | 0 / 400 |

All 10 faults in the `warn+sync` run came after the exiting thread had skipped a held lock. This is not zstd-specific
and not caused by the damaged images: undamaged compressed images fault too. Heap checking makes the fault much more
likely, and a fresh wineserver per run makes it rarer.

## What happens

The steps below are read from Wine 10.0's source (`dlls/ntdll/loader.c`, `sync.c`, `heap.c`, `unix/process.c`,
`unix/thread.c`, `server/thread.c`) and seen in the traces.

1. `main()` calls `settle()`, then `std::process::exit()`, which leads to `RtlExitUserProcess`. That function calls
   `NtTerminateProcess(0)`. wineserver sends SIGQUIT to every other thread and does not wait. Each thread's handler
   ends it on the spot (`quit_handler` → `abort_thread`), whatever it was doing.
2. Then comes `LdrShutdownProcess`. It sets `process_detaching`, runs the FLS callbacks (`RtlProcessFlsData`, flags 1)
   and detaches the DLLs. The main thread frees heap memory during these steps.
3. From then on `RtlpWaitForCriticalSection` (sync.c:304) does not wait for a held critical section: *"process … is
   shutting down, returning STATUS_SUCCESS"*. If a stopped thread held the process heap's lock, the main thread enters
   anyway, and the heap may be half-updated.
4. With `warn+heap`, Wine sets `FLG_HEAP_VALIDATE_PARAMETERS` (heap.c `heap_set_debug_flags`). That enables
   free-checking, so every free fills the block with `0xfeeefeee` while holding the lock (`block_init_free`). Large
   blocks keep a freeing thread inside the lock for longer, which is why heap checking makes the fault more likely.
5. The main thread's own free tries to merge with the next block. That block's list links are `feeefeee…`
   (registers in the `+seh` trace: `rax=rcx=feeefeeefeeefeee`). `heap_free_block` writes through them
   (`mov %rax,0x8(%rcx)` at RVA 0x4F27B), which is a general-protection fault. The access violation is not handled,
   so winedbg is started.

### Which threads are busy at exit (evidence)

The trace used an `LD_PRELOAD` shim in the Wine process (the appendix below; no ptrace). It wraps Wine's SIGQUIT
handler and records, for each thread being stopped, its registers, its raw stack and the process's maps.
`scripts/wine-exit/exitdump.py` then names the addresses: nm symbols of bcw.exe and Wine's DLLs, at each image's
mapped base plus SizeOfImage, because Wine copies MinGW's unaligned sections into anonymous memory.

300 runs gave 38 runs with a lock skip and 2 faults (`/var/tmp/hang1/d6`, `trace6.log`). In 10 of those 38 runs a
stopped thread was inside ntdll's heap code (`block_init_free` / `heap_free_block`, called from `RtlFreeHeap`). Both
faults are among those 10. The thread was:

- in 9 runs, a workqueue worker running `maybe_rcu_alloc::work_fn::<Fs, KVmalloc>`. This is the deferred drop and
  free of the `Fs` itself. The frames below it were a genradix `Interior` drop, `Srcu::drop`, `destroy_workqueue` and
  `kvfree_rcu_cb`.
- in 1 run (a fault), `bcachefs_shim::c::urcu::callback_thread`, running RCU callbacks.

In the other 28 runs every stopped thread was on the Unix side (libc, a syscall). Which lock was skipped there was not
found out. A guess: the heap lock, held across a syscall such as the free of a large block.

## Root cause

**A gap in `bcw::engine::settle()`: bcw ends the process while the engine's teardown is still running on other
threads.** The last step of `Fs::stop` is `drop(fs)`. That is an `RcuDropWork` free: it raises `PENDING`, then waits
for a grace period, then queues `work_fn` on the `bcachefs_rcu_free` workqueue. `work_fn` drops the `Fs` (its
workqueues, SRCU and radix trees) and frees it, queueing more RCU frees as it goes. `settle()` runs one
`GraceDomain::RCU.barrier()`. That waits for the callback which queues `work_fn`, but not for `work_fn` itself or the
callbacks `work_fn` queues. Upstream has the wait that covers this, `util::maybe_rcu_alloc::barrier()`: an RCU barrier,
then `PENDING == 0`. Upstream calls it before `drop(fs)` (fs.rs) and at module exit, but never after the last drop.
Upstream's Linux userspace does not need it there, because Linux stops the other threads atomically in the kernel at
`exit_group`.

Answers to the brief's questions:

- **Not the lock cycle of wine-exit.md.** That one involved glibc locks on the Unix side (`dl_load_lock`, the TLS
  lock, a malloc arena) and ended with wineserver's SIGKILL, exit -9. This one is Wine's PE heap lock: the exiting
  thread enters it even though a stopped thread holds it, and the result is an access violation, then winedbg, then
  the hang. Both are in the same family: one of our threads is busy when the process ends.
- **A gap in `settle()`:** yes, see above.
- **Not a zstd or decompression thread.** No such thread exists. The busy thread is the `Fs` teardown or the RCU
  callback thread. Compressed exports show the fault and the plain image does not. A guess: reading compressed data
  leaves more and larger buffers for the teardown to free.
- **Wine's part:** Wine lets the exiting thread through a held lock (sync.c:304), and its heap checking widens the
  window. Real Windows also ends the other threads first. Whether it would then find the heap half-updated was not
  tested; no hardware claim is made here.

## Fix options (tried on throwaway builds; nothing committed)

Each option was built from main in a detached worktree outside the repository, with its own `CARGO_TARGET_DIR`. The
worktree was removed afterwards; the diff is kept at `/var/tmp/hang1/experiment-term.diff`. Each build ran side by side
with an unchanged control built the same way (same load, separate prefixes, `warn+heap,warn+sync`, 600 runs each,
list + export):

| Build | faults (of 1200 runs) | lock skips |
|---|---|---|
| control | 5 | 63 |
| A: `settle()` adds `maybe_rcu_alloc::barrier()` before its RCU barrier | 1 | 12 |
| control (second pair) | 11 | 81 |
| B: end the process with `TerminateProcess(GetCurrentProcess(), code)` | **0** | **0** |

Two more A runs of 500 under the shim (1000 exports, 1000 lists) gave 2 faults and 21 skips. The threads still in
the heap there were **threads just starting up**, freeing their name string in `SetThreadDescription` (Rust's
`thread_start`), or in `linux_thread_init` → `percpu::thread_init`. These are workqueue workers. The shim's queues
create a worker lazily when work arrives that no idle worker takes (`os/linux_user/workqueue/queues.rs`), and
`kthread_create_name` does not wait for the new thread to start. So a worker spawned during teardown can still be
starting after its work has been done by another worker and every barrier has returned.

B's output matched the control on the image (same stdout, stderr, exported files and exit code), and the exit code
for a missing image was 3 for both.

1. **B, recommended: the Windows port ends the process without Wine's in-process shutdown.** Add one function to
   `os/windows_user` (FFI, so its `unsafe` is allowed there): flush Rust's stdout and stderr, then call
   `TerminateProcess(GetCurrentProcess(), code)`. bcw's `main()` calls it on Windows instead of
   `std::process::exit`. In Wine this goes to `NtTerminateProcess(self)` without a prior `NtTerminateProcess(0)`,
   then `abort_process()`, then `_exit()`. So nothing in the process runs after the other threads are stopped: no
   `LdrShutdownProcess`, no FLS callbacks or DLL detach, no heap use. It also skips glibc's `exit()`/`_dl_fini`, the
   path of wine-exit.md's -9 cycle. That second point is read from Wine's source, not measured.
   *Costs:* one new FFI `unsafe` site (Unsafe report, HANDOFF), and an edit in the patch series (our own
   `os/windows_user`, not upstream code). It skips DLL detach and the CRT's `atexit`, which nothing of ours uses
   today: `std::process::exit` already skips Rust destructors, and bcw writes no C stdio. It must flush explicitly.
   It does not depend on which engine threads exist, so a thread upstream adds later cannot reopen this.
   *Test that fails before the fix:* a child-process test in the style of `os/windows_user/exit_tests.rs`. Under
   `WINEDEBUG=warn+heap`, threads keep freeing large blocks while the child ends, 200 times; no child may fault or hang.
   Also `scripts/wine-exit/repro.sh 600` with 0 faults and 0 skips (11 and 81 before).
2. **A, alone not enough: complete `settle()`.** Add `maybe_rcu_alloc::barrier()` and keep the RCU barrier after it;
   bcw's code only, no `unsafe`. It cuts the rate (5 → 1 faults, 63 → 12 skips) but does not close it. Closing it would
   also need a wait until every spawned worker has started and parked. That is a counter in `linux_user`'s
   kthread/workqueue code, which is upstream's code shared by `#[path]`, so it would widen the upstream diff (AGENTS
   1.2, `NEED_MANAGER`). Every thread upstream adds later would be another race to close. A is still worth having
   with B, as tidiness: the engine's work is finished before the process ends. It is not needed for the fault.
3. **Rejected (not fixes):** dropping `warn+heap` from corpus.py's Wine runner (0 in 400 without it, but that removes
   the heap check and only shrinks the window); a longer timeout; rerunning until clean; lowering the floor; changing
   AeDebug so winedbg does not start (the fault would then count as a crash instead of a hang).

## Tools

- `scripts/wine-exit/repro.sh`: the counting loop above. Set `DUMPS` and `SHIM` to dump each run's stopped threads.
- `scripts/wine-exit/exitdump.py` (tests: `test_exitdump.py`): names the dumped addresses.
- The shim, `exitdump.c`, is the appendix below. It is kept in this doc rather than as a tracked C file, so that
  SonarCloud's scan is not given C sources it has no build setup for. Extract and build it:

```sh
awk '/^```c$/ {f=1; next} /^```$/ {f=0} f' docs/agents/wine-exit-hang.md > /tmp/exitdump.c
gcc -O2 -Wall -Wextra -shared -fPIC -o /tmp/exitdump.so /tmp/exitdump.c -ldl
DUMPS=/tmp/dumps SHIM=/tmp/exitdump.so scripts/wine-exit/repro.sh 300 IMG /tmp/r.log  # mkdir /tmp/dumps first
python3 -I scripts/wine-exit/exitdump.py /tmp/dumps/12-export     # a run whose skips column is not 0
```

Wine's own traces that helped: `+seh` (the faulting registers), `+loaddll` (PE bases), `warn+sync` (the skipped
lock). The shim did not change the rate: 10 in 400 with it (and `+seh`), 10 in 400 without. As in wine-exit.md, it does not call
`backtrace()`.

### Appendix: exitdump.c

```c
// SPDX-License-Identifier: GPL-2.0
/*
 * LD_PRELOAD shim for wine: wraps the SIGQUIT handler Wine installs, which is
 * how wineserver stops every other thread when a process exits. Before Wine's
 * handler runs, the thread's registers and raw stack are written to
 * $EXITDUMP.<pid>.<tid> (the process's maps to $EXITDUMP.<pid>.maps), so a
 * thread stopped in the middle of something can be seen afterwards. Only async-signal-safe calls in the handler; no backtrace() (it
 * loads libgcc_s early and changes what is being traced, docs/agents/wine-exit.md).
 *
 * Build: gcc -O2 -shared -fPIC -o exitdump.so exitdump.c -ldl
 * Use:   EXITDUMP=/some/prefix LD_PRELOAD=$PWD/exitdump.so wine prog.exe
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/syscall.h>
#include <ucontext.h>
#include <unistd.h>

#define STACK_WORDS 1024

static void (*wine_quit)(int, siginfo_t *, void *);
static int (*real_sigaction)(int, const struct sigaction *, struct sigaction *);
static char prefix[400]; /* $EXITDUMP, read when the handler is installed */

static void put(int fd, const char *s)
{
	ssize_t n = write(fd, s, strlen(s));
	(void)n;
}

static void hex(int fd, uint64_t v)
{
	char b[19] = "0x";
	for (int i = 0; i < 16; i++)
		b[2 + i] = "0123456789abcdef"[(v >> (60 - 4 * i)) & 15];
	b[18] = 0;
	put(fd, b);
}

static void append_num(char *path, unsigned long v)
{
	char num[24];
	int n = 0, i = strlen(path);

	do
		num[n++] = '0' + v % 10;
	while (v /= 10);
	while (n)
		path[i++] = num[--n];
	path[i] = 0;
}

/* $EXITDUMP.<pid>.<what>: threads are stopped at the same moment, so each writes a file of its own */
static int open_dump(unsigned long what, const char *suffix)
{
	char path[512];

	if (!prefix[0])
		return -1;
	strcpy(path, prefix);
	strcat(path, ".");
	append_num(path, getpid());
	strcat(path, ".");
	if (suffix)
		strcat(path, suffix);
	else
		append_num(path, what);
	return open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
}

/* /proc/self/maps once per process, so return addresses can be placed. */
static void maps(void)
{
	static volatile int done;
	char buf[4096];
	ssize_t n;
	int m, fd;

	if (__atomic_exchange_n(&done, 1, __ATOMIC_SEQ_CST))
		return;
	m = open("/proc/self/maps", O_RDONLY);
	if (m < 0)
		return;
	fd = open_dump(0, "maps");
	if (fd < 0) {
		close(m);
		return;
	}
	put(fd, "MAPS\n");
	while ((n = read(m, buf, sizeof buf)) > 0)
		if (write(fd, buf, n) != n)
			break;
	close(m);
	put(fd, "END MAPS\n");
	close(fd);
}

static void quit(int sig, siginfo_t *si, void *ctx)
{
	ucontext_t *uc = ctx;
	greg_t *r = uc->uc_mcontext.gregs;
	uint64_t *sp = (uint64_t *)r[REG_RSP];
	int fd = open_dump(syscall(SYS_gettid), NULL);

	if (fd >= 0) {
		put(fd, "THREAD tid=");
		hex(fd, syscall(SYS_gettid));
		put(fd, " rip=");
		hex(fd, r[REG_RIP]);
		put(fd, " rsp=");
		hex(fd, r[REG_RSP]);
		put(fd, " rbp=");
		hex(fd, r[REG_RBP]);
		put(fd, " gs=");
		hex(fd, r[REG_CSGSFS]);
		put(fd, "\n");
		/* the words above rsp, up to the end of its mapping (a fault ends the dump) */
		put(fd, "STACK\n");
		int p[2];
		if (pipe(p) == 0) {
			for (int i = 0; i < STACK_WORDS; i++) {
				uint64_t w;
				/* through a pipe: write(2) fails with EFAULT where nothing is mapped */
				if (write(p[1], &sp[i], 8) != 8 || read(p[0], &w, 8) != 8)
					break;
				hex(fd, w);
				put(fd, "\n");
			}
			close(p[0]);
			close(p[1]);
		}
		put(fd, "END\n");
		close(fd);
	}
	maps();
	if (wine_quit)
		wine_quit(sig, si, ctx);
}

int sigaction(int sig, const struct sigaction *act, struct sigaction *old)
{
	if (!real_sigaction)
		real_sigaction = dlsym(RTLD_NEXT, "sigaction");
	const char *p = getenv("EXITDUMP");

	if (sig == SIGQUIT && act && (act->sa_flags & SA_SIGINFO) && p && strlen(p) < sizeof prefix) {
		struct sigaction mine = *act;
		strcpy(prefix, p);
		wine_quit = act->sa_sigaction;
		mine.sa_sigaction = quit;
		return real_sigaction(sig, &mine, old);
	}
	return real_sigaction(sig, act, old);
}
```
