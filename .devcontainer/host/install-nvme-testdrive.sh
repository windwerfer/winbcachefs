#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# RUN ON THE FEDORA HOST (not in the container):
#   sudo bash .devcontainer/host/install-nvme-testdrive.sh /dev/sdX [SIZE...]
#     WIPES the drive (a Samsung PM981 in a USB enclosure, nothing else is accepted) and makes one
#     raw partition per SIZE (default 50G 50G 50G 50G, the rest stays free). Safe to run again.
#   sudo bash .devcontainer/host/install-nvme-testdrive.sh --uninstall
#     removes what it installed; the drive keeps its content.
# Partition N appears in the container as /dev/bcw-hot/nvmeN whenever the drive is plugged in, with no
# restart. The name sdX matters only now: later the drive is matched by serial, size and WWN.
# How and why: docs/agents/nvme-testdrive.md. The SD card's setup (install-testdrive.sh) is not touched.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
JSON=$HERE/../devcontainer.json
# shellcheck source=../testdrive.sh
source "$HERE/../testdrive.sh" # NVME_MODEL, NVME_DIR, nvme_disk

HOT=/var/lib/bcw-hot
RULES=/etc/udev/rules.d/99-bcachefs-nvme.rules
UNIT=/etc/systemd/system/bcw-hot@.service
TMPFILES=/etc/tmpfiles.d/bcw-hot.conf
HELPER=/usr/local/bin/bcw-hot-node

die() { echo "refusing: $*" >&2; exit 1; }

