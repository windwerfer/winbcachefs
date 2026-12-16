# shellcheck shell=bash
# SPDX-License-Identifier: GPL-2.0
# What the Windows 11 test VM's scripts share: where its files live and how QEMU and swtpm start.
# Everything the VM writes is under $WINVM_DIR (default /vm/winvm), never in the repository.

set -euo pipefail
WINVM=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
WINVM_DIR=${WINVM_DIR:-/vm/winvm}
WINVM_MEM=${WINVM_MEM:-4096}
WINVM_CPUS=${WINVM_CPUS:-2}
WINVM_SSH_PORT=${WINVM_SSH_PORT:-2222}
WINVM_MEM_MAX=6144
WINVM_DISK_SIZE=80G
WINVM_USER=bcw

OVMF_CODE=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
OVMF_VARS=/usr/share/OVMF/OVMF_VARS_4M.ms.fd

DISK=$WINVM_DIR/disk.qcow2
VARS=$WINVM_DIR/vars.fd
TPM_STATE=$WINVM_DIR/tpm
SNAPSHOTS=$WINVM_DIR/snapshots
KEY=$WINVM_DIR/id_ed25519
KNOWN_HOSTS=$WINVM_DIR/known_hosts
QMP_SOCK=$WINVM_DIR/qmp.sock
TPM_SOCK=$WINVM_DIR/swtpm.sock
QEMU_PID=$WINVM_DIR/qemu.pid
SWTPM_PID=$WINVM_DIR/swtpm.pid
UNATTEND_DIR=$WINVM_DIR/unattend

die() { echo "winvm: $*" >&2; exit 1; }

qmp() { python3 -I "$WINVM/qmp.py" "$QMP_SOCK" "$@"; }

running() { [[ -f "$QEMU_PID" ]] && kill -0 "$(cat "$QEMU_PID")" 2>/dev/null; }

need_created() { [[ -f "$DISK" ]] && [[ -f "$VARS" ]] || die "no VM in $WINVM_DIR: run scripts/winvm/create.sh"; }

# lock_path NAME: the path the lock file pins for NAME.
lock_path() {
  local path
  path=$(awk -v n="$1" '$1 == n { print $2 }' "$WINVM/winvm.lock")
  [[ -n "$path" ]] || die "winvm.lock has no entry $1"
  printf '%s\n' "$path"
}

# check_lock NAME...: each named file of winvm.lock exists and has its pinned SHA-256.
check_lock() {
  local name path sum actual
  for name; do lock_path "$name" >/dev/null; done
  while read -r name path sum; do
    case $name in ''|'#'*) continue ;; esac
    [[ " $* " == *" $name "* ]] || continue
    [[ -f "$path" ]] || die "$name: $path is missing (see docs/agents/winvm.md)"
    echo "winvm: checking $path"
    actual=$(sha256sum -- "$path" | cut -d' ' -f1)
    [[ "$actual" = "$sum" ]] || die "$name: $path has SHA-256 $actual, winvm.lock pins $sum"
  done <"$WINVM/winvm.lock"
}

# start_vm [QEMU ARG]...: swtpm, then QEMU in the background; extra arguments add devices.
start_vm() {
  need_created
  running && die "already running (pid $(cat "$QEMU_PID"))"
  [[ "$WINVM_MEM" =~ ^[0-9]+$ && "$WINVM_MEM" -le "$WINVM_MEM_MAX" ]] || die "WINVM_MEM=$WINVM_MEM: at most $WINVM_MEM_MAX MiB on this box"
  [[ -w /dev/kvm ]] || die "/dev/kvm is not usable"
  rm -f "$TPM_SOCK" "$QMP_SOCK"
  mkdir -p "$TPM_STATE"
  swtpm socket --tpm2 --tpmstate dir="$TPM_STATE" --ctrl type=unixio,path="$TPM_SOCK" \
    --terminate --daemon --pid file="$SWTPM_PID" --log file="$WINVM_DIR/swtpm.log"
  wait_for 10 test -S "$TPM_SOCK" || die "swtpm did not open $TPM_SOCK (see $WINVM_DIR/swtpm.log)"
  qemu-system-x86_64 -name winvm -machine q35,accel=kvm,smm=on \
    -global driver=cfi.pflash01,property=secure,value=on \
    -cpu host,hv_relaxed,hv_spinlocks=0x1fff,hv_vapic,hv_time -smp "$WINVM_CPUS" -m "$WINVM_MEM" \
    -drive if=pflash,format=raw,unit=0,readonly=on,file="$OVMF_CODE" \
    -drive if=pflash,format=raw,unit=1,file="$VARS" \
    -chardev socket,id=chrtpm,path="$TPM_SOCK" -tpmdev emulator,id=tpm0,chardev=chrtpm \
    -device tpm-tis,tpmdev=tpm0 \
    -drive file="$DISK",if=none,id=disk0,format=qcow2,discard=unmap,detect-zeroes=unmap \
    -device ide-hd,drive=disk0,bus=ide.0,bootindex=1 \
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:"$WINVM_SSH_PORT"-:22 -device e1000e,netdev=net0 \
    -rtc base=utc -display none -qmp unix:"$QMP_SOCK",server=on,wait=off \
    -pidfile "$QEMU_PID" -daemonize "$@"
}

# wait_for SECONDS COMMAND...: true once COMMAND succeeds, false when SECONDS pass first.
wait_for() {
  local deadline=$((SECONDS + $1))
  shift
  until "$@"; do
    [[ "$SECONDS" -lt "$deadline" ]] || return 1
    sleep 1
  done
}

# Options ssh and scp share; the port is -p for one and -P for the other. ConnectTimeout covers the
# banner too, which the guest's sshd may take more than 10 s to send in the first minutes after boot.
common_opts() {
  printf '%s\n' -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes \
    -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$KNOWN_HOSTS" -o ConnectTimeout=60
}

scp_opts() { common_opts; printf '%s\n' -P "$WINVM_SSH_PORT"; }

vm_ssh() {
  local opts
  mapfile -t opts < <(common_opts)
  ssh "${opts[@]}" -p "$WINVM_SSH_PORT" "$WINVM_USER@127.0.0.1" "$@"
}
