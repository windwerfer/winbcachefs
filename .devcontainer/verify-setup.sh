#!/bin/bash
ok(){ printf "  [x] %s\n" "$1"; }; no(){ printf "  [ ] %s\n" "$1"; }
c(){ if eval "$2" >/dev/null 2>&1; then ok "$1"; else no "$1"; fi; }
source "$HOME/.cargo/env" 2>/dev/null
echo "bcachefs workbench check"
c "cargo"                         "command -v cargo"
c "rust target windows-gnu"       "rustup target list --installed | grep -q x86_64-pc-windows-gnu"
c "mingw (x86_64-w64-mingw32-gcc)" "command -v x86_64-w64-mingw32-gcc"
c "wine"                          "command -v wine"
c "qemu + /dev/kvm usable"        "command -v qemu-system-x86_64 && test -w /dev/kvm"
c "/dev/fuse usable"              "test -w /dev/fuse"
c "at least two test partitions" "test \$(ls /dev/bcachefs-test[0-9]* 2>/dev/null | wc -l) -ge 2"
c "VM folder /vm writable"        "test -w /vm"
c "bcachefs-tools checkout"       "test -d bcachefs-tools/.git"
c "whitelisted test drive"        "bash .devcontainer/testdrive.sh path"
