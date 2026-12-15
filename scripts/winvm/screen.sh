#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Saves the VM's screen as a PNG, to see what an install or a boot is waiting for.
# usage: scripts/winvm/screen.sh [FILE]   default $WINVM_DIR/screen.png
source "$(dirname "$0")/lib.sh"

out=$(realpath -m -- "${1:-$WINVM_DIR/screen.png}")
running || die "not running"
qmp screendump "{\"filename\": \"$out\", \"format\": \"png\"}" >/dev/null
echo "$out"
