#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Builds the Windows 11 test VM from the pinned ISO, unattended, and saves the snapshot `clean`
# once key login over ssh works. Writes only under $WINVM_DIR. See docs/agents/winvm.md.
# usage: scripts/winvm/create.sh [--force]   --force replaces an existing VM in $WINVM_DIR
#        scripts/winvm/create.sh --resume    waits for an install whose create.sh was stopped, and finishes it
source "$(dirname "$0")/lib.sh"

INSTALL_TIMEOUT=${WINVM_INSTALL_TIMEOUT:-10800}
BOOT_KEY_SECONDS=30
PROGRESS_SECONDS=300

# finish: wait until the install's first-logon script is done, then shut down and save `clean`.
finish() {
  local started next_report minutes
  started=$(cat "$WINVM_DIR/create.started")
  ready() { vm_ssh 'type C:\bcw-setup.done' >/dev/null 2>&1; }
  next_report=$((EPOCHSECONDS + PROGRESS_SECONDS))
  until ready; do
    running || die "QEMU exited during the install"
    [[ $((EPOCHSECONDS - started)) -lt "$INSTALL_TIMEOUT" ]] ||
      die "no ssh login after ${INSTALL_TIMEOUT}s; scripts/winvm/screen.sh shows the screen"
    if [[ "$EPOCHSECONDS" -ge "$next_report" ]]; then
      echo "winvm: still installing, $(((EPOCHSECONDS - started) / 60)) min"
      next_report=$((EPOCHSECONDS + PROGRESS_SECONDS))
    fi
    sleep 20
  done
  minutes=$(((EPOCHSECONDS - started) / 60))
  echo "winvm: first ssh login after $minutes min"
  vm_ssh ver
  echo "installed $(date -u +%FT%TZ), first ssh login after $minutes min" >>"$WINVM_DIR/create.log"
  "$WINVM/stop.sh"
  "$WINVM/snapshot.sh" save clean
  echo "winvm: done; scripts/winvm/start.sh boots it"
}

force=
case ${1:-} in
  --force) force=1 ;;
  --resume)
    [[ -f "$WINVM_DIR/create.started" ]] && running || die "no install is running"
    finish
    exit 0
    ;;
  '') ;;
  *) die "usage: create.sh [--force|--resume]" ;;
esac

running && die "the VM is running; scripts/winvm/stop.sh first"
if [[ -e "$DISK" ]]; then
  [[ -n "$force" ]] || die "$DISK exists; --force replaces the VM and its snapshots"
  rm -rf -- "$DISK" "$VARS" "$TPM_STATE" "$SNAPSHOTS" "$UNATTEND_DIR" "$KNOWN_HOSTS"
fi
check_lock windows-iso virtio-win-iso openssh-msi
mkdir -p "$WINVM_DIR" "$UNATTEND_DIR"
chmod 700 "$WINVM_DIR"

[[ -f "$KEY" ]] || ssh-keygen -q -t ed25519 -N '' -C winvm -f "$KEY"
python3 -I -c 'import secrets; print(secrets.token_urlsafe(18))' >"$WINVM_DIR/password"
chmod 600 "$WINVM_DIR/password"
sed "s/@PASSWORD@/$(cat "$WINVM_DIR/password")/g" "$WINVM/unattend/autounattend.xml.in" \
  >"$UNATTEND_DIR/autounattend.xml"
cp "$WINVM/unattend/bcw-setup.ps1" "$UNATTEND_DIR/"
cp "$KEY.pub" "$UNATTEND_DIR/authorized_keys"
cp "$(lock_path openssh-msi)" "$UNATTEND_DIR/OpenSSH-Win64.msi"

qemu-img create -q -f qcow2 "$DISK" "$WINVM_DISK_SIZE"
cp "$OVMF_VARS" "$VARS"
rm -f "$KNOWN_HOSTS"

echo "$EPOCHSECONDS" >"$WINVM_DIR/create.started"
echo "winvm: installing; log in $WINVM_DIR/create.log"
echo "create $(date -u +%FT%TZ)" >>"$WINVM_DIR/create.log"
start_vm \
  -drive file="$(lock_path windows-iso)",if=none,id=cd0,media=cdrom,readonly=on \
  -device ide-cd,drive=cd0,bus=ide.1,bootindex=0 \
  -drive file=fat:16:"$UNATTEND_DIR",if=none,id=unattend,format=raw,readonly=on \
  -device qemu-xhci,id=xhci -device usb-storage,bus=xhci.0,drive=unattend,removable=on
# The ISO's boot loader waits for a key ("Press any key to boot from CD or DVD").
qmp keys "$BOOT_KEY_SECONDS" spc
finish
