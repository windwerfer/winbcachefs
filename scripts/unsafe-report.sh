#!/bin/bash
# The unsafe report CI runs: the unsafe sites of xtask and of the port (the patch
# series applied at the pin), against the same at BASE, a commit of this
# repository checked out in a temporary worktree. apply-patches.sh fetches the
# pinned upstream for each side. Never touches real devices.
# usage: scripts/unsafe-report.sh BASE
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export GIT_PAGER=cat GIT_EDITOR=true
cd "$ROOT"
BASE=${1:?usage: scripts/unsafe-report.sh BASE}

scripts/apply-patches.sh
TMP=$(mktemp -d)
trap 'git worktree remove --force "$TMP/base" 2>/dev/null; rm -rf "$TMP"' EXIT
git worktree add -q --detach "$TMP/base" "$BASE"
(cd "$TMP/base" && scripts/apply-patches.sh)
cargo xtask unsafe-report --base-dir "$TMP/base"
