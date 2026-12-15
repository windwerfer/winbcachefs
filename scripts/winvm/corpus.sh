#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# corpus.py check-bundle on real Windows: from the snapshot `clean`, boot the Windows 11 test VM, copy in
# bcw.exe (windows-gnu, release, built here), the corpus scripts, the pinned embeddable Python and the
# bundle, run the checks in the guest, copy the counts out, then type passphrases at bcw.exe's prompt in a
# real Windows console (console.py, gaps G11), stop the VM.
# usage: scripts/winvm/corpus.sh BUNDLE RESULTS
#   BUNDLE   a directory made by `scripts/port-tests.sh bundle`, or CI's corpus-bundle artifact
#   RESULTS  the counts (TOML), as corpus.py writes them; all the run printed goes to RESULTS.log
# Exit 0 only if both the corpus and the console pass.
source "$(dirname "$0")/lib.sh"

ROOT=$(cd "$WINVM/../.." && pwd)
WINDOWS=x86_64-pc-windows-gnu
EXE=${CARGO_TARGET_DIR:-$ROOT/crates/bcw/target}/$WINDOWS/release/bcw.exe
GUEST='C:\bcw' GUEST_SCP=C:/bcw  # cmd.exe's path, and the same as scp writes it

[[ $# -eq 2 ]] || die "usage: corpus.sh BUNDLE RESULTS"
bundle=$1 results=$2
[[ -f "$bundle/bundle.json" ]] || die "$bundle: no bundle.json (scripts/port-tests.sh bundle makes one)"
running && die "the VM is running; scripts/winvm/stop.sh first (this run starts from the snapshot clean)"
check_lock python-embed
python_zip=$(lock_path python-embed)

(cd "$ROOT/crates/bcw" && cargo build --locked --release --target "$WINDOWS")
unpacked=$(mktemp -d)  # console.py's image, unpacked
trap 'rm -rf "$unpacked"' EXIT
gzip -dc "$bundle/encrypted.img.gz" >"$unpacked/encrypted.img"
"$WINVM/snapshot.sh" restore clean
trap 'rm -rf "$unpacked"; "$WINVM/stop.sh"' EXIT
"$WINVM/start.sh"

vm_ssh "mkdir $GUEST\\corpus $GUEST\\bundle"
"$WINVM/copy-in.sh" "$python_zip" "$EXE" "$GUEST_SCP/"
"$WINVM/copy-in.sh" "$ROOT"/scripts/corpus/{corpus,superblock,trees}.py "$ROOT/scripts/corpus/manifests" "$GUEST_SCP/corpus/"
"$WINVM/copy-in.sh" "$bundle"/* "$GUEST_SCP/bundle/"
"$WINVM/copy-in.sh" "$unpacked/encrypted.img" "$GUEST_SCP/"
vm_ssh "powershell -NoProfile -Command \"Expand-Archive -LiteralPath $GUEST\\$(basename "$python_zip") -DestinationPath $GUEST\\python\""

code=0
vm_ssh "$GUEST\\python\\python.exe -I $GUEST\\corpus\\corpus.py check-bundle $GUEST\\bundle $GUEST\\bcw.exe $GUEST\\results.toml" \
  2>&1 | tee "$results.log" || code=$?
if ! "$WINVM/copy-out.sh" "$GUEST_SCP/results.toml" "$results"; then
  echo "winvm: no counts to copy out" >&2
  [[ "$code" -ne 0 ]] || code=1
fi
echo "winvm: corpus.py check-bundle exited $code; counts in $results, output in $results.log"

mapfile -t opts < <(common_opts)
console=0
python3 -I "$WINVM/console.py" "$bundle" "$GUEST\\bcw.exe" "$GUEST\\encrypted.img" \
  ssh "${opts[@]}" -p "$WINVM_SSH_PORT" "$WINVM_USER@127.0.0.1" 2>&1 | tee -a "$results.log" || console=$?
echo "winvm: console.py exited $console"
[[ "$code" -ne 0 ]] || code=$console
exit "$code"
