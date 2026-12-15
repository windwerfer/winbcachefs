#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Tests of the NVMe test drive's scripts on made-up sysfs trees and copies: no root, no device.
# What needs the host (udev, mknod, the container's mount) is not tested here.
# usage: .devcontainer/host/test-nvme-testdrive.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/install-nvme-testdrive.sh"
source "$HERE/bcw-hot-node"

T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
NVME_DIR=$T/nodes # a real drive may be plugged in, with the numbers used below
mkdir "$NVME_DIR"
fail() { echo "FAIL: $*" >&2; exit 1; }
refuses() { if ("$@") >/dev/null 2>&1; then fail "accepted: $*"; fi; }
is() { [[ "$2" = "$3" ]] || fail "$1: '$2', not '$3'"; }

# a disk $1 on bus $2 with model $3, its link at $4 Mbit/s, TRIM mode $5
disk() {
    local port=$T/sys/devices/$2/2-1 d
    d=$port/2-1:1.0/host4/t/4:0:0:0/block/$1
    mkdir -p "$d/queue" "$port/2-1:1.0/host4/t/4:0:0:0/scsi_disk/4:0:0:0" "$T/sys/class/block" "$T/sys/dev/block" "$T/drivers/uas"
    ln -sfn "$T/drivers/uas" "$port/2-1:1.0/driver"
    ln -sfn ../.. "$d/device"
    echo "$3    " > "$d/device/model"
    echo "$4" > "$port/speed"
    echo "$5" > "$d/device/scsi_disk/4:0:0:0/provisioning_mode"
    if [[ "$5" = unmap ]]; then echo 4294966784; else echo 0; fi > "$d/queue/discard_max_bytes"
    echo 500118192 > "$d/size"
    echo 512 > "$d/queue/logical_block_size"
    echo 4096 > "$d/queue/physical_block_size"
    echo "write back" > "$d/queue/write_cache"
    ln -sfn "$d" "$T/sys/class/block/$1"
    DISK=$d
}

# partition $2 of $DISK named $1, GPT name $3, device number $4
part() {
    mkdir -p "$DISK/$1"
    echo "$2" > "$DISK/$1/partition"
    echo "$4" > "$DISK/$1/dev"
    echo 104857600 > "$DISK/$1/size"
    printf 'DEVTYPE=partition\nPARTN=%s\nPARTNAME=%s\n' "$2" "$3" > "$DISK/$1/uevent"
    ln -sfn "$DISK/$1" "$T/sys/class/block/$1"
    ln -sfn "$DISK/$1" "$T/sys/dev/block/$4"
}

disk sdb usb2 MZVLB256HAHQ 5000 unmap
part sdb1 1 bcw-nvme1 8:17
part sdb2 2 bcw-nvme2 8:18
part sdb3 3 bcw-test3 8:19

# which partitions are the drive's
nvme_partition "$T/sys/dev/block/8:17" 1 || fail "the drive's own partition refused"
refuses nvme_partition "$T/sys/dev/block/8:17" 2
refuses nvme_partition "$T/sys/dev/block/8:19" 3
refuses nvme_partition "$T/sys/dev/block/8:99" 1
refuses nvme_partition "$T/sys/class/block/sdb" 1
NVME=$DISK
disk sda ata3 MZVLB256HAHQ 5000 unmap
part sda1 1 bcw-nvme1 8:1
refuses nvme_partition "$T/sys/dev/block/8:1" 1
disk sdc usb3 OTHER 5000 unmap
part sdc1 1 bcw-nvme1 8:33
refuses nvme_partition "$T/sys/dev/block/8:33" 1

