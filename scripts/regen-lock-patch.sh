#!/bin/bash
# Regenerate the series' last patch (the Cargo tables and Cargo.lock) on bcachefs-tools/'s
# windows-user branch, then export patches/. Used on a rebase: apply every patch but the last
# (the lockfile one is expected to conflict), run this, check, commit patches/ here.
#   - If HEAD is already the lock patch, it is rebuilt on HEAD~1; otherwise on HEAD.
#   - The Cargo.toml hunks come from the committed patches/*-Cargo-*.patch. Its Cargo.lock hunks are
#     kept when they still apply and cargo accepts the result (--locked); otherwise Cargo.lock starts
#     as upstream's (no earlier patch touches it) and cargo resolves only what is missing, which can
#     also move a few unrelated entries (cargo's choice; review the diff).
# Never touches devices. Works in the gitignored clone only.
# usage: scripts/regen-lock-patch.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export GIT_PAGER=cat GIT_EDITOR=true
export GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-"Thomas Grok Bot Barth"}
export GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-"windwerfer@gmail.com"}
export GIT_AUTHOR_NAME=${GIT_AUTHOR_NAME:-"$GIT_COMMITTER_NAME"} GIT_AUTHOR_EMAIL=${GIT_AUTHOR_EMAIL:-"$GIT_COMMITTER_EMAIL"}
cd "$ROOT"
DIR=bcachefs-tools
SUBJECT="Cargo: Windows dependencies and the lockfile"

shopt -s nullglob
LOCKS=(patches/*-Cargo-Windows-dependencies-and-the-lockfile.patch)
[ ${#LOCKS[@]} -eq 1 ] || { echo "regen-lock-patch: want exactly one lock patch in patches/" >&2; exit 1; }
PATCH=$ROOT/${LOCKS[0]}
[ -d "$DIR/.git" ] || { echo "regen-lock-patch: no $DIR (scripts/apply-patches.sh)" >&2; exit 1; }
[ -z "$(git -C "$DIR" status --porcelain)" ] || { echo "regen-lock-patch: $DIR is dirty" >&2; exit 1; }
[ "$(git -C "$DIR" rev-parse --abbrev-ref HEAD)" = windows-user ] \
  || { echo "regen-lock-patch: $DIR is not on branch windows-user" >&2; exit 1; }

BASE=HEAD
[ "$(git -C "$DIR" log -1 --format=%s)" != "$SUBJECT" ] || BASE=HEAD~1
BASE=$(git -C "$DIR" rev-parse "$BASE")
MSG=$(mktemp)
trap 'rm -f "$MSG"' EXIT
# the message as committed: everything after the Subject line up to the diffstat separator
sed -n '/^Subject: /,/^---$/p' "$PATCH" | sed '1s/^Subject: \[PATCH[^]]*\] //;$d' > "$MSG"

git -C "$DIR" checkout -q -B windows-user "$BASE"
if ! git -C "$DIR" apply --include='Cargo.toml' --include='*/Cargo.toml' "$PATCH"; then
  git -C "$DIR" apply --3way --include='Cargo.toml' --include='*/Cargo.toml' "$PATCH" \
    || { echo "regen-lock-patch: the Cargo.toml hunks do not apply; resolve in $DIR, then rerun" >&2; exit 1; }
fi
resolve() { cargo metadata --format-version 1 "$@" >/dev/null; }
if git -C "$DIR" apply --include='Cargo.lock' "$PATCH" 2>/dev/null \
   && (cd "$DIR" && { resolve --locked --offline || resolve --locked; }); then
  echo "regen-lock-patch: the committed Cargo.lock hunks still apply and resolve; kept"
else
  git -C "$DIR" checkout -q -- Cargo.lock
  (cd "$DIR" && { resolve --offline || resolve; })
fi
git -C "$DIR" add -A -- Cargo.lock ':(glob)**/Cargo.toml' Cargo.toml
git -C "$DIR" commit -q -F "$MSG"
scripts/export-patches.sh
echo "regen-lock-patch: rebuilt on $(git -C "$DIR" rev-parse --short "$BASE"); review git diff patches/ and commit it"
