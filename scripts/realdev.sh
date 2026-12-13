#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The only way to a real device (AGENTS.md 1.1): the whitelisted test partitions, named by number,
# their paths from .devcontainer/testdrive.sh. Formatting one ERASES it. Never takes a device path.
# usage: scripts/realdev.sh run [--full-hash] [CASE]...  format, read with bcw.exe, compare (default: every case)
#        scripts/realdev.sh path N...                    the checked paths of test partitions N...
#        scripts/realdev.sh selftest                     the refusals; touches no device
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TESTDRIVE=$ROOT/.devcontainer/testdrive.sh

die() { echo "realdev: $*" >&2; exit 1; }

# $1 is a path testdrive.sh lists, itself the device node, and a partition of a USB disk.
guard() {
    local p=$1 node
    [[ $p =~ ^/dev/bcachefs-test[0-9]+$ ]] || die "$p: not a test partition (/dev/bcachefs-testN)"
    "$TESTDRIVE" path | grep -qxF -- "$p" || die "$p: not listed by .devcontainer/testdrive.sh"
    [ "$(readlink -f -- "$p")" = "$p" ] || die "$p: a symlink to $(readlink -f -- "$p"), not the passed-in node"
    [ -b "$p" ] || die "$p: not a block device"
    node=$(stat -c '%Hr:%Lr' -- "$p")
    [ -f "/sys/dev/block/$node/partition" ] || die "$p: device $node is not a partition"
    # the node keeps its number when the card is pulled; another disk may then answer to it
    [[ $(readlink -f "/sys/dev/block/$node") == */usb* ]] || die "$p: device $node is not on USB"
}

paths() {
    local n p
    [ $# -gt 0 ] || die "which test partitions? give their numbers"
    for n in "$@"; do
        [[ $n =~ ^[0-9]+$ ]] || die "$n: a test partition's number, not a path"
        p=$("$TESTDRIVE" path "$n") || die "no test partition $n"
        guard "$p"
        echo "$p"
    done
}

refuses() {
    if ("$@") >/dev/null 2>&1; then die "selftest: accepted: $*"; fi
    echo "refused: $*"
}

selftest() {
    tmp=$(mktemp -d) # global: the trap outlives this function
    trap 'rm -rf "$tmp"' EXIT
    ln -s /dev/null "$tmp/link"
    ln -s "$("$TESTDRIVE" path | head -1)" "$tmp/bcachefs-test2"
    touch "$tmp/file"
    for p in /dev/sda /dev/null "$tmp/link" "$tmp/bcachefs-test2" "$tmp/file" /dev/bcachefs-test \
             /dev/bcachefs-test999 /dev/bcachefs-test2/../sda ""; do
        refuses guard "$p"
    done
    for n in /dev/sda /dev/bcachefs-test2 999 ../sda "2 3" ""; do
        refuses paths "$n"
    done
    refuses paths
    refuses paths 2 999
    echo "realdev: selftest ok"
}

[ -e /run/.containerenv ] || [ -e /.dockerenv ] || die "runs only in the dev container"
[ -x "$TESTDRIVE" ] || die "no $TESTDRIVE"

case "${1:-}" in
  path) shift; paths "$@" ;;
  selftest) selftest ;;
  run)
    shift
    export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}
    export WINEDEBUG=${WINEDEBUG:--all} WINEPREFIX=${WINEPREFIX:-/var/tmp/bcw/wineprefix}
    ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
    [ -x "$ORACLE" ] || die "no Linux oracle at $ORACLE (docs/development.md)"
    WRITER=$("$ROOT/scripts/corpus/build-writer.sh")
    (cd "$ROOT/crates/bcw" && cargo build --locked && cargo build --locked --release --target x86_64-pc-windows-gnu)
    mkdir -p /var/tmp/bcw/realdev
    exec 9>/var/tmp/bcw/realdev/lock
    flock -n 9 || die "another run is using the test partitions"
    exec python3 -I "$ROOT/scripts/corpus/realdev.py" /var/tmp/bcw/realdev "$ORACLE" "$WRITER" \
        "$CARGO_TARGET_DIR/debug/bcw" "$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe" \
        "$ROOT/scorecard/realdev-results.toml" "$@"
    ;;
  *) sed -n '4,8s/^# //p' "$0" >&2; exit 2 ;;
esac
