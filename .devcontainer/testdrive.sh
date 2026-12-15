#!/bin/bash
# Safety wrapper: lists the whitelisted test partitions. Every destructive test must take its
# device paths from here, never from a hand-typed /dev/sdX.
#   ./testdrive.sh            -> info
#   ./testdrive.sh path       -> all test partitions, one per line
#   ./testdrive.sh path 2     -> /dev/bcachefs-test2
# The second, hot-pluggable drive (docs/agents/nvme-testdrive.md) is listed only when asked for:
#   ./testdrive.sh path nvme        -> its partitions, one per line
#   ./testdrive.sh path nvme2       -> /dev/bcw-hot/nvme2
#   ./testdrive.sh nvme [--strict]  -> link, TRIM and block sizes from sysfs; opens no device.
#                                      --strict: exit 1 after a warning. Not plugged in is exit 0.
set -e
shopt -s nullglob

NVME_MODEL=MZVLB256HAHQ
NVME_DIR=/dev/bcw-hot

# Is $1, the sysfs directory of a block device, partition $2 of the NVMe test drive? By the drive and
# the partition's GPT name, so a stale node whose number went to another disk is not.
nvme_partition() {
    local d model
    d=$(readlink -f -- "$1")
    [[ $d == */usb*/* ]] && [[ -f "$d/partition" ]] && [[ -f "$d/../device/model" ]] || return 1
    read -r model < "$d/../device/model"
    [[ "$model" = "$NVME_MODEL" ]] && [[ "$(< "$d/partition")" = "$2" ]] &&
        grep -qxF -- "PARTNAME=bcw-nvme$2" "$d/uevent"
}

# Is $1 a node of partition $2 that this user may write? $3 is sysfs.
nvme_node() {
    [[ ! -L "$1" ]] && [[ -b "$1" ]] && [[ -w "$1" ]] &&
        nvme_partition "$3/dev/block/$(stat -c '%Hr:%Lr' -- "$1")" "$2"
}

nvme_paths() {
    local p found=
    for p in "$NVME_DIR"/nvme[0-9]*; do
        nvme_node "$p" "${p##*/nvme}" /sys || continue
        [[ -z "${1:-}" ]] || [[ "$p" = "$NVME_DIR/nvme$1" ]] || continue
        echo "$p"
        found=1
    done
    [[ -n "$found" ]] || { echo "no NVMe test partition ${1:-at all} in $NVME_DIR (see: testdrive.sh nvme)" >&2; return 1; }
}

# The sysfs directory of the drive, nothing when it is not plugged in. $1 is sysfs.
nvme_disk() {
    local m model d
    for m in "$1"/class/block/*/device/model; do
        read -r model < "$m" || continue
        d=$(readlink -f -- "${m%/device/model}")
        if [[ "$model" = "$NVME_MODEL" ]] && [[ $d == */usb*/* ]]; then echo "$d"; return; fi
    done
}

# $1: sysfs; $2: --strict or nothing.
nvme_check() {
    local disk usb speed mode discard parts=0 warnings=0 p n state
    warn() { echo "WARNING: $*" >&2; warnings=$((warnings + 1)); }
    disk=$(nvme_disk "$1")
    if [[ -z "$disk" ]]; then
        echo "NVMe test drive ($NVME_MODEL): not present. Plug it into a USB 3 port; no container restart is needed."
        return 0
    fi
    usb=${disk%/host*}
    speed=$(< "${usb%/*}/speed")
    mode=$(cat "$disk"/device/scsi_disk/*/provisioning_mode)
    discard=$(< "$disk/queue/discard_max_bytes")
    echo "drive:       ${disk##*/}, $NVME_MODEL, $(($(< "$disk/size") / 2097152)) GiB"
    echo "link:        $speed Mbit/s, driver $(basename "$(readlink "$usb/driver")")"
    echo "trim:        provisioning_mode $mode, discard_max_bytes $discard"
    echo "blocks:      $(< "$disk/queue/logical_block_size") B logical, $(< "$disk/queue/physical_block_size") B physical"
    echo "write cache: $(< "$disk/queue/write_cache")"
    for p in "$disk/${disk##*/}"[0-9]*; do
        n=$(< "$p/partition")
        nvme_partition "$p" "$n" || continue
        parts=$((parts + 1))
        state=ready
        nvme_node "$NVME_DIR/nvme$n" "$n" "$1" || { state="NOT USABLE"; warn "no usable node $NVME_DIR/nvme$n"; }
        echo "partition:   nvme$n, $(($(< "$p/size") / 2097152)) GiB, $NVME_DIR/nvme$n $state"
    done
    [[ "$parts" -gt 0 ]] || warn "no test partitions on it: run host/install-nvme-testdrive.sh on the host"
    [[ "$speed" -ge 5000 ]] || warn "the link is USB 2 ($speed Mbit/s): speeds mean nothing, use a USB 3 port and cable"
    [[ "$mode" = unmap ]] && [[ "$discard" -gt 0 ]] || warn "TRIM is off: replug the drive, or run the host script again"
    [[ "$warnings" -eq 0 ]] || [[ "${2:-}" != --strict ]]
}

[[ "${BASH_SOURCE[0]}" = "$0" ]] || return 0

case "${1:-}:${2:-}" in
    nvme: | nvme:--strict) nvme_check /sys "${2:-}"; exit ;;
    nvme:*) echo "usage: $0 nvme [--strict]" >&2; exit 2 ;;
    path:nvme*) nvme_paths "${2#nvme}"; exit ;;
esac

PARTS=(/dev/bcachefs-test[0-9]*)
if [[ ${#PARTS[@]} -eq 0 ]]; then
    echo "no test partitions: /dev/bcachefs-testN missing (card in? host/install-testdrive.sh run? container rebuilt?)" >&2; exit 1
fi
for p in "${PARTS[@]}"; do
    [[ -b "$p" ]] && [[ -w "$p" ]] || { echo "$p is not a writable block device for $(id -un)" >&2; exit 1; }
done
if [[ "${1:-}" = "path" ]]; then
    if [[ -n "${2:-}" ]]; then
        p=/dev/bcachefs-test$2
        [[ -b "$p" ]] || { echo "no test partition $2" >&2; exit 1; }
        echo "$p"
    else
        printf '%s\n' "${PARTS[@]}"
    fi
    exit 0
fi
echo "test partitions (${#PARTS[@]}):"
lsblk -o NAME,SIZE,FSTYPE,LABEL "${PARTS[@]}" 2>/dev/null || printf '  %s\n' "${PARTS[@]}"
if [[ -d /vm ]] && [[ -w /vm ]]; then df -h /vm | tail -1 | awk '{print "vm folder /vm: " $4 " free of " $2}'; fi
