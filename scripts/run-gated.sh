#!/bin/bash
# usage: [WEEKLY_CAP=0.85 CAP_UNTIL_EPOCH=<epoch>] run-gated.sh <name> <prompt-file>
# Weekly cap default 0.80. WEEKLY_CAP only applies while now < CAP_UNTIL_EPOCH
# (otherwise falls back to 0.80).
# 5h: start only below FIVE_START (default 0.60; a session uses ~20%).
set -euo pipefail
N=${1:?name}
PR=${2:?prompt-file}
ROOT=${ROOT:-$(cd "$(dirname "$0")/.." && pwd)}
OUT=$ROOT/prompts
WC=0.80
if [ -n "${WEEKLY_CAP:-}" ] && [ -n "${CAP_UNTIL_EPOCH:-}" ] && [ "$(date +%s)" -lt "$CAP_UNTIL_EPOCH" ]; then
  WC=$WEEKLY_CAP
fi
FS=${FIVE_START:-0.60}

probe() {
  cd /tmp && timeout 90 claude -p "say ok" --output-format stream-json --verbose --model haiku 2>/dev/null \
    | grep -o '"unifiedWindows".\{0,300\}' | head -1 || true
}
util() { echo "$1" | grep -o "\"$2\":{\"utilization\":[0-9.]*" | grep -o '[0-9.]*$' || true; }

P=$(probe)
F=$(util "$P" five_hour)
W=$(util "$P" seven_day)
echo "$(date -Is) probe five_hour=$F seven_day=$W weekly_cap=$WC"
[ -z "$W" ] && { echo "probe failed"; exit 2; }
awk "BEGIN{exit !($W>=$WC)}" && { echo "WEEKLY_CAP reached"; exit 3; }
awk "BEGIN{exit !($F>=$FS)}" && { echo "FIVE_HOUR_HIGH (>=$FS)"; exit 4; }

echo "$(date -Is) start $N"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=${CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS:-3600000}
export GIT_PAGER=cat GIT_EDITOR=true
mkdir -p "$OUT" "$CARGO_TARGET_DIR"
cd "$ROOT"
# Prefer acceptEdits for filesystem work. See docs/agents/claude-loop.md.
claude -p "$(cat "$PR")" \
  --permission-mode acceptEdits \
  --allowedTools "Bash Edit Write Read Glob Grep MultiEdit TodoWrite" \
  --output-format json \
  > "$OUT/$N.json" 2> "$OUT/$N.err" && RC=0 || RC=$?
echo "$(date -Is) end $N exit=$RC"
P=$(probe)
echo "after: five_hour=$(util "$P" five_hour) seven_day=$(util "$P" seven_day)"
# Only the newest HANDOFF section counts (up to the first "---" line); older sections are history.
if grep -q 'NEED_MANAGER' "$OUT/$N.json" 2>/dev/null \
  || awk '/^---$/{exit} {print}' "$ROOT/HANDOFF.md" 2>/dev/null | grep -q 'NEED_MANAGER'; then
  echo "NEED_MANAGER detected; loop must pause"
  exit 5
fi
