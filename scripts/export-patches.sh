#!/bin/bash
# Export the commits of bcachefs-tools/ above the pinned SHA into patches/
# (git format-patch, numbered). Replaces the old series. Never touches devices.
# usage: scripts/export-patches.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export GIT_PAGER=cat GIT_EDITOR=true
cd "$ROOT"

SHA=$(sed -n 's/^sha=//p' UPSTREAM)
[ -n "$SHA" ] || { echo "export-patches: UPSTREAM needs sha=" >&2; exit 1; }
DIR=bcachefs-tools
[ -d "$DIR/.git" ] || { echo "export-patches: $DIR is not a git clone" >&2; exit 1; }
[ -z "$(git -C "$DIR" status --porcelain)" ] || { echo "export-patches: $DIR is dirty; commit first" >&2; exit 1; }
git -C "$DIR" merge-base --is-ancestor "$SHA" HEAD || { echo "export-patches: HEAD is not on the pin $SHA" >&2; exit 1; }

mkdir -p patches
rm -f patches/*.patch
git -C "$DIR" format-patch -q --no-signature -N -o "$ROOT/patches" "$SHA..HEAD"
echo "export-patches: $(ls patches/*.patch 2>/dev/null | wc -l) patch(es) in patches/"
