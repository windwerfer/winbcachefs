#!/bin/bash
# RUN ON THE FEDORA HOST (not in the container), with the dedicated test drive plugged in:
#   sudo bash install-testdrive-rule.sh /dev/sdX      (USB drive, USB card reader)
#   sudo bash install-testdrive-rule.sh /dev/mmcblk0  (PCIe card reader)
# Gives YOUR user access to exactly this drive, plus a stable symlink /dev/bcachefs-test
# (partitions: /dev/bcachefs-test1, ...). Matched by serial + exact size (+ WWN if present),
# because USB card readers report the reader's serial, not the card's. Nothing else changes.
set -e
DEV="$1"; U="${SUDO_USER:-$(id -un)}"
[ -b "$DEV" ] || { echo "usage: sudo $0 /dev/sdX | /dev/mmcblk0"; exit 1; }
NAME=$(basename "$DEV")
case "$NAME" in
  mmcblk*) ;;
  *) [ "$(lsblk -dno TRAN "$DEV")" = "usb" ] || { echo "refusing: $DEV is not USB or SD"; exit 1; } ;;
esac
if lsblk -no MOUNTPOINT "$DEV" | grep -q .; then echo "refusing: $DEV has mounted partitions"; exit 1; fi
PROPS=$(udevadm info --query=property --name="$DEV")
SERIAL=$(sed -n 's/^ID_SERIAL=//p' <<<"$PROPS")
WWN=$(sed -n 's/^ID_WWN=//p' <<<"$PROPS")
SIZE=$(cat "/sys/class/block/$NAME/size")
[ -n "$SERIAL" ] || { echo "no ID_SERIAL for $DEV"; exit 1; }
[ "$SIZE" -gt 0 ] || { echo "$DEV has size 0 (empty card slot?)"; exit 1; }
M="ENV{ID_SERIAL}==\"$SERIAL\""
[ -n "$WWN" ] && M="$M, ENV{ID_WWN}==\"$WWN\""
lsblk -o NAME,SIZE,MODEL,SERIAL "$DEV"
echo "match: serial=$SERIAL size=$SIZE sectors wwn=${WWN:-none}"
read -rp "This drive will be WIPED by tests. Type YES to whitelist it: " a; [ "$a" = YES ] || exit 1
cat > /etc/udev/rules.d/99-bcachefs-test.rules <<R
# bcachefs test drive (whitelisted $(date -I)): $SERIAL size=$SIZE wwn=${WWN:-none}
SUBSYSTEM=="block", $M, ENV{DEVTYPE}=="disk", ATTR{size}=="$SIZE", OWNER="$U", MODE="0600", SYMLINK+="bcachefs-test"
SUBSYSTEM=="block", $M, ENV{DEVTYPE}=="partition", ATTRS{size}=="$SIZE", OWNER="$U", MODE="0600", SYMLINK+="bcachefs-test%n"
# keep the desktop from auto-mounting it
SUBSYSTEM=="block", $M, ATTRS{size}=="$SIZE", ENV{UDISKS_IGNORE}="1"
R
udevadm control --reload && udevadm trigger --subsystem-match=block && udevadm settle
ls -l /dev/bcachefs-test* && echo "ok - replug or restart the container"
