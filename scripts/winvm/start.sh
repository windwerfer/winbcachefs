#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Boots the Windows 11 test VM headless from its disk and waits until ssh answers.
# usage: scripts/winvm/start.sh [--no-wait]
source "$(dirname "$0")/lib.sh"

BOOT_TIMEOUT=${WINVM_BOOT_TIMEOUT:-600}

case ${1:-} in
  --no-wait|'') ;;
  *) die "usage: start.sh [--no-wait]" ;;
esac
start_vm
echo "winvm: started (pid $(cat "$QEMU_PID")), ssh on 127.0.0.1:$WINVM_SSH_PORT"
[[ "${1:-}" = --no-wait ]] && exit 0
ssh_up() { vm_ssh exit >/dev/null 2>&1; }
wait_for "$BOOT_TIMEOUT" ssh_up || die "no ssh login after ${BOOT_TIMEOUT}s; scripts/winvm/screen.sh shows the screen"
echo "winvm: ssh is up after ${SECONDS}s"
