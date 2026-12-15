#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Shuts the Windows 11 test VM down through ACPI and waits for QEMU to exit.
# usage: scripts/winvm/stop.sh [--force]   --force pulls the plug (QMP quit) at once
source "$(dirname "$0")/lib.sh"

SHUTDOWN_TIMEOUT=${WINVM_SHUTDOWN_TIMEOUT:-300}
POWERDOWN_REPEAT=30

running || { echo "winvm: not running"; exit 0; }
pid=$(cat "$QEMU_PID")
case ${1:-} in
  --force) qmp quit >/dev/null ;;
  '')
    gone() { ! kill -0 "$pid" 2>/dev/null; }
    deadline=$((SECONDS + SHUTDOWN_TIMEOUT))
    # Windows may miss a press while it is still booting; press again until it goes.
    until gone; do
      [[ "$SECONDS" -lt "$deadline" ]] || die "still running after ${SHUTDOWN_TIMEOUT}s; stop.sh --force pulls the plug"
      qmp system_powerdown >/dev/null || true
      wait_for "$POWERDOWN_REPEAT" gone || true
    done
    ;;
  *) die "usage: stop.sh [--force]" ;;
esac
wait_for 30 bash -c "! kill -0 $pid 2>/dev/null" || die "QEMU (pid $pid) did not exit"
rm -f "$QEMU_PID" "$QMP_SOCK"
echo "winvm: stopped"
