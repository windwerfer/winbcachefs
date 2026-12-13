#!/bin/bash
# The engine test that needs a console: echo off and back on, under Wine on a terminal of its own
# (script makes one, so this works without one, as in CI). Needs the patched bcachefs-tools/.
# usage: scripts/console-test.sh
set -euo pipefail
cd "$(dirname "$0")/../bcachefs-tools"
out=$(script -qec "cargo test --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel --lib -- \
    --ignored --exact os::sys::tests::echo_is_off_until_dropped" /dev/null </dev/null) \
  && grep -q '1 passed' <<<"$out" || { echo "$out" >&2; echo "console-test: failed" >&2; exit 1; }
echo "console-test: ok"
