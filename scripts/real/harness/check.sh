#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The real-Windows kit's PowerShell, tested here (cargo xtask verify runs this; docs/real-windows-test.md,
# "How the kit is tested here"): units.ps1, then a kit built by kit.sh, its test-real.ps1 on Linux PowerShell
# with bcw.exe under Wine: the self-test, the hints for an image without a superblock and for a missing
# member, and an encrypted image with the passphrase typed at a terminal.
# usage: scripts/real/harness/check.sh
#   pwsh: on the PATH (the dev container's), else /var/tmp/bcw/pwsh-7.4.22/pwsh (.devcontainer/install-pwsh.sh)
#   BCW_BUNDLE: a corpus bundle (scripts/port-tests.sh bundle), default /var/tmp/bcw/bundle
#   BCW_SKIP_KIT=1: skip, saying so
# Exit 0: passed; 77: skipped, the reason on the last line; anything else: failed.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$H/../../.." && pwd)
BUNDLE=${BCW_BUNDLE:-/var/tmp/bcw/bundle}
SELFTEST_CHECKS=33  # 5 filesystems; changes with kit.sh's SELFTEST and test-real.ps1's checks

skip() { echo "kit harness skipped: $*"; exit 77; }
fail() { echo "kit harness FAILED: $*"; exit 1; }

[[ "${BCW_SKIP_KIT:-0}" == 1 ]] && skip "BCW_SKIP_KIT=1"
PWSH=$(command -v pwsh || true)
[[ -n "$PWSH" ]] || PWSH=/var/tmp/bcw/pwsh-7.4.22/pwsh
[[ -x "$PWSH" ]] || skip "no pwsh (rebuild the dev container, or: bash .devcontainer/install-pwsh.sh /var/tmp/bcw/pwsh-7.4.22)"
export PWSH

"$PWSH" -NoProfile -File "$H/units.ps1" "$ROOT/scripts/real/test-real.ps1" >/dev/null ||
  fail "units.ps1: $("$PWSH" -NoProfile -File "$H/units.ps1" "$ROOT/scripts/real/test-real.ps1" | grep WRONG | head -5)"
command -v wine >/dev/null || skip "units passed; no Wine for bcw.exe"
[[ -f "$BUNDLE/bundle.json" ]] || skip "units passed; no corpus bundle at $BUNDLE (set BCW_BUNDLE, or scripts/port-tests.sh bundle)"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"$ROOT/scripts/real/kit.sh" "$work/kit" "$BUNDLE" >"$work/kit.log" 2>&1 || { tail -20 "$work/kit.log"; fail "kit.sh"; }
zip=$(echo "$work"/kit/winbcachefs-real-kit-*.zip)

# want NAME LOG PATTERN...: each pattern is a line of LOG
want() {
  local name=$1 log=$2
  shift 2
  for p in "$@"; do
    grep -qE -- "$p" "$log" || { tail -30 "$log"; fail "$name: no line '$p'"; }
  done
}

"$H/run.sh" "$zip" "$work/self" -SelfTest >"$work/self.log" 2>&1 || true
want self-test "$work/self.log" "^RESULT: PASS \\($SELFTEST_CHECKS checks\\)$" '^PASS unclean: opened as unclean'

truncate -s 1M "$work/zero.img"
"$H/run.sh" "$zip" "$work/zero" -Image "$work/zero.img" >"$work/zero.log" 2>&1 || true
want "image without a superblock" "$work/zero.log" '^No bcachefs superblock on ' '^RESULT: FAIL'

gzip -dc "$BUNDLE/multi-2dev-0.img.gz" >"$work/m0.img"
"$H/run.sh" "$zip" "$work/one" -Image "$work/m0.img" >"$work/one.log" 2>&1 || true
want "one member of two" "$work/one.log" '^This filesystem has 2 members, 1 given' '^RESULT: FAIL'

gzip -dc "$BUNDLE/encrypted.img.gz" >"$work/enc.img"
# on a terminal that can show colours PowerShell puts escape codes before each line, and no pattern matches
TERM=dumb python3 -I "$H/pty.py" "$H/run.sh" "$zip" "$work/enc" -Image "$work/enc.img" -Encrypted \
  -Manifest "$BUNDLE/encrypted.tsv" >"$work/enc.log" 2>&1 || true
want encrypted "$work/enc.log" '^PASS manifest: .* 0 differences' '^RESULT: PASS'
! grep -q 'test-only passphrase' "$work/enc.log" || fail "encrypted: the passphrase was shown"

echo "kit harness: self-test $SELFTEST_CHECKS of $SELFTEST_CHECKS, the superblock and member hints, encrypted at a terminal: passed ($("$PWSH" --version))"
