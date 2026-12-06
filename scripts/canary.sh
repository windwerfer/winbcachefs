#!/bin/bash
# The nightly upstream canary (.github/workflows/canary.yml): apply patches/ on upstream master,
# `cargo check` the engine for x86_64-pc-windows-gnu, run the copied-module drift check, and write
# the outcome to RESULT as key=value lines for `cargo xtask canary-record RESULT`. Never pushes.
# Exits non-zero when a stage failed; RESULT is written either way.
# usage: scripts/canary.sh RESULT [REF]
set -uo pipefail
RESULT=${1:?usage: scripts/canary.sh RESULT [REF]}
REF=${2:-master}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
apply=fail check=not-run drift=not-run upstream=unknown
if APPLY_UPSTREAM_REF="$REF" scripts/apply-patches.sh; then
  apply=ok
  upstream=$(git -C bcachefs-tools rev-parse --short=12 "windows-user~$(ls patches/*.patch | wc -l)")
  # not --locked: the lockfile patch is regenerated on a rebase, master may want newer entries
  if (cd bcachefs-tools && cargo check --target x86_64-pc-windows-gnu -p bcachefs-kernel); then
    check=ok
  else
    check=fail
  fi
  if cargo xtask drift --require; then drift=ok; else drift=fail; fi
elif [ -d bcachefs-tools/.git ]; then
  upstream=$(git -C bcachefs-tools rev-parse --short=12 HEAD 2>/dev/null || echo unknown)  # am aborted: the base
fi
{
  echo "date=$(date -u +%Y-%m-%d)"
  echo "ref=$REF"
  echo "upstream=$upstream"
  echo "apply=$apply"
  echo "check=$check"
  echo "drift=$drift"
} > "$RESULT"
cat "$RESULT"
[ "$apply" = ok ] && [ "$check" = ok ] && [ "$drift" = ok ]
