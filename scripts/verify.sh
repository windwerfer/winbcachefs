#!/bin/bash
# Supervisor gate after a Claude session. Never touches real devices.
# usage: scripts/verify.sh [phase]
#   phase 0: hygiene + our tooling gate, and the port's windows-gnu check
#   phase 1: phase 0 plus engine tests (native, Wine), the bcw front end, the
#            RCU's loom models, the fuzz harness's tests, the corpus
#            differential test and the hostile corpus (needs the port and the Linux oracle; images under
#            /var/tmp, never the repository)
#   phase 2 needs a Windows VM and is refused on the cloud box
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PHASE=${1:-0}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}
export GIT_PAGER=cat GIT_EDITOR=true
cd "$ROOT"
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"

fail() { echo "verify: $*" >&2; exit 1; }

cargo xtask verify --phase "$PHASE"
cargo xtask ci
# the pinned bcachefs-test-images checkout (CORPUS): the corpus scripts and their tests take it from BCW_CORPUS
use_corpus || fail "no bcachefs-test-images checkout at the CORPUS pin (scripts/corpus-fetch.sh)"
echo "verify: bcachefs-test-images $(corpus_short) at $BCW_CORPUS"
python3 -I scripts/pycover.py "$(mktemp -t coverage-python.XXXXXX.xml)" \
  || fail "the Python script tests failed"
# .devcontainer/ is kept outside the repository (88dd981), beside the main checkout
DEVCONTAINER=${BCW_DEVCONTAINER:-$ROOT/../.devcontainer}
if [[ -x "$DEVCONTAINER/host/test-nvme-testdrive.sh" ]]; then
  "$DEVCONTAINER/host/test-nvme-testdrive.sh" || fail "the NVMe test drive's script tests failed"
else
  echo "verify: no $DEVCONTAINER/host/test-nvme-testdrive.sh (set BCW_DEVCONTAINER); its tests skipped (not faked)"
fi

case "$PHASE" in
  0)
    if [[ -f bcachefs-tools/Cargo.toml ]]; then
      (cd bcachefs-tools && cargo check --locked --target x86_64-pc-windows-gnu -p bcachefs-kernel) \
        || fail "windows-gnu check of bcachefs-kernel failed"
      echo "verify: windows-gnu bcachefs-kernel check passed"
    else
      echo "verify: bcachefs-tools/ not present; port checks skipped (not faked)"
    fi
    ;;
  1)
    [[ -f bcachefs-tools/Cargo.toml ]] || fail "phase 1 needs bcachefs-tools/ (scripts/apply-patches.sh)"
    ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
    IMAGES=${BCW_IMAGES:-/var/tmp/bcw/images/corpus}
    [[ -x "$ORACLE" ]] || fail "no Linux oracle at $ORACLE (docs/development.md: build pure upstream at the pin)"
    scripts/port-tests.sh native || fail "native engine and tools tests failed"
    scripts/port-tests.sh wine || fail "engine tests or the console test under Wine failed"
    scripts/port-tests.sh bcw || fail "front end (crates/bcw) failed"
    scripts/port-tests.sh bcw-wine || fail "front end (crates/bcw) under Wine failed"
    scripts/port-tests.sh rcu || fail "the loom models of the RCU (crates/rcu-model) failed"
    scripts/port-tests.sh fuzz || fail "the fuzz crate (fuzz/) failed"
    mkdir -p "$IMAGES"
    # the lz4 and gzip rows' writer: the pin plus bcachefs-test-images' writer/writer-fix.patch (G6)
    WRITER=$(build_writer "$BCW_CORPUS") || fail "corpus writer did not build (bcachefs-test-images writer/build-writer.sh)"
    # the snapshot and damaged rows' fixture writer, bc-fixture, against our bcachefs-tools/
    FIXTURE=$(build_fixture "$BCW_CORPUS" "$ORACLE") || fail "bc-fixture did not build (bcachefs-test-images fixture/build.sh)"
    scripts/port-tests.sh corpus "$IMAGES" "$ORACLE" scorecard/corpus-results.toml "$WRITER" "$FIXTURE" \
      || fail "differential test failed (scripts/port-tests.sh corpus)"
    python3 -I scripts/corpus/corpus.py hostile "$IMAGES" \
        "$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe" scorecard/hostile-results.toml \
      || fail "hostile corpus: a crash, a hang or a wrong answer (scripts/corpus/corpus.py hostile)"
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
