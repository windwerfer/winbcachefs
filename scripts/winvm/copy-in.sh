#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Copies files into the Windows 11 test VM. DEST is a Windows path, as scp writes it: C:/bcw/
# usage: scripts/winvm/copy-in.sh SOURCE... DEST
source "$(dirname "$0")/lib.sh"

[[ $# -ge 2 ]] || die "usage: copy-in.sh SOURCE... DEST"
running || die "not running; scripts/winvm/start.sh"
mapfile -t opts < <(scp_opts)
scp "${opts[@]}" -r -- "${@:1:$#-1}" "$WINVM_USER@127.0.0.1:${!#}"
