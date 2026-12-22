#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# One fuzz target for a while, then its findings named and its corpus shrunk: .github/workflows/fuzz.yml's
# step, and the same by hand. Image files only.
# usage: BCW_FUZZ_SEEDS=DIR scripts/fuzz.sh PROGRAM MINUTES WORK [PROCESSES]
#   PROGRAM    a target built by `cargo fuzz build` (docs/development.md, Fuzzing)
#   WORK       corpus/ is kept from run to run; findings/ holds the inputs that crashed, hung or ate the memory,
#              and the seed image they need to be replayed
#   PROCESSES  how many fuzz at the same time, default 1
# exit codes: 0 nothing found; 1 findings; 2 wrong arguments; 3 the fuzzer itself failed, or lost a process
set -euo pipefail
usage() { sed -n 's/^# usage: /usage: /p; s/^#   /  /p' "$0" >&2; exit 2; }
[[ $# -ge 3 && $# -le 4 && -x "$1" && "$2" =~ ^[1-9][0-9]*$ && "${4:-1}" =~ ^[1-9][0-9]*$ ]] || usage
[[ -n "${BCW_FUZZ_SEEDS:-}" ]] || usage
program=$(realpath "$1") minutes=$2 processes=${4:-1}
target=$(basename "$program")
mkdir -p "$3"
work=$(realpath "$3")
seed=$BCW_FUZZ_SEEDS/corpus/$target/seed
[[ -s "$seed" ]] || { echo "fuzz: no $seed (fuzz/seed.py)" >&2; exit 2; }

# note LEVEL TEXT: a line for the log, and an annotation of the job on GitHub
note() {
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::$1 title=Fuzz $target::$2"; else echo "fuzz: $1: $2"; fi
}

if [[ -n "$(ls -A "$work/findings" 2>/dev/null)" ]]; then
  echo "fuzz: $work/findings has an earlier run's findings: move them away" >&2
  exit 2
fi

# every process has an image of its own there, and leaves it
export TMPDIR=$work/tmp
rm -rf "$TMPDIR" "$work/shrunk"
mkdir -p "$TMPDIR" "$work/corpus" "$work/findings"
trap 'rm -rf "$TMPDIR"' EXIT
cp "$seed" "$work/corpus/seed"

# -fork goes on after a crash. -max_total_time counts from when the corpus has been read again, a few inputs a
# second, and a process is let finish: 20 minutes for both.
status=0
timeout -k 30 $((minutes * 60 + 1200)) "$program" "$work/corpus" -fork="$processes" \
  -ignore_crashes=1 -ignore_timeouts=1 -ignore_ooms=1 -max_total_time=$((minutes * 60)) \
  -timeout=30 -report_slow_units=30 -rss_limit_mb=4096 -max_len="$(stat -c %s "$seed")" \
  -artifact_prefix="$work/findings/" 2>&1 | tee "$work/fuzz.log" || status=$?

shopt -s nullglob
found=("$work"/findings/*)
# GitHub shows ten annotations of a step, and one bug can leave hundreds of inputs
for input in "${found[@]:0:9}"; do
  # the panic's place and message are two lines
  said=$(timeout -k 10 120 "$program" -artifact_prefix="$TMPDIR/" "$input" 2>&1 |
    grep -a -m1 -A1 'panicked at' | tr '\n' ' ' | cut -c1-250) || true
  note error "$(basename "$input"): ${said:-no panic when replayed alone}"
done
if [[ ${#found[@]} -gt 9 ]]; then note error "${#found[@]} findings; the first 9 are named above"; fi
if [[ ${#found[@]} -gt 0 ]]; then
  cp "$BCW_FUZZ_SEEDS/$target.img" "$BCW_FUZZ_SEEDS/$target.region" "$work/findings/"
fi

mkdir "$work/shrunk"
if timeout -k 30 1200 "$program" -merge=1 -timeout=30 -rss_limit_mb=4096 -artifact_prefix="$TMPDIR/" \
    "$work/shrunk" "$work/corpus" > "$work/merge.log" 2>&1; then
  echo "fuzz: $target: the corpus shrunk from $(find "$work/corpus" -type f | wc -l) inputs to" \
    "$(find "$work/shrunk" -type f | wc -l)"
  rm -rf "$work/corpus"
  mv "$work/shrunk" "$work/corpus"
else
  code=$?
  tail -5 "$work/merge.log"
  note warning "the corpus was not shrunk (-merge=1 ended with $code or after 20 minutes)"
fi

if [[ ${#found[@]} -gt 0 ]]; then exit 1; fi
# a process that is killed, by the kernel for want of memory say, leaves no input; -fork only counts it
lost=$(sed -n 's|.* oom/timeout/crash: \([0-9/]*\) .*|\1|p' "$work/fuzz.log" | tail -1)
if [[ -n "${lost//[0\/]/}" ]]; then
  note error "a process ended without leaving its input (oom/timeout/crash: $lost)"
  exit 3
fi
if [[ $status -ne 0 ]]; then
  note error "the fuzzer ended with exit code $status and no finding"
  exit 3
fi
