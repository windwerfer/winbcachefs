#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# corpus.py check-bundle on real Windows: from the snapshot `clean`, boot the Windows 11 test VM, copy in
# bcw.exe (windows-gnu, release, built here), corpus.py with expect/ and the pinned bcachefs-test-images' lib/bti/
# and manifests/ (CORPUS), the pinned embeddable Python and the bundle, run the checks in the guest, copy the
# counts out, then type passphrases at bcw.exe's prompt in a real Windows console (console.py, gaps G11), stop
# the VM. The non-ASCII passphrase's image is the bundle's encrypted.img under console.py's UMLAUT, set by the
# Linux oracle ($BCW_ORACLE, as scripts/verify.sh has it).
# usage: scripts/winvm/corpus.sh BUNDLE RESULTS
#   BUNDLE   a directory made by `scripts/port-tests.sh bundle`, or CI's corpus-bundle artifact
#   RESULTS  the counts (TOML), as corpus.py writes them; all the run printed goes to RESULTS.log
# Exit 0 only if both the corpus and the console pass.
source "$(dirname "$0")/lib.sh"

ROOT=$(cd "$WINVM/../.." && pwd)
WINDOWS=x86_64-pc-windows-gnu
EXE=${CARGO_TARGET_DIR:-$ROOT/crates/bcw/target}/$WINDOWS/release/bcw.exe
GUEST='C:\bcw' GUEST_SCP=C:/bcw  # cmd.exe's path, and the same as scp writes it
ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}

[[ $# -eq 2 ]] || die "usage: corpus.sh BUNDLE RESULTS"
bundle=$1 results=$2
[[ -f "$bundle/bundle.json" ]] || die "$bundle: no bundle.json (scripts/port-tests.sh bundle makes one)"
running && die "the VM is running; scripts/winvm/stop.sh first (this run starts from the snapshot clean)"
[[ -x "$ORACLE" ]] || die "no Linux oracle at $ORACLE (docs/development.md)"
# corpus.py in the guest reads the pinned bcachefs-test-images' manifests/ and lib/bti/ (manifest.py), copied beside it
corpus=$("$ROOT/scripts/corpus-fetch.sh") || die "no bcachefs-test-images checkout at the CORPUS pin"
check_lock python-embed
python_zip=$(lock_path python-embed)

(cd "$ROOT/crates/bcw" && cargo build --locked --release --target "$WINDOWS")
unpacked=$(mktemp -d)  # console.py's image, unpacked
trap 'rm -rf "$unpacked"' EXIT
gzip -dc "$bundle/encrypted.img.gz" >"$unpacked/encrypted.img"
cp "$unpacked/encrypted.img" "$unpacked/umlaut.img"
# set-passphrase reads the old passphrase, then the new one twice
python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import console
sys.stdout.buffer.write(console.corpus.PASSPHRASE + (console.UMLAUT + b"\n") * 2)' "$WINVM" \
  | "$ORACLE" set-passphrase "$unpacked/umlaut.img" >/dev/null 2>&1 \
  || die "the oracle could not set the passphrase of umlaut.img"
"$WINVM/snapshot.sh" restore clean
trap 'rm -rf "$unpacked"; "$WINVM/stop.sh"' EXIT
"$WINVM/start.sh"

vm_ssh "mkdir $GUEST\\corpus $GUEST\\bundle"
"$WINVM/copy-in.sh" "$python_zip" "$EXE" "$GUEST_SCP/"
"$WINVM/copy-in.sh" "$ROOT/scripts/corpus/corpus.py" "$ROOT/scripts/corpus/damage.py" "$ROOT/scripts/corpus/expect" \
  "$corpus/lib/bti" "$corpus/manifests" \
  "$GUEST_SCP/corpus/"
"$WINVM/copy-in.sh" "$bundle"/* "$GUEST_SCP/bundle/"
"$WINVM/copy-in.sh" "$unpacked/encrypted.img" "$unpacked/umlaut.img" "$GUEST_SCP/"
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
python3 -I "$WINVM/console.py" "$bundle" "$GUEST\\bcw.exe" "$GUEST" \
  ssh "${opts[@]}" -p "$WINVM_SSH_PORT" "$WINVM_USER@127.0.0.1" 2>&1 | tee -a "$results.log" || console=$?
echo "winvm: console.py exited $console"
[[ "$code" -ne 0 ]] || code=$console
exit "$code"
