#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Copies one file or directory out of the Windows 11 test VM. SOURCE is a Windows path: C:/bcw/out.txt
# usage: scripts/winvm/copy-out.sh SOURCE DEST
source "$(dirname "$0")/lib.sh"

[[ $# -eq 2 ]] || die "usage: copy-out.sh SOURCE DEST"
running || die "not running; scripts/winvm/start.sh"
mapfile -t opts < <(scp_opts)
scp "${opts[@]}" -r -- "$WINVM_USER@127.0.0.1:$1" "$2"
