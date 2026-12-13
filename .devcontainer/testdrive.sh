#!/bin/bash
# Safety wrapper: lists the whitelisted test partitions. Every destructive test must take its
# device paths from here, never from a hand-typed /dev/sdX.
#   ./testdrive.sh            -> info
#   ./testdrive.sh path       -> all test partitions, one per line
#   ./testdrive.sh path 2     -> /dev/bcachefs-test2
set -e
shopt -s nullglob
PARTS=(/dev/bcachefs-test[0-9]*)
if [ ${#PARTS[@]} -eq 0 ]; then
    echo "no test partitions: /dev/bcachefs-testN missing (card in? host/install-testdrive.sh run? container rebuilt?)" >&2; exit 1
fi
for p in "${PARTS[@]}"; do
    [ -b "$p" ] && [ -w "$p" ] || { echo "$p is not a writable block device for $(id -un)" >&2; exit 1; }
done
if [ "${1:-}" = "path" ]; then
    if [ -n "${2:-}" ]; then
        p=/dev/bcachefs-test$2
        [ -b "$p" ] || { echo "no test partition $2" >&2; exit 1; }
        echo "$p"
    else
        printf '%s\n' "${PARTS[@]}"
    fi
    exit 0
fi
echo "test partitions (${#PARTS[@]}):"
lsblk -o NAME,SIZE,FSTYPE,LABEL "${PARTS[@]}" 2>/dev/null || printf '  %s\n' "${PARTS[@]}"
if [ -d /vm ] && [ -w /vm ]; then df -h /vm | tail -1 | awk '{print "vm folder /vm: " $4 " free of " $2}'; fi
