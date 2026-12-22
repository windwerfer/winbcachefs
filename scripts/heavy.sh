#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run one heavy job (a build, a long test, a fuzz run, a Wine gate) at the lowest priority, and only one at a time on
# this computer, whatever the worktree: the owner works on it too. A job started inside another runs at once.
# usage: scripts/heavy.sh COMMAND [ARG...]
set -euo pipefail
LOCK=${BCW_HEAVY_LOCK:-/var/tmp/bcw/heavy.lock}

[[ $# -gt 0 ]] || { echo "usage: scripts/heavy.sh COMMAND [ARG...]" >&2; exit 2; }
renice -n 19 -p $$ > /dev/null
ionice -c 3 -p $$
[[ -z "${BCW_HEAVY:-}" ]] || exec "$@"

mkdir -p "$(dirname "$LOCK")"
flock -n "$LOCK" true || echo "heavy.sh: another heavy job runs, waiting for it" >&2
export BCW_HEAVY=1
# -o: what the job leaves behind (a wineserver) must not keep the lock
exec flock -o "$LOCK" "$@"
