#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Whether the Windows 11 test VM exists, runs, and answers on ssh. Exit 0 only when ssh answers.
source "$(dirname "$0")/lib.sh"

[[ -f "$DISK" ]] || { echo "winvm: no VM in $WINVM_DIR"; exit 1; }
echo "winvm: disk $DISK ($(du -h "$DISK" | cut -f1) used)"
qemu-img snapshot -U -l "$DISK" | sed 's/^/winvm:   /'
running || { echo "winvm: not running"; exit 1; }
echo "winvm: running, pid $(cat "$QEMU_PID"), $(qmp query-status)"
if vm_ssh exit >/dev/null 2>&1; then
  echo "winvm: ssh answers on 127.0.0.1:$WINVM_SSH_PORT"
else
  echo "winvm: ssh does not answer"
  exit 1
fi
