#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The pinned bcachefs-test-images checkout (CORPUS; decision 2026-12-21): its generator (`bti`), its
# committed manifests, its fixture and writer builds. Prints the checkout's absolute path.
# usage: scripts/corpus-fetch.sh
#   BCW_CORPUS             the checkout (default: ../bcachefs-test-images beside this repository). Cloned at
#                          the pin if missing; an existing one is only checked, never changed.
#   BCW_CORPUS_UNPINNED=1  take an existing checkout at another commit or with changes (a session that works on
#                          both repositories at once); it says so on stderr.
# Exit 1 when the checkout is not the pin, is dirty, or cannot be cloned.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# the pin's fields, as lib.sh's corpus_field reads them (not sourced, so this script stands alone)
SHA=$(sed -n 's/^sha=//p' "$ROOT/CORPUS")
URL=$(sed -n 's/^url=//p' "$ROOT/CORPUS")
DIR=${BCW_CORPUS:-$ROOT/../bcachefs-test-images}
export GIT_PAGER=cat GIT_EDITOR=true

die() { echo "corpus-fetch: $*" >&2; exit 1; }

[[ -n "$URL" ]] || die "CORPUS needs url="
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || die "CORPUS sha=$SHA: not 40 hex digits"
if [[ ! -e "$DIR" ]]; then
    git clone --quiet --no-checkout "$URL" "$DIR" >&2 || die "cannot clone $URL into $DIR"
    git -C "$DIR" checkout --quiet --detach "$SHA" >&2 || die "$URL has no commit $SHA"
fi
DIR=$(cd "$DIR" && pwd)
[[ -x "$DIR/bti" ]] || die "$DIR: no bti, not a bcachefs-test-images checkout"
head=$(git -C "$DIR" rev-parse HEAD 2>/dev/null) || die "$DIR: not a git checkout"
dirty=$(git -C "$DIR" status --porcelain)
if [[ "${BCW_CORPUS_UNPINNED:-0}" == 1 ]]; then
    [[ "$head" == "$SHA" && -z "$dirty" ]] \
        || echo "corpus-fetch: $DIR at ${head:0:7}${dirty:+ with changes}, not the pin ${SHA:0:7} (BCW_CORPUS_UNPINNED=1)" >&2
else
    [[ "$head" == "$SHA" ]] \
        || die "$DIR is at ${head:0:7}, CORPUS pins ${SHA:0:7}: git -C $DIR checkout $SHA (or BCW_CORPUS_UNPINNED=1)"
    [[ -z "$dirty" ]] || die "$DIR has changes (git -C $DIR status; or BCW_CORPUS_UNPINNED=1)"
fi
printf '%s\n' "$DIR"
