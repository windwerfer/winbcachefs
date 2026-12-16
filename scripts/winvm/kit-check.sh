#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The real-Windows kit (scripts/real/kit.sh) end to end in the Windows 11 test VM, from the snapshot `clean`:
# each DISK attached as a read-only USB disk, the zip unpacked in the guest as docs/real-windows-test.md says,
# test-real.ps1 -SelfTest, then one run a disk against its Linux manifest; the result files copied out to OUT,
# the VM stopped. A VM proves the kit works, not alpha (docs/agents/decisions.md, 2026-12-16).
# usage: scripts/winvm/kit-check.sh ZIP OUT [DISK:PARTITION:MANIFEST]...
#   DISK       a raw image; the guest sees the first as disk 1, the next as disk 2, ...
#   PARTITION  its partition number, 0 for a filesystem on the whole disk
#   MANIFEST   its manifest made on Linux (scripts/real/manifest.sh)
# Exit 0 only if every run ends RESULT: PASS.
source "$(dirname "$0")/lib.sh"

GUEST='C:\kit' GUEST_SCP=C:/kit

[[ $# -ge 2 ]] || die "usage: kit-check.sh ZIP OUT [DISK:PARTITION:MANIFEST]..."
zip=$1 out=$2
shift 2
[[ -f "$zip" && "$zip" == *.zip ]] || die "$zip: not a kit zip"
running && die "the VM is running; scripts/winvm/stop.sh first (this run starts from the snapshot clean)"
disks=() runs=()
n=1
for spec in "$@"; do
  IFS=: read -r img part manifest <<<"$spec"
  [[ -f "$img" && "$part" =~ ^[0-9]+$ && -f "$manifest" ]] || die "$spec: not DISK:PARTITION:MANIFEST"
  disks+=(--usb-disk "$img")
  runs+=("$n:$part:$(basename "$manifest"):$manifest")
  n=$((n + 1))
done
mkdir -p "$out"
kit=$(basename "$zip" .zip)

"$WINVM/snapshot.sh" restore clean
trap '"$WINVM/stop.sh"' EXIT
"$WINVM/start.sh" "${disks[@]}"

vm_ssh "mkdir $GUEST"
"$WINVM/copy-in.sh" "$zip" "$GUEST_SCP/"
for r in "${runs[@]}"; do "$WINVM/copy-in.sh" "${r#*:*:*:}" "$GUEST_SCP/"; done
guest_ps() { vm_ssh "powershell -NoProfile -Command \"$1\""; }
guest_ps "Expand-Archive -LiteralPath $GUEST\\$kit.zip -DestinationPath $GUEST; Get-ChildItem -Recurse $GUEST\\$kit | Unblock-File"
run() {
  vm_ssh "cd $GUEST\\$kit && powershell -NoProfile -ExecutionPolicy Bypass -File .\\test-real.ps1 $1 -Out $GUEST\\$2"
}

code=0 results=(selftest.txt)
run -SelfTest selftest.txt || code=1
for r in "${runs[@]}"; do
  IFS=: read -r disk part manifest _ <<<"$r"
  run "-Disk $disk -Partition $part -Manifest $GUEST\\$manifest" "disk$disk.txt" || code=1
  results+=("disk$disk.txt")
done
for f in "${results[@]}"; do
  "$WINVM/copy-out.sh" "$GUEST_SCP/$f" "$out/$f" || code=1
  echo "kit-check: $f: $(grep -a '^RESULT:' "$out/$f" || echo 'no result')"
done
exit "$code"
