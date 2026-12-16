#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The kit for the test on a real Windows PC (docs/real-windows-test.md), as one zip: bcw.exe (windows-gnu,
# release, as scripts/winvm/corpus.sh builds it, with this commit in its version), test-real.ps1, two
# self-test images with their manifests, the Linux manifest script, the guide, the licence, SHA256SUMS.
# usage: scripts/real/kit.sh OUT [BUNDLE]
#   OUT     a directory; the kit goes to OUT/winbcachefs-real-kit-COMMIT.zip (and .sha256 beside it)
#   BUNDLE  a corpus bundle (scripts/port-tests.sh bundle) for the self-test images; without one a bundle is
#           made with the Linux oracle ($BCW_ORACLE, as scripts/verify.sh has it)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
WINDOWS=x86_64-pc-windows-gnu
EXE=${CARGO_TARGET_DIR:-$ROOT/crates/bcw/target}/$WINDOWS/release/bcw.exe
ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
SELFTEST=(v1.40-plain names)  # export, and the one-cat-a-file way (names Windows cannot hold)

die() { echo "kit: $*" >&2; exit 1; }

[[ $# -ge 1 && $# -le 2 ]] || die "usage: scripts/real/kit.sh OUT [BUNDLE]"
out=$1 bundle=${2:-}
commit=$(git -C "$ROOT" rev-parse --short HEAD)
[[ -z "$(git -C "$ROOT" status --porcelain)" ]] || commit=$commit-dirty
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if [[ -z "$bundle" ]]; then
  [[ -x "$ORACLE" ]] || die "no Linux oracle at $ORACLE: give a BUNDLE"
  bundle=$work/bundle
  "$ROOT/scripts/port-tests.sh" bundle "$work/corpus" "$ORACLE" "$bundle"
fi
for row in "${SELFTEST[@]}"; do
  [[ -f "$bundle/$row.img.gz" && -f "$bundle/$row.tsv" ]] || die "$bundle has no $row.img.gz and $row.tsv"
done

(cd "$ROOT/crates/bcw" && BCW_COMMIT=$commit cargo build --locked --release --target "$WINDOWS")

kit=$work/winbcachefs-real-kit-$commit
mkdir -p "$kit/selftest" "$kit/linux"
cp "$EXE" "$ROOT/scripts/real/test-real.ps1" "$ROOT/scripts/real/README.txt" "$ROOT/LICENSE" \
  "$ROOT/docs/real-windows-test.md" "$kit/"
cp "$ROOT/scripts/real/manifest.sh" "$ROOT/scripts/real/manifest.py" "$ROOT/scripts/corpus/trees.py" "$kit/linux/"
for row in "${SELFTEST[@]}"; do
  gzip -dc "$bundle/$row.img.gz" >"$kit/selftest/$row.img"
  cp "$bundle/$row.tsv" "$kit/selftest/"
done
(cd "$kit" && find . -type f ! -name SHA256SUMS -printf '%P\n' | LC_ALL=C sort | xargs sha256sum >SHA256SUMS)

mkdir -p "$out"
zip=$(realpath -- "$out")/$(basename "$kit").zip
python3 -I - "$kit" "$zip" <<'EOF'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
top = os.path.basename(src)
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
    for d, _, files in sorted(os.walk(src)):
        for f in sorted(files):
            p = os.path.join(d, f)
            z.write(p, os.path.join(top, os.path.relpath(p, src)))
EOF
(cd "$(dirname "$zip")" && sha256sum "$(basename "$zip")" >"$(basename "$zip").sha256")
echo "kit: $zip ($(du -h "$zip" | cut -f1)), sha256 $(cut -d' ' -f1 "$zip.sha256")"
