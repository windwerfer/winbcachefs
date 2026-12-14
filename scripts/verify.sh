#!/bin/bash
# Supervisor gate after a Claude session. Never touches real devices.
# usage: scripts/verify.sh [phase]
#   phase 0: hygiene + our tooling gate, and the port's windows-gnu check
#   phase 1: phase 0 plus engine tests (native, Wine), the bcw front end, the
#            RCU's loom models, the corpus differential test and the hostile
#            corpus (needs the port and the Linux oracle; images under
#            /var/tmp, never the repository)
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
python3 -I scripts/corpus/test_corpus.py || fail "corpus script tests failed"
.devcontainer/host/test-nvme-testdrive.sh || fail "the NVMe test drive's script tests failed"

case "$PHASE" in
  0)
    if [ -f bcachefs-tools/Cargo.toml ]; then
      (cd bcachefs-tools && cargo check --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel) \
        || fail "windows-gnu check of bcachefs-kernel failed"
      echo "verify: windows-gnu bcachefs-kernel check passed"
    else
      echo "verify: bcachefs-tools/ not present; port checks skipped (not faked)"
    fi
    ;;
  1)
    [ -f bcachefs-tools/Cargo.toml ] || fail "phase 1 needs bcachefs-tools/ (scripts/apply-patches.sh)"
    ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
    CORPUS=${BCW_CORPUS:-/var/tmp/bcw/images/corpus}
    [ -x "$ORACLE" ] || fail "no Linux oracle at $ORACLE (docs/development.md: build pure upstream at the pin)"
    export WINEDEBUG=${WINEDEBUG:--all} CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=${CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER:-wine}
    # The same skips as CI, each in docs/gaps.md G17; --exact so any other failure fails.
    (cd bcachefs-tools && cargo test --locked -p bcachefs-kernel -- --exact \
        --skip backtrace_test::backtrace_current --skip backtrace_test::backtrace_other_thread) \
      || fail "native engine tests failed"
    (cd bcachefs-tools && cargo test --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel -- \
        --test-threads=1 --exact --skip locking::seqlock::tests::no_torn_reads) \
      || fail "engine tests under Wine failed"
    scripts/console-test.sh || fail "the console test under Wine failed"
    (cd crates/bcw && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked \
        && cargo test --locked --target x86_64-pc-windows-gnu \
        && cargo build --locked && cargo build --locked --release --target x86_64-pc-windows-gnu) \
      || fail "front end (crates/bcw) failed"
    (cd crates/rcu-model && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked) \
      || fail "the loom models of the RCU (crates/rcu-model) failed"
    mkdir -p "$CORPUS"
    # the lz4 and gzip rows' writer: the pin plus scripts/corpus/writer-fix.patch (G6)
    WRITER=$(scripts/corpus/build-writer.sh) || fail "corpus writer did not build (scripts/corpus/build-writer.sh)"
    python3 -I scripts/corpus/corpus.py check "$CORPUS" "$ORACLE" "$CARGO_TARGET_DIR/debug/bcw" \
        "$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe" scorecard/corpus-results.toml "$WRITER" \
      || fail "differential test failed (scripts/corpus/corpus.py check)"
    python3 -I scripts/corpus/corpus.py hostile "$CORPUS" \
        "$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe" scorecard/hostile-results.toml \
      || fail "hostile corpus: a crash or a hang (scripts/corpus/corpus.py hostile)"
    # the floors, against the results just written
    cargo xtask verify --phase 1
    git --no-pager diff --stat -- scorecard/corpus-results.toml scorecard/hostile-results.toml
    ;;
  2)
    fail "phase 2 needs a Windows VM; not run on the cloud box"
    ;;
  *)
    fail "unknown phase $PHASE"
    ;;
esac

echo "verify: ok (phase $PHASE)"
