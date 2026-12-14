# Session C3-fix: finish verifying C3

Read AGENTS.md and the top of HANDOFF.md first. All standing rules apply: code-quality contract, path-limited commits, author and committer "Thomas Barth <windwerfer@gmail.com>", both Assisted-by trailers, never push, never edit scripts/run-gated.sh, NVMe nvme1-4 may be wiped, SD only partition 4 and read-only.

## State
Session C3 (commits bc3b3f5..56f2b98, unpushed) stopped before `scripts/verify.sh 1` finished. The manager then ran it; log: /var/tmp/c3-verify1.log. Result: differential 20657/20658, one failure:

    FIVE: encrypted-zstd: list, a wrong passphrase: exit -9 (native 4), want 4 and b'ENOKEY_passphrase_rejected'

The same check passed in session D (20658/20658). The run may have been disturbed by an unrelated process teardown around 21:25 UTC, so first decide whether this is real.

## Tasks
1. Reproduce the encrypted-zstd wrong-passphrase case on its own, several times, native and under Wine. Find out what sends SIGKILL (timeout in port-tests.sh/corpus.py, memory limit during scrypt, or a C3 change). Check whether C3's corpus.py changes touched this path.
2. If it is a real bug or a flaky harness limit, fix the cause properly (no raising limits blindly, no retries to hide it). Add a note to docs/agents if the cause is subtle.
3. Run `scripts/verify.sh 1` to the end. It must pass completely (differential 20658/20658, hostile corpus clean, console test, loom/RCU models).
4. Update the top of HANDOFF.md and the devlog: what failed, cause, fix, full results, and what only a push proves (the Windows jobs). Add the ROADMAP sessions row.

Keep it short. If you cannot find the cause, write NEED_MANAGER at the top of HANDOFF with what you measured.
