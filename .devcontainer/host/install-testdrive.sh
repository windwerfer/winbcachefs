#!/bin/bash
# RUN ON THE FEDORA HOST (not in the container):
#   sudo bash .devcontainer/host/install-testdrive.sh /dev/sdX [VM_SIZE] [TEST_SIZE...]
#   defaults: VM 100G, test partitions 50G 50G 30G (at least two test partitions)
# WIPES the drive and lays it out as:
#   partition 1      ext4 "bcw-vm", mounted on the host at /mnt/vm (fstab, by UUID, nofail);
#                    its folder data/ is owned by you and is /vm in the container (a subfolder,
#                    because :Z relabelling cannot enter the root-only lost+found)
#   partitions 2..N  raw test partitions, owned by you: /dev/bcachefs-test2 ... /dev/bcachefs-testN
# The whole drive and partition 1 stay root-only as block devices, so no test can repartition
# the drive or format the VM partition. Matched by serial + exact drive size (+ WWN if present),
# because USB card readers report the reader's serial, not the card's.
# Also rewrites the test-drive block in .devcontainer/devcontainer.json. Rebuild the container after.
set -euo pipefail
DEV=${1:-}
[[ -b "$DEV" ]] || { echo "usage: sudo $0 /dev/sdX [VM_SIZE] [TEST_SIZE...]"; exit 1; }
shift
VM_SIZE=${1:-100G}
[[ $# -gt 0 ]] && shift
TESTS=("$@")
[[ ${#TESTS[@]} -gt 0 ]] || TESTS=(50G 50G 30G)
[[ ${#TESTS[@]} -ge 2 ]] || { echo "need at least two test partitions"; exit 1; }
[[ "$(id -u)" = 0 ]] || { echo "run with sudo"; exit 1; }
U=${SUDO_USER:-$(id -un)}
G=$(id -gn "$U")
JSON=$(cd "$(dirname "$0")/.." && pwd)/devcontainer.json
MNT=/mnt/vm
NAME=$(basename "$DEV")

grep -q testdrive-devices-begin "$JSON" && grep -q testdrive-devices-end "$JSON" \
  || { echo "$JSON has no testdrive-devices-begin/end block"; exit 1; }
[[ "$(lsblk -dno TYPE "$DEV")" = disk ]] || { echo "refusing: $DEV is not a whole disk"; exit 1; }
case "$NAME" in
  mmcblk*) ;;
  *) [[ "$(lsblk -dno TRAN "$DEV")" = usb ]] || { echo "refusing: $DEV is not USB or SD"; exit 1; } ;;
esac
if lsblk -nro MOUNTPOINT "$DEV" | grep -q .; then
  echo "refusing: $DEV has mounted partitions (umount them first, e.g. sudo umount $MNT)"; exit 1
fi

PROPS=$(udevadm info --query=property --name="$DEV")
SERIAL=$(sed -n 's/^ID_SERIAL=//p' <<<"$PROPS")
WWN=$(sed -n 's/^ID_WWN=//p' <<<"$PROPS")
SIZE=$(cat "/sys/class/block/$NAME/size")
[[ -n "$SERIAL" ]] || { echo "no ID_SERIAL for $DEV"; exit 1; }
[[ "$SIZE" -gt 0 ]] || { echo "$DEV has size 0 (empty card slot?)"; exit 1; }

lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL "$DEV"
echo "match:  serial=$SERIAL size=$SIZE sectors wwn=${WWN:-none}"
echo "layout: 1=vm ext4 $VM_SIZE, tests ${TESTS[*]}"
read -rp "EVERYTHING on $DEV will be erased. Type YES to continue: " a
[[ "$a" = YES ]] || exit 1

wipefs -a "$DEV" >/dev/null
{
  echo "label: gpt"
  echo "size=$VM_SIZE, name=bcw-vm"
  for i in "${!TESTS[@]}"; do echo "size=${TESTS[$i]}, name=bcw-test$((i + 2))"; done
} | sfdisk --quiet --wipe always --wipe-partitions always "$DEV"
udevadm settle
P1=$(lsblk -lnpo NAME,TYPE "$DEV" | awk '$2 == "part" { print $1; exit }')
[[ -b "$P1" ]] || { echo "partition 1 of $DEV not found"; exit 1; }

mkfs.ext4 -q -F -m 0 -L bcw-vm "$P1"
UUID=$(blkid -s UUID -o value "$P1")
mkdir -p "$MNT"
sed -i -e '/# bcw-vm/d' -e "\|[[:space:]]$MNT[[:space:]]|d" /etc/fstab
printf '# bcw-vm: winbcachefs VM partition (install-testdrive.sh)\nUUID=%s %s ext4 defaults,noatime,nofail,x-systemd.device-timeout=5s 0 2\n' \
  "$UUID" "$MNT" >> /etc/fstab
systemctl daemon-reload
mount "$MNT"
mkdir -p "$MNT/data"
chown "$U:$G" "$MNT/data"

M="ENV{ID_SERIAL}==\"$SERIAL\""
[[ -n "$WWN" ]] && M="$M, ENV{ID_WWN}==\"$WWN\""
cat > /etc/udev/rules.d/99-bcachefs-test.rules <<R
# winbcachefs test drive (install-testdrive.sh, $(date -I)): $SERIAL size=$SIZE wwn=${WWN:-none}
# keep the desktop from auto-mounting the drive (partition 1 is mounted by fstab)
SUBSYSTEM=="block", $M, ATTRS{size}=="$SIZE", ENV{UDISKS_IGNORE}="1"
# partitions 2..N: raw test partitions for $U
SUBSYSTEM=="block", $M, ENV{DEVTYPE}=="partition", ENV{PARTN}!="1", ATTRS{size}=="$SIZE", OWNER="$U", MODE="0600", SYMLINK+="bcachefs-test%n"
R
udevadm control --reload
udevadm trigger --subsystem-match=block
udevadm settle

BLOCK="        // testdrive-devices-begin (written by host/install-testdrive.sh)"
for i in "${!TESTS[@]}"; do
  p=/dev/bcachefs-test$((i + 2))
  BLOCK+=$'\n'"        \"--device\", \"$p:$p\","
done
BLOCK+=$'\n'"        \"-v\", \"$MNT/data:/vm:Z\","
BLOCK+=$'\n'"        // testdrive-devices-end"
BLOCK=$BLOCK awk '/testdrive-devices-begin/ { print ENVIRON["BLOCK"]; skip = 1; next }
  /testdrive-devices-end/ { skip = 0; next } !skip' "$JSON" > "$JSON.tmp"
cat "$JSON.tmp" > "$JSON"
rm "$JSON.tmp"

ls -l /dev/bcachefs-test*
df -h "$MNT" | tail -1
echo "ok - rebuild the container"
