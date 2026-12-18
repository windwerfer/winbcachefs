#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The corpus writer: upstream at the pin (UPSTREAM) plus writer-fix.patch, a
# Linux build used only to *write* the corpus rows the pure oracle panics on
# (lz4, gzip; docs/gaps.md G6). Images it writes are still read and checked by
# the pure oracle. Prints the binary's path. Never touches a device.
# usage: scripts/corpus/build-writer.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"
SHA=$(upstream_field sha)
URL=$(upstream_field url)
SRC=${BCW_WRITER_SRC:-/var/tmp/bcw/writer-pin}
TARGET=${BCW_WRITER_TARGET:-/var/tmp/bcw/writer-target}
PATCH="$ROOT/scripts/corpus/writer-fix.patch"
export GIT_PAGER=cat GIT_EDITOR=true

cloned=
if [[ ! -d "$SRC/.git" ]] && [[ ! -f "$SRC/.git" ]]; then
    git clone --quiet --no-checkout "$URL" "$SRC" >&2
    cloned=1
fi
# a fresh clone is checked out even when its default branch is the pin
if [[ -n "$cloned" || "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$SHA" ]]; then
    git -C "$SRC" cat-file -e "$SHA^{commit}" 2>/dev/null || git -C "$SRC" fetch --quiet origin "$SHA" >&2
    git -C "$SRC" checkout --quiet --force --detach "$SHA" >&2
fi
# applied once; a tree with anything else in it is refused, not reset
if ! git -C "$SRC" apply --reverse --check "$PATCH" 2>/dev/null; then
    git -C "$SRC" diff --quiet || { echo "build-writer: $SRC has other changes" >&2; exit 1; }
    git -C "$SRC" apply "$PATCH"
fi
# no rust-toolchain.toml upstream: the toolchain of ours, as for the oracle
(cd "$SRC" && RUSTUP_TOOLCHAIN=${BCW_WRITER_TOOLCHAIN:-1.100.0} CARGO_TARGET_DIR="$TARGET" \
    cargo build --quiet --release --bin bcachefs) >&2
echo "$TARGET/release/bcachefs"
