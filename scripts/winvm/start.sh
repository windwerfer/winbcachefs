#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Boots the Windows 11 test VM headless from its disk and waits until ssh answers.
# usage: scripts/winvm/start.sh [--no-wait] [--usb-disk FILE]...
#   --usb-disk FILE   FILE, a raw image, as a read-only USB disk (QEMU's usb-storage on an xHCI controller):
#                     Windows sees a USB drive it cannot write to; QEMU refuses any write
source "$(dirname "$0")/lib.sh"

BOOT_TIMEOUT=${WINVM_BOOT_TIMEOUT:-600}

wait=1 extra=() n=0
while [[ $# -gt 0 ]]; do
  case $1 in
    --no-wait) wait=0 ;;
    --usb-disk)
      [[ $# -ge 2 && -f "$2" && "$2" != *,* ]] || die "--usb-disk needs an image file (no comma in its path: QEMU splits there)"
      [[ $n -gt 0 ]] || extra+=(-device qemu-xhci,id=xhci)
      extra+=(-drive "file=$(realpath -- "$2"),if=none,id=usb$n,format=raw,readonly=on"
              -device "usb-storage,bus=xhci.0,drive=usb$n,removable=off")
      n=$((n + 1))
      shift ;;
    *) die "usage: start.sh [--no-wait] [--usb-disk FILE]..." ;;
  esac
  shift
done
start_vm "${extra[@]}"
echo "winvm: started (pid $(cat "$QEMU_PID")), ssh on 127.0.0.1:$WINVM_SSH_PORT"
[[ "$wait" -eq 1 ]] || exit 0
ssh_up() { vm_ssh exit >/dev/null 2>&1; }
wait_for "$BOOT_TIMEOUT" ssh_up || die "no ssh login after ${BOOT_TIMEOUT}s; scripts/winvm/screen.sh shows the screen"
echo "winvm: ssh is up after ${SECONDS}s"
