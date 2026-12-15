#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Snapshots of the stopped Windows 11 test VM: a qcow2 internal snapshot of the disk, and copies of
# the UEFI variables and the TPM state beside it, so that a restore brings back all three.
# usage: scripts/winvm/snapshot.sh save|restore|delete NAME
#        scripts/winvm/snapshot.sh list
source "$(dirname "$0")/lib.sh"

need_created
case ${1:-}:${2:-} in
  list:) qemu-img snapshot -l "$DISK"; exit 0 ;;
  save:?*|restore:?*|delete:?*) ;;
  *) die "usage: snapshot.sh save|restore|delete NAME, or snapshot.sh list" ;;
esac
name=$2
[[ $name =~ ^[A-Za-z0-9_-]+$ ]] || die "$name: a snapshot name is letters, digits, - and _"
running && die "the VM is running; scripts/winvm/stop.sh first"
side=$SNAPSHOTS/$name
case $1 in
  save)
    [[ -e "$side" ]] && die "snapshot $name exists; delete it first"
    mkdir -p "$side"
    cp "$VARS" "$side/vars.fd"
    cp -r "$TPM_STATE" "$side/tpm"
    qemu-img snapshot -c "$name" "$DISK"
    ;;
  restore)
    [[ -d "$side" ]] || die "no snapshot $name"
    qemu-img snapshot -a "$name" "$DISK"
    cp "$side/vars.fd" "$VARS"
    rm -rf -- "$TPM_STATE"
    cp -r "$side/tpm" "$TPM_STATE"
    ;;
  delete)
    [[ -d "$side" ]] || die "no snapshot $name"
    qemu-img snapshot -d "$name" "$DISK"
    rm -rf -- "$side"
    ;;
esac
echo "winvm: $1 $name"
