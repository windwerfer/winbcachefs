#!/bin/bash
# Safety wrapper: prints the whitelisted test drive. Every destructive test must take its
# device path from here, never from a hand-typed /dev/sdX.
#   ./testdrive.sh          -> info
#   DEV=$(./testdrive.sh path)
set -e
T="${TESTDRIVE:-/host-dev/bcachefs-test}"
if [ ! -e "$T" ]; then
    echo "no test drive: $T missing (plugged in? udev rule installed on host?)" >&2; exit 1
fi
REAL=$(readlink -f "$T")
if [ ! -w "$REAL" ]; then
    echo "$REAL exists but is not writable for $(id -un) - udev rule not applied?" >&2; exit 1
fi
if [ "${1:-}" = "path" ]; then echo "$REAL"; exit 0; fi
echo "test drive: $T -> $REAL"
lsblk -o NAME,SIZE,MODEL,SERIAL,TRAN,FSTYPE "$REAL" 2>/dev/null || true
