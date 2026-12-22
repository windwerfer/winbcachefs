#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The only way to a real device (AGENTS.md 1.1): the whitelisted test partitions, named N (the SD
# card's) or nvmeN (the NVMe drive's), their paths from testdrive.sh in $BCW_DEVCONTAINER (default
# ../.devcontainer, outside the repository). Formatting one ERASES it. Never takes a device path.
# usage: scripts/realdev.sh run [--full-hash] [CASE]...  format, read with bcw.exe, compare (default: every case)
#        scripts/realdev.sh run --on nvme1,nvme2,nvme3 ...  on these partitions, not the SD card's; nothing recorded
#        scripts/realdev.sh prepare-nvme [--dry-run] OUT   the NVMe drive's 4 partitions ERASED into the 4K
#                                                        test's filesystems (asks first), their manifests to OUT
#        scripts/realdev.sh path NAME...                 the checked paths of test partitions
#        scripts/realdev.sh selftest                     the refusals; touches no device
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"
TESTDRIVE=${BCW_DEVCONTAINER:-$ROOT/../.devcontainer}/testdrive.sh

die() { echo "realdev: $*" >&2; exit 1; }

# $1 is a path testdrive.sh lists, itself the device node, and a partition of a USB disk.
guard() {
    local p=$1 node list
    case $p in
      /dev/bcw-hot/*) list=(path nvme) ;;
      *) list=(path) ;;
    esac
    [[ $p =~ ^/dev/(bcachefs-test|bcw-hot/nvme)[0-9]+$ ]] || die "$p: not a test partition (/dev/bcachefs-testN, /dev/bcw-hot/nvmeN)"
    grep -qxF -- "$p" <<<"$("$TESTDRIVE" "${list[@]}")" || die "$p: not listed by $TESTDRIVE"
    [[ "$(readlink -f -- "$p")" = "$p" ]] || die "$p: a symlink to $(readlink -f -- "$p"), not the passed-in node"
    [[ -b "$p" ]] || die "$p: not a block device"
    node=$(stat -c '%Hr:%Lr' -- "$p")
    [[ -f "/sys/dev/block/$node/partition" ]] || die "$p: device $node is not a partition"
    # the node keeps its number when the card is pulled; another disk may then answer to it
    [[ $(readlink -f "/sys/dev/block/$node") == */usb* ]] || die "$p: device $node is not on USB"
}

paths() {
    local n p
    [[ $# -gt 0 ]] || die "which test partitions? give their names (N or nvmeN)"
    for n in "$@"; do
        [[ $n =~ ^(nvme)?[0-9]+$ ]] || die "$n: a test partition's name (N or nvmeN), not a path"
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
    ln -s /dev/bcachefs-test2 "$tmp/bcachefs-test2"
    ln -s /dev/null "$tmp/nvme1"
    touch "$tmp/file"
    for p in /dev/sda /dev/null "$tmp/link" "$tmp/bcachefs-test2" "$tmp/file" /dev/bcachefs-test \
             /dev/bcachefs-test999 /dev/bcachefs-test2/../sda "" \
             /dev/sdb /dev/sdb1 /dev/nvme1 /dev/nvme0n1 /dev/bcw-hot /dev/bcw-hot/nvme /dev/bcw-hot/nvme999 \
             /dev/bcw-hot/sdb /dev/bcw-hot/2 /dev/bcw-hot/bcachefs-test2 /dev/bcw-hot/../bcachefs-test2 \
             /dev/bcw-hot/nvme1/../../sdb /dev/bcachefs-nvme1 "$tmp/nvme1" /tmp/bcw-hot/nvme1; do
        refuses guard "$p"
    done
    for n in /dev/sda /dev/bcachefs-test2 999 ../sda "2 3" "" \
             nvme nvme999 nvme2/../sda /dev/bcw-hot/nvme1 nvme/dev/bcachefs-test2 nvmetest2 testnvme1 "nvme1 nvme2"; do
        refuses paths "$n"
    done
    refuses paths
    refuses paths 2 999
    refuses paths 2 nvme999
    echo "realdev: selftest ok"
}

[[ -e /run/.containerenv ]] || [[ -e /.dockerenv ]] || die "runs only in the dev container"
[[ -x "$TESTDRIVE" ]] || die "no $TESTDRIVE (set BCW_DEVCONTAINER)"

# The Linux oracle, bcw for Linux built, and the lock every writer to a test partition holds.
setup() {
    export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}
    ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
    [[ -x "$ORACLE" ]] || die "no Linux oracle at $ORACLE (docs/development.md)"
    (cd "$ROOT/crates/bcw" && cargo build --locked)
    use_corpus || die "no bcachefs-test-images checkout at the CORPUS pin: its bti makes the cases' trees"
    mkdir -p /var/tmp/bcw/realdev
    exec 9>/var/tmp/bcw/realdev/lock
    flock -n 9 || die "another run is using the test partitions"
}

case "${1:-}" in
  path) shift; paths "$@" ;;
  selftest) selftest ;;
  prepare-nvme)
    shift
    setup
    exec python3 -I "$ROOT/scripts/corpus/prepare_nvme.py" /var/tmp/bcw/nvme-prepare "$ORACLE" \
        "$CARGO_TARGET_DIR/debug/bcw" "$@"
    ;;
  run)
    shift
    setup
    export WINEDEBUG=${WINEDEBUG:--all} WINEPREFIX=${WINEPREFIX:-/var/tmp/bcw/wineprefix}
    WRITER=$(build_writer "$BCW_CORPUS")
    (cd "$ROOT/crates/bcw" && cargo build --locked --release --target x86_64-pc-windows-gnu)
    exec python3 -I "$ROOT/scripts/corpus/realdev.py" /var/tmp/bcw/realdev "$ORACLE" "$WRITER" \
        "$CARGO_TARGET_DIR/debug/bcw" "$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe" \
        "$ROOT/scorecard/realdev-results.toml" "$@"
    ;;
  *) sed -n '6,11s/^# //p' "$0" >&2; exit 2 ;;
esac