# the check command
out=$(nvme_check "$T/sys" "" 2>&1) || fail "the check without --strict failed"
[[ $out == *"5000 Mbit/s, driver uas"*"provisioning_mode unmap"*"512 B logical, 4096 B physical"* ]] || fail "check: $out"
[[ $out == *"nvme1, 50 GiB"*"WARNING: no usable node"* ]] || fail "check without nodes: $out"
[[ $out != *nvme3* ]] || fail "check lists a partition that is not ours: $out"
refuses nvme_check "$T/sys" --strict
echo 480 > "${NVME%/2-1:1.0/*}/speed"
echo full > "$NVME/device/scsi_disk/4:0:0:0/provisioning_mode"
out=$(nvme_check "$T/sys" "" 2>&1)
[[ $out == *"USB 2 (480"*"TRIM is off"* ]] || fail "slow link, no TRIM: $out"
out=$(nvme_check "$T/none" --strict) || fail "an absent drive is an error"
[[ $out == *"not present"* ]] || fail "absent: $out"

# the helper: what it refuses, and which node it may remove
H=$T/hot
mkdir -p "$H" "$T/dev"
touch "$T/dev/sdb1"
refuses add "$H" sdb1 "$T/sys" "$T/dev"
refuses add "$H" sdb3 "$T/sys" "$T/dev"
refuses add "$H" sdb9 "$T/sys" "$T/dev"
is "left by a refused add" "$(ls -A "$H")" ""
for args in "" "add $H" "add $H sdb" "add $H ../sdb1" "add $H nvme0n1p1" "add $T/none sdb1" "mknod $H sdb1"; do
    # shellcheck disable=SC2086
    refuses "$HERE/bcw-hot-node" $args
done
# a regular file's device number is 0:0
touch "$H/nvme1" "$H/nvme2"
remove "$H" sdb1 "$T/sys"
is "after removing sdb1, unplugged" "$(ls "$H")" nvme2
ln -s "$NVME/sdb2" "$T/sys/dev/block/0:0"
remove "$H" sdc2 "$T/sys"
is "the node is sdb2 again, sdc2 is gone" "$(ls "$H")" nvme2
touch "$H/nvme1"
refuses add "$H" sdb1 "$T/sys" "$T/dev"
remove "$H" sdb2 "$T/sys"
is "after removing sdb2" "$(ls "$H")" nvme1

# sizes
is "sizes" "$(total_mib 50G 512M)" 51712
for s in 50 0G -1G 50g "5 0G" 50GiB ""; do refuses total_mib "$s"; done

# devcontainer.json: filled, filled again, emptied; nothing else changes
J=$T/devcontainer.json
JSON_REAL=$JSON
with_block "$JSON_REAL" "" > "$T/empty.json"
JSON=$T/devcontainer.json
cp "$T/empty.json" "$J"
line='        "-v", "/var/lib/bcw-hot:/dev/bcw-hot:dev",'
write_block "$line"
is "the filled block" "$(diff "$T/empty.json" "$J" | grep '^[<>]')" "> $line"
cp "$J" "$T/filled.json"
write_block "$line"
cmp "$T/filled.json" "$J" || fail "filling twice differs"
grep -v '^ *//' "$J" | python3 -I -c 'import json, sys; json.load(sys.stdin)' || fail "not JSON after filling"
write_block ""
cmp "$T/empty.json" "$J" || fail "emptying does not restore the file"

# the udev rules
r=$(rules SAMSUNG_X-0:0 500118192 0x5 thomas)
is "rule lines" "$(grep -c '^SUBSYSTEM' <<<"$r")" 3
is "rules that match the drive" "$(grep -c '^SUBSYSTEM=="block", ACTION!="remove", ENV{ID_SERIAL}=="SAMSUNG_X-0:0", ATTRS{size}=="500118192", ENV{ID_WWN}=="0x5", ' <<<"$r")" 3
is "rules that give access" "$(grep -c OWNER <<<"$r")" 1
[[ $(grep OWNER <<<"$r") == *'ENV{DEVTYPE}=="partition", ENV{PARTNAME}=="bcw-nvme*", OWNER="thomas", MODE="0600"'* ]] || fail "the owner rule: $r"
[[ $(rules S 1 "" thomas) != *ID_WWN* ]] || fail "an empty WWN is matched"
[[ $r != *bcachefs-test* ]] || fail "the rules name the SD card's partitions"

echo "test-nvme-testdrive: ok"
