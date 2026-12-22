# Measured sessions

Moved from the ROADMAP on 2026-12-19 ([decision](decisions.md)); closed on 2026-12-22,
when sessions started by a script gave way to a manager's subagents ([decision](decisions.md)).

Wall clock only, to calibrate later estimates; no estimate is made here. Sources: the gated logs, converted to
UTC, and for 2026-12-06 the [devlog](../../log/devlog.md), which gives minutes, not seconds.

| Session | Date | Start-end (UTC) | Min | What it did |
|---|---|---|---:|---|
| phase 0 spike | 2026-12-06 | 06:25-06:45 | 20 | patch series; the engine passes `cargo check` for windows-gnu |
| phase 1, slice 1 | 2026-12-06 | 08:48-09:36 | 48 | RCU, block backend, decompressors, `bcw`; cut off by the usage limit |
| phase 1, slice 2 | 2026-12-06 | 12:46-13:24 | 38 | corpus rows, fuzz targets; stopped by the watchdog |
| phase 1, slice 3b | 2026-12-06 | 16:56-17:36 | 40 | hostile reruns, the `sys` shim, code-quality contract; stopped by the watchdog |
| phase 1, slice 3b finish | 2026-12-06 | 21:51-22:38 | 47 | fixes from the review |
| g11-passphrase | 2026-12-13 | 15:45:34-17:38:48 | 113 | passphrases, encrypted image rows |
| cleanup-review | 2026-12-13 | 18:01:23-18:12:21 | 11 | the cleanup plan |
| cleanup-a | 2026-12-13 | 18:15:06-not recorded | | identity gate, the unclean row, honest documents |
| ci-fixes | 2026-12-13 | 21:09:41-21:27:19 | 18 | audit, corpus and canary fixes for CI |
| cleanup-b | 2026-12-13 | 21:38:55-00:05:10 (next day) | 146 | exit path, RCU models, patch 0001 split |
| nvme-hotplug | 2026-12-14 | 11:33:12-11:42:50 | 10 | scripts for the second test drive |
| cleanup-c, part 1 | 2026-12-14 | 12:46:23-12:49:47 | 3 | first duplicates; stopped by the usage cap |
| cleanup-c, part 2 | 2026-12-14 | 13:42:36-14:30:00 | 47 | the other duplicates, `cargo xtask reused`, canary jobs |
| CI fix on the cloud box | 2026-12-14 | not recorded | 5 | the Fuzz workflow (the manager's own timing, no log) |
| docs-d | 2026-12-14 | 17:38:01-18:22:07 | 44 | documents, this table, the canary's Wine job; stopped by the watchdog (five-hour window at 0.45) |
| c3 | 2026-12-14 | 20:56:12-21:16:06 | 20 | Windows CI: two jobs and the corpus bundle; from file times, up to the last code commit |
| c3-fix | 2026-12-14 | 23:02:46-00:57:01 (next day) | 114 | the exit -9 under Wine found and fixed, `verify.sh 1` run to its end; up to the last code commit |
| w1 | 2026-12-15 | 09:32:24-11:52:00 | 140 | a Windows 11 VM from scripts, installed once unattended (125 min of it); bcw.exe on it equal to Linux; up to the last code commit |
| w2 | 2026-12-15 | 12:04:43-12:39:14 | 35 | the corpus bundle in the VM, 448 of 452, the heap corruption traced to upstream; stopped by the watchdog; from the brief's commit to the records' |
| w2b | 2026-12-15 | 16:21:21-19:31:00 | 190 | console prompt 16 of 16, patch 0004 (452 of 452 in the VM, `verify.sh 1` passes), OpenSSH package on the stick (55 min install); from the brief's commit |
| r1 | 2026-12-16 | 06:16:36-08:00:00 | 103 | alpha needs a real PC; console 24 of 24; raw Windows disks (patch 0013); the kit for a real PC, proved in the VM; from the brief's commit to the records' |
| r2 | 2026-12-17 | 02:00:02-02:27:00 | 27 | the first real-PC results recorded; kit fixes; the NVMe 4K preparation (not run on the drive); from the brief's commit to the kit rebuild |
| r3 | 2026-12-16 | 22:28:02-22:39:14 | 11 | W13 partial; v1.37-empty and unclean in the kit's self-test (33 checks); stopped by the watchdog; from the brief's commit to the records' |
| r3b | 2026-12-17 | 04:52:56-05:09:28 | 17 | the kit's harness in git and in `cargo xtask verify`; pwsh for the container staged (`.devcontainer/` write refused); the kit with the NVMe manifests; from the brief's commit to the kit rebuild |
| sonar1 | 2026-12-17 | 05:36:42-06:08:33 | 31 | SonarCloud gate: S2612 scoped (e10); Python coverage report (stdlib pycover) and tests, Python 61% -> 89%; from the brief's commit to the records' |
| up1 | 2026-12-17 | 06:50:48-06:55:16 | 4 | the series rebased on upstream 66f0d49 (branch upstream-trial); stopped by the watchdog; its clone shows only the replay of resolutions made elsewhere; from the brief's commit to the records' |
| up1b | 2026-12-17 | 09:11:18-12:10:11 | 178 | the trial built and tested on 66f0d49: 4 adaptations, new patch 0005 for an upstream regression, all pass but a pre-existing Wine exit hang in the hostile corpus; UPSTREAM not bumped; the update procedure; from the brief's commit to the records' |
