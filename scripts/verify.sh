#!/bin/bash
# Supervisor gate after a Claude session. Never touches real devices.
# usage: scripts/verify.sh [phase]
#   phase 0: hygiene + our tooling gate; port spike check is informational
#   phase 1: phase 0 plus the Windows image reader under Wine (needs the port)
#   phase 2 needs a Windows VM and is refused on the cloud box
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PHASE=${1:-0}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}
export GIT_PAGER=cat GIT_EDITOR=true
cd "$ROOT"

fail() { echo "verify: $*" >&2; exit 1; }

cargo xtask verify --phase "$PHASE"
cargo xtask ci

case "$PHASE" in
  0)
    if [ -f bcachefs-tools/Cargo.toml ]; then
      if (cd bcachefs-tools && cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel); then
        echo "verify: windows-gnu bcachefs-kernel check passed"
      else
        echo "verify: windows-gnu check failed (expected during the spike; record it in HANDOFF)"
      fi
    else
      echo "verify: bcachefs-tools/ not present; port checks skipped (not faked)"
    fi
    ;;
  1)
    [ -f bcachefs-tools/Cargo.toml ] || fail "phase 1 needs bcachefs-tools/"
    (cd bcachefs-tools && cargo test --target x86_64-pc-windows-gnu -- --test-threads=1) \
      || fail "phase 1 cargo test (Wine runner) failed"
    ;;
  2)
    fail "phase 2 needs a Windows VM; not run on the cloud box"
    ;;
  *)
    fail "unknown phase $PHASE"
    ;;
esac

echo "verify: ok (phase $PHASE)"
