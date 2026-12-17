# SonarCloud: rules scoped away, and why

Coverage comes from two reports: Rust from `cargo llvm-cov` (`lcov.info`), Python from
`scripts/pycover.py` (`coverage-python.xml`, the generic format). pycover runs every tracked `test_*.py`
and counts one line per statement, as coverage.py does, with the standard library only (coverage.py would
be a new dependency). Lines that run only inside its own `sys.monitoring` callback cannot be measured by it.
PowerShell (`scripts/real/*.ps1`, `scripts/winvm/unattend/*.ps1`) has no report: CI has no Wine for the
kit harness and no Pester, so those lines count as uncovered.

`sonar-project.properties` (`sonar.issue.ignore.multicriteria`, read by the CI scan in
`.github/workflows/sonarcloud.yml`) turns a few Python and shell rules off for named paths. They cannot
touch Rust, so `crates/`, `xtask/`, `fuzz/fuzz_targets/` and the port are analysed in full. A new entry
needs a line here.

| Entries | Rules | Paths | Why |
|---|---|---|---|
| e1-e8 | `pythonsecurity:S8701` command injection, `S8703` SSRF, `S8705` argument injection, `S8707` path traversal | `scripts/**`, `fuzz/**` | Taint rules for servers: they flag a command-line argument reaching `open()`, `subprocess` or a socket. In `scripts/corpus/*.py`, `scripts/winvm/*.py` and `fuzz/seed.py` that is the purpose: the developer who runs the tool names the image, the oracle, the output directory and the QMP socket. No tool runs with privileges the caller lacks, takes input from a network or another user, or ships. Findings inside these tools that are not about their own arguments (a world-writable path, a backtracking regex, a division) stay on and are fixed. |
| e9 | `shell:S7688` `[[` instead of `[` | `scripts/run-gated.sh` | Sessions may not edit that file (the owner's wrapper that starts and stops sessions by usage). Every other bash script uses `[[`. |
| e10 | `python:S2612` permissive file mode | `scripts/corpus/trees.py` | The two `os.chmod` calls (the FIFO to 0o644, every directory to 0o755) are the point: `mkfifo` and `makedirs` take the caller's umask, and the manifest records each mode, so the tree and the image formatted from it must have the same modes on every host. The trees live in a scratch directory of the developer who runs the tool and hold seeded test data only. Any other file's mode stays checked. |

First set 2026-12-15 (session S1): 34 open taint findings in those paths (S8707 28, S8705 3, S8701 2,
S8703 1) and 45 S7688 in `run-gated.sh`.
e10 set 2026-12-17 (session sonar1): 2 S2612 in `trees.py` (lines 59 and 208), the only security issues
on new code.
