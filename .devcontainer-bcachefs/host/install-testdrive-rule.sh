#!/bin/bash
# RUN ON THE FEDORA HOST (not in the container), with the dedicated test drive plugged in:
#   sudo bash install-testdrive-rule.sh /dev/sdX
# Gives YOUR user (uid 1000) access to exactly this drive (matched by serial), plus a stable
# symlink /dev/bcachefs-test (partitions: /dev/bcachefs-test1, ...). Nothing else changes.
set -e
DEV="$1"; U="${SUDO_USER:-$(id -un)}"
[ -b "$DEV" ] || { echo "usage: sudo $0 /dev/sdX"; exit 1; }
[ "$(lsblk -dno TRAN "$DEV")" = "usb" ] || { echo "refusing: $DEV is not a USB drive"; exit 1; }
if lsblk -no MOUNTPOINT "$DEV" | grep -q .; then echo "refusing: $DEV has mounted partitions"; exit 1; fi
SERIAL=$(udevadm info --query=property --name="$DEV" | sed -n 's/^ID_SERIAL=//p')
[ -n "$SERIAL" ] || { echo "no ID_SERIAL for $DEV"; exit 1; }
lsblk -o NAME,SIZE,MODEL,SERIAL "$DEV"
read -rp "This drive will be WIPED by tests. Type YES to whitelist it: " a; [ "$a" = YES ] || exit 1
cat > /etc/udev/rules.d/99-bcachefs-test.rules <<R
# bcachefs test drive (whitelisted $(date -I)): $SERIAL
SUBSYSTEM=="block", ENV{ID_SERIAL}=="$SERIAL", ENV{DEVTYPE}=="disk", OWNER="$U", MODE="0600", SYMLINK+="bcachefs-test"
SUBSYSTEM=="block", ENV{ID_SERIAL}=="$SERIAL", ENV{DEVTYPE}=="partition", OWNER="$U", MODE="0600", SYMLINK+="bcachefs-test%n"
# keep the desktop from auto-mounting it
SUBSYSTEM=="block", ENV{ID_SERIAL}=="$SERIAL", ENV{UDISKS_IGNORE}="1"
R
udevadm control --reload && udevadm trigger --subsystem-match=block
sleep 1; ls -l /dev/bcachefs-test* && echo "ok - replug or restart the container"
