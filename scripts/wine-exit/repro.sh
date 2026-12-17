#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The Wine exit fault of docs/agents/wine-exit-hang.md, counted: N runs of `bcw.exe list -R IMG` then
# `bcw.exe export IMG OUT`, as corpus.hostile_one() asks, Wine's heap checked as corpus.py's Wine runner has it.
#
# usage: scripts/wine-exit/repro.sh N IMG LOG [kept|fresh]
#   kept (default): one wineserver for every run, as the hostile run; fresh: a new one per run
#   env: EXE (bcw.exe), WINEPREFIX (a private one is best), WDBG (WINEDEBUG; default
#        -all,warn+heap,warn+sync), DUMPS + SHIM (a directory and exitdump.so: each run's stopped threads
#        dumped to DUMPS/<run>-<cmd>, read by exitdump.py), TMO (seconds per run, default 30)
# LOG gets one line per run: run cmd exit-code ms fault(0/1) lock-skips; the stderr of a faulting or timed-out
# run is kept beside the scratch output, named in LOG's last line.
set -u
[[ $# -ge 3 ]] || { sed -n 's/^# usage: /usage: /p' "$0" >&2; exit 2; }
n=$1 img=$2 log=$3 mode=${4:-kept}
exe=${EXE:-${CARGO_TARGET_DIR:-crates/bcw/target}/x86_64-pc-windows-gnu/release/bcw.exe}
export WINEPREFIX=${WINEPREFIX:-/var/tmp/bcw/hang-prefix}
d=$(mktemp -d "${TMPDIR:-/var/tmp}/wine-exit.XXXXXX")
for i in $(seq 1 "$n"); do
  for cmd in list export; do
    rm -rf "$d/out"
    if [[ $cmd = list ]]; then args=(list -R "$img"); else args=(export "$img" "$d/out"); fi
    preload=()
    [[ -n ${DUMPS:-} ]] && preload=(EXITDUMP="$DUMPS/$i-$cmd" LD_PRELOAD="$SHIM")
    s=$(date +%s%N)
    env "${preload[@]}" WINEDEBUG="${WDBG:--all,warn+heap,warn+sync}" timeout "${TMO:-30}" \
      wine "$exe" "${args[@]}" < /dev/null > /dev/null 2> "$d/err"
    rc=$?
    skips=$(grep -a -c "shutting down" "$d/err")
    fault=0
    grep -aq "Unhandled page fault\|Unhandled exception" "$d/err" && fault=1
    printf "%d %s %d %d %d %d\n" "$i" "$cmd" "$rc" $(( ($(date +%s%N) - s) / 1000000 )) "$fault" "$skips" >> "$log"
    if [[ $fault = 1 || $rc = 124 ]]; then
      cp "$d/err" "$d/fault-$i-$cmd.err"
      wineserver -k 2> /dev/null
    fi
    [[ $mode = fresh ]] && wineserver -k 2> /dev/null
  done
done
echo "done $d" >> "$log"
