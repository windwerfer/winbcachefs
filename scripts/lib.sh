# shellcheck shell=bash
# SPDX-License-Identifier: GPL-2.0
# Helpers the scripts share; sourced after ROOT is set.

# upstream_field sha|url: that field of the pin in UPSTREAM; fails when it is missing.
upstream_field() {
  local value
  value=$(sed -n "s/^$1=//p" "$ROOT/UPSTREAM")
  [[ -n "$value" ]] || { echo "$(basename "$0"): UPSTREAM needs $1=" >&2; return 1; }
  printf '%s\n' "$value"
}

# The commit identity of AGENTS.md section 4, unless the caller's environment names one.
export_identity() {
  export GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-"Thomas Barth"}
  export GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-"windwerfer@gmail.com"}
  export GIT_AUTHOR_NAME=${GIT_AUTHOR_NAME:-"$GIT_COMMITTER_NAME"}
  export GIT_AUTHOR_EMAIL=${GIT_AUTHOR_EMAIL:-"$GIT_COMMITTER_EMAIL"}
}
