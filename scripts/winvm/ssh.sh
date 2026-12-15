#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# ssh into the Windows 11 test VM as bcw (an administrator; the shell is cmd.exe).
# usage: scripts/winvm/ssh.sh [COMMAND...]
source "$(dirname "$0")/lib.sh"

running || die "not running; scripts/winvm/start.sh"
vm_ssh "$@"
