#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The kit for the test on a real Windows PC (docs/real-windows-test.md), as one zip: bcw.exe (windows-gnu,
# release, as scripts/winvm/corpus.sh builds it, with this commit in its version), test-real.ps1, five
# self-test filesystems with their manifests, the Linux manifest script, the guide, the licence, SHA256SUMS.
# usage: scripts/real/kit.sh [--manifests DIR] OUT [BUNDLE]
#   OUT     a directory; the kit goes to OUT/winbcachefs-real-kit-COMMIT.zip (and .sha256 beside it)
#   BUNDLE  a corpus bundle (scripts/port-tests.sh bundle) for the self-test images; without one a bundle is
#           made with the Linux oracle ($BCW_ORACLE, as scripts/verify.sh has it)
#   DIR     what scripts/realdev.sh prepare-nvme wrote (manifests, README.txt), into the kit's nvme\
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"
WINDOWS=x86_64-pc-windows-gnu
EXE=${CARGO_TARGET_DIR:-$ROOT/crates/bcw/target}/$WINDOWS/release/bcw.exe
ORACLE=${BCW_ORACLE:-/var/tmp/bcw/oracle-target/release/bcachefs}
SELFTEST=(v1.40-plain names multi-2dev v1.37-empty unclean)  # export; one cat a file (names Windows cannot hold);
# two members; an old on-disk version, empty (W1); a format killed midway, read through its journal (W8)
RECORDED=(unclean)  # the generator cannot describe these: their manifest is what bcw on Linux read in the bundle

die() { echo "kit: $*" >&2; exit 1; }

manifests=
if [[ "${1:-}" == --manifests ]]; then
  manifests=${2:-}
  [[ -f "$manifests/README.txt" ]] || die "--manifests $manifests: no README.txt of scripts/realdev.sh prepare-nvme there"
  shift 2
fi
[[ $# -ge 1 && $# -le 2 ]] || die "usage: scripts/real/kit.sh [--manifests DIR] OUT [BUNDLE]"
out=$1 bundle=${2:-}
use_corpus || die "no bcachefs-test-images checkout at the CORPUS pin (scripts/corpus-fetch.sh)"
commit=$(git -C "$ROOT" rev-parse --short HEAD)
[[ -z "$(git -C "$ROOT" status --porcelain)" ]] || commit=$commit-dirty
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if [[ -z "$bundle" ]]; then
  [[ -x "$ORACLE" ]] || die "no Linux oracle at $ORACLE: give a BUNDLE"
  bundle=$work/bundle
  "$ROOT/scripts/port-tests.sh" bundle "$work/corpus" "$ORACLE" "$bundle"
fi
# a row's images: ROW.img.gz, or its members ROW-0.img.gz, ROW-1.img.gz, ...
images() {
  if [[ -f "$bundle/$1.img.gz" ]]; then echo "$bundle/$1.img.gz"; else ls "$bundle/$1"-[0-9]*.img.gz 2>/dev/null; fi
}
for row in "${SELFTEST[@]}"; do
  [[ -f "$bundle/$row.tsv" && -n "$(images "$row")" ]] || die "$bundle has no images and $row.tsv for $row"
done

(cd "$ROOT/crates/bcw" && BCW_COMMIT=$commit cargo build --locked --release --target "$WINDOWS")

kit=$work/winbcachefs-real-kit-$commit
mkdir -p "$kit/selftest" "$kit/linux"
cp "$EXE" "$ROOT/scripts/real/test-real.ps1" "$ROOT/scripts/real/README.txt" "$ROOT/LICENSE" \
  "$ROOT/docs/real-windows-test.md" "$kit/"
cp "$ROOT/scripts/real/manifest.sh" "$ROOT/scripts/real/manifest.py" "$kit/linux/"
cp -r "$BCW_CORPUS/lib/bti" "$kit/linux/"  # manifest.py's schema v1 (bti/manifest.py), the package whole
for row in "${SELFTEST[@]}"; do
  while read -r img; do
    gzip -dc "$img" >"$kit/selftest/$(basename "$img" .gz)"
  done < <(images "$row")
  if [[ " ${RECORDED[*]} " == *" $row "* ]]; then
    python3 -I "$ROOT/scripts/real/manifest.py" --bundle "$bundle" "$row" "$kit/selftest/$row.tsv" >/dev/null
  else
    cp "$bundle/$row.tsv" "$kit/selftest/"
  fi
done
if [[ -n "$manifests" ]]; then
  mkdir "$kit/nvme"
  cp "$manifests"/*.tsv "$manifests/README.txt" "$manifests/results.toml" "$kit/nvme/"
fi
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
