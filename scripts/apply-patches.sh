#!/bin/bash
# Build bcachefs-tools/ = pinned upstream (UPSTREAM) + patches/*.patch.
# Clones/fetches the pinned SHA if bcachefs-tools/ is missing; refuses a dirty
# clone. Never touches real devices.
# usage: scripts/apply-patches.sh
#   APPLY_UPSTREAM_REF=master scripts/apply-patches.sh   apply on that upstream ref instead of the
#   pin (the nightly canary, .github/workflows/canary.yml); needs a fresh bcachefs-tools/.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export GIT_PAGER=cat GIT_EDITOR=true
cd "$ROOT"

SHA=$(sed -n 's/^sha=//p' UPSTREAM)
URL=$(sed -n 's/^url=//p' UPSTREAM)
[ -n "$SHA" ] && [ -n "$URL" ] || { echo "apply-patches: UPSTREAM needs sha= and url=" >&2; exit 1; }
DIR=bcachefs-tools
REF=${APPLY_UPSTREAM_REF:-}

if [ ! -d "$DIR/.git" ]; then
  [ ! -e "$DIR" ] || { echo "apply-patches: $DIR exists but is not a git clone" >&2; exit 1; }
  git init -q "$DIR"
  git -C "$DIR" remote add origin "$URL"
  # A shallow fetch of one SHA is enough (GitHub allows it); fall back to a full fetch.
  if [ -n "$REF" ]; then
    git -C "$DIR" fetch -q --depth 1 origin "$REF"
    git -C "$DIR" checkout -q --detach FETCH_HEAD
    SHA=$(git -C "$DIR" rev-parse HEAD)
    echo "apply-patches: APPLY_UPSTREAM_REF=$REF is $SHA (not the pin)"
  else
    git -C "$DIR" fetch -q --depth 1 origin "$SHA" || git -C "$DIR" fetch -q origin
    git -C "$DIR" checkout -q --detach "$SHA"
  fi
elif [ -n "$REF" ]; then
  echo "apply-patches: APPLY_UPSTREAM_REF needs a fresh $DIR (none there yet)" >&2
  exit 1
fi

if [ -n "$(git -C "$DIR" status --porcelain)" ]; then
  echo "apply-patches: $DIR has uncommitted changes; export or discard them first" >&2
  exit 1
fi

HEAD=$(git -C "$DIR" rev-parse HEAD)
if git -C "$DIR" merge-base --is-ancestor "$SHA" HEAD 2>/dev/null && [ "$HEAD" != "$SHA" ]; then
  echo "apply-patches: $DIR is already ahead of the pin ($(git -C "$DIR" rev-list --count "$SHA..HEAD") commits); nothing applied"
  exit 0
fi
[ "$HEAD" = "$SHA" ] || { echo "apply-patches: $DIR is at $HEAD, not the pin $SHA" >&2; exit 1; }

shopt -s nullglob
PATCHES=(patches/*.patch)
[ ${#PATCHES[@]} -gt 0 ] || { echo "apply-patches: no patches; $DIR is plain upstream at $SHA"; exit 0; }

export GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-"Thomas Grok Bot Barth"}
export GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-"windwerfer@gmail.com"}
git -C "$DIR" checkout -q -B windows-user
if ! git -C "$DIR" am --quiet "${PATCHES[@]/#/$ROOT/}"; then
  git -C "$DIR" am --abort || true
  echo "apply-patches: patches do not apply to $SHA" >&2
  exit 1
fi
echo "apply-patches: ${#PATCHES[@]} patch(es) applied on $SHA (branch windows-user)"