# $1 ID_SERIAL, $2 size in sectors, $3 ID_WWN or nothing, $4 the user
rules() {
    local drive="SUBSYSTEM==\"block\", ACTION!=\"remove\", ENV{ID_SERIAL}==\"$1\", ATTRS{size}==\"$2\""
    [[ -z "$3" ]] || drive+=", ENV{ID_WWN}==\"$3\""
    cat <<R
# winbcachefs NVMe test drive (install-nvme-testdrive.sh): $1 size=$2 wwn=${3:-none}
# keep the desktop from mounting it
$drive, ENV{UDISKS_IGNORE}="1"
# the enclosure takes UNMAP but does not announce it, so the kernel leaves discard off
$drive, ENV{DEVTYPE}=="disk", ATTR{device/scsi_disk/*/provisioning_mode}="unmap"
# its test partitions: $4's, and handed to the container
$drive, ENV{DEVTYPE}=="partition", ENV{PARTNAME}=="bcw-nvme*", OWNER="$4", MODE="0600", SYMLINK+="bcachefs-nvme%n", TAG+="systemd", ENV{SYSTEMD_WANTS}+="bcw-hot@%k.service"
R
}

unit() {
    cat <<U
# winbcachefs NVMe test drive (install-nvme-testdrive.sh)
[Unit]
Description=Test partition %i in $HOT, for the winbcachefs dev container
BindsTo=dev-%i.device
After=dev-%i.device

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$HELPER add $HOT %i
ExecStop=$HELPER remove $HOT %i
U
}

# The directory lives on disk, so a crash can leave nodes in it: emptied at boot, before any unit starts.
tmpfiles() { echo "D! $HOT 0755 root root -"; }

# devcontainer.json $1 with the lines $2 (none: nothing) in the nvme-hotplug block
with_block() {
    BLOCK=$2 awk '/nvme-hotplug-begin/ { print; if (ENVIRON["BLOCK"] != "") print ENVIRON["BLOCK"]; skip = 1; next }
      /nvme-hotplug-end/ { skip = 0 } !skip' "$1"
}

write_block() {
    local new
    new=$(with_block "$JSON" "$1")
    printf '%s\n' "$new" > "$JSON"
}

# The sizes in MiB, added up
total_mib() {
    local s sum=0
    for s in "$@"; do
        [[ $s =~ ^([1-9][0-9]{0,6})([MG])$ ]] || die "$s: a partition size looks like 50G or 512M"
        if [[ "${BASH_REMATCH[2]}" = G ]]; then sum=$((sum + BASH_REMATCH[1] * 1024)); else sum=$((sum + BASH_REMATCH[1])); fi
    done
    echo "$sum"
}

stop_units() { systemctl stop 'bcw-hot@*.service'; }

uninstall() {
    stop_units
    rm -f -- "$RULES" "$UNIT" "$TMPFILES" "$HELPER"
    systemctl daemon-reload
    udevadm control --reload
    [[ ! -d "$HOT" ]] || { rm -f -- "$HOT"/nvme[0-9]*; rmdir -- "$HOT"; }
    write_block ""
    echo "ok - removed. Rebuild the container: the old one still wants $HOT and will not start again."
    echo "Replug the drive to take back the ownership of its partitions and its TRIM setting."
}

install_files() {
    local options
    mkdir -p -- "$HOT"
    chown root:root "$HOT"
    chmod 0755 "$HOT"
    options=$(findmnt -no OPTIONS -T "$HOT")
    [[ ,$options, != *,nodev,* ]] || die "$HOT is on a nodev filesystem: its nodes could not be opened"
    install -m 0755 -- "$HERE/bcw-hot-node" "$HELPER"
    unit > "$UNIT"
    tmpfiles > "$TMPFILES"
    rules "$@" > "$RULES"
    if command -v restorecon >/dev/null; then restorecon "$HOT" "$HELPER" "$UNIT" "$TMPFILES" "$RULES"; fi
    systemctl daemon-reload
    udevadm control --reload
}

main() {
    local dev name sys props serial wwn size sizes sum user answer i m
    [[ "$(id -u)" = 0 ]] || die "run with sudo"
    for m in begin end; do
        [[ "$(grep -c "nvme-hotplug-$m" "$JSON")" = 1 ]] || die "$JSON has no nvme-hotplug-begin/end block"
    done
    if [[ "${1:-}" = --uninstall ]]; then uninstall; return; fi

    [[ -b "${1:-}" ]] || die "usage: sudo bash $0 /dev/sdX [SIZE...] | --uninstall"
    dev=$(readlink -f -- "$1")
    shift
    sizes=("$@")
    [[ ${#sizes[@]} -gt 0 ]] || sizes=(50G 50G 50G 50G)
    user=${SUDO_USER:-}
    [[ -n "$user" ]] && [[ "$user" != root ]] || die "run with sudo from your own account: the partitions become yours"

    name=$(basename "$dev")
    sys=$(readlink -f -- "/sys/class/block/$name")
    [[ "$(lsblk -dno TYPE "$dev")" = disk ]] || die "$dev is not a whole disk"
    [[ $sys == */usb*/* ]] || die "$dev is not on USB"
    [[ "$(nvme_disk /sys)" = "$sys" ]] || die "$dev is not the NVMe test drive ($NVME_MODEL)"
    [[ -z "$(lsblk -nro MOUNTPOINTS "$dev")" ]] || die "$dev has mounted partitions: unmount them first"
    [[ "$(lsblk -nro TYPE "$dev" | sort -u | tr '\n' ' ' | sed 's/part //')" = "disk " ]] || die "$dev is in use (LUKS, LVM or RAID on it)"

    props=$(udevadm info --query=property --name="$dev")
    serial=$(sed -n 's/^ID_SERIAL=//p' <<<"$props")
    wwn=$(sed -n 's/^ID_WWN=//p' <<<"$props")
    size=$(< "$sys/size")
    # they go into a udev rule, where other characters are patterns
    [[ $serial =~ ^[A-Za-z0-9_.:-]+$ ]] || die "$dev has no usable ID_SERIAL: '$serial'"
    [[ $wwn =~ ^[A-Za-z0-9_.:-]*$ ]] || die "$dev has no usable ID_WWN: '$wwn'"
    sum=$(total_mib "${sizes[@]}")
    [[ "$sum" -le $((size / 2048 - 2)) ]] || die "$sum MiB of partitions do not fit on $((size / 2048)) MiB"

    lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL "$dev"
    echo "match:  serial=$serial size=$size sectors wwn=${wwn:-none}"
    echo "layout: ${#sizes[@]} raw test partitions: ${sizes[*]}"
    read -rp "EVERYTHING on $dev will be erased. Type YES to continue: " answer
    [[ "$answer" = YES ]] || die "not confirmed, nothing changed"

    stop_units
    install_files "$serial" "$size" "$wwn" "$user"
    wipefs -a "$dev" >/dev/null
    {
        echo "label: gpt"
        for i in "${!sizes[@]}"; do echo "size=${sizes[$i]}, name=bcw-nvme$((i + 1))"; done
    } | sfdisk --quiet --lock --wipe always --wipe-partitions always "$dev"
    udevadm settle
    # rereading the partition table made the kernel forget the TRIM setting: run the rules once more
    udevadm trigger --action=change --settle --sysname-match="$name" --sysname-match="$name[0-9]*"
    for i in "${!sizes[@]}"; do systemctl restart "bcw-hot@$name$((i + 1)).service"; done
    write_block "        \"-v\", \"$HOT:$NVME_DIR:dev\","

    ls -l "$HOT"
    echo "TRIM: provisioning_mode $(cat "$sys"/device/scsi_disk/*/provisioning_mode), discard_max_bytes $(< "$sys/queue/discard_max_bytes")"
    echo "ok - rebuild the container once; after that plugging and unplugging needs nothing"
}

[[ "${BASH_SOURCE[0]}" = "$0" ]] || return 0
main "$@"
