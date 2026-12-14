#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The port's tests, for CI (.github/workflows/ci.yml) and scripts/verify.sh alike. Needs the patched
# bcachefs-tools/; image files only.
# usage: scripts/port-tests.sh native [CARGO ARGS]   bcachefs-tools' tests on Linux
#        scripts/port-tests.sh wine                  the engine's tests and the console test under Wine
#        scripts/port-tests.sh bcw                   crates/bcw on Linux, clippy and tests
#        scripts/port-tests.sh bcw-wine              crates/bcw's tests under Wine
#        scripts/port-tests.sh rcu                   crates/rcu-model, clippy and the loom models
#        scripts/port-tests.sh corpus [--subset] DIR ORACLE RESULTS [WRITER]
#                                                    build bcw and bcw.exe, then corpus.py check
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WINDOWS=x86_64-pc-windows-gnu
# `wine`, not `wine64`: Debian and Ubuntu ship no /usr/bin/wine64.
export WINEDEBUG=${WINEDEBUG:--all} CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=${CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER:-wine}

usage() { sed -n 's/^# usage: /usage: /p; s/^#       /      /p' "$0" >&2; exit 2; }

lint_and_test() {
  cd "$ROOT/crates/$1"
  cargo clippy --locked --all-targets -- -D warnings
  cargo test --locked
}

[ $# -gt 0 ] || usage
mode=$1
shift
# The skips are docs/gaps.md G17; --exact, so that any other failing test still fails.
case "$mode" in
  native)
    cd "$ROOT/bcachefs-tools"
    cargo test --locked "$@" -- --exact \
      --skip backtrace_test::backtrace_current --skip backtrace_test::backtrace_other_thread
    ;;
  wine)
    cd "$ROOT/bcachefs-tools"
    cargo test --locked --target "$WINDOWS" -p bcachefs-kernel -- \
      --test-threads=1 --exact --skip locking::seqlock::tests::no_torn_reads
    "$ROOT/scripts/console-test.sh"
    ;;
  bcw) lint_and_test bcw ;;
  bcw-wine)
    cd "$ROOT/crates/bcw"
    cargo test --locked --target "$WINDOWS"
    ;;
  rcu) lint_and_test rcu-model ;;
  corpus)
    subset=()
    if [ "${1:-}" = --subset ]; then subset=(--subset); shift; fi
    [ $# -ge 3 ] || usage
    dir=$1 oracle=$2 results=$3
    shift 3
    (cd "$ROOT/crates/bcw" && cargo build --locked && cargo build --locked --release --target "$WINDOWS")
    target=${CARGO_TARGET_DIR:-$ROOT/crates/bcw/target}
    python3 -I "$ROOT/scripts/corpus/corpus.py" check "${subset[@]}" "$dir" "$oracle" \
      "$target/debug/bcw" "$target/$WINDOWS/release/bcw.exe" "$results" "$@"
    ;;
  *) usage ;;
esac
