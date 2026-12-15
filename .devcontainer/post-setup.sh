#!/bin/bash
# First start (safe to run again): rust toolchain, windows target, bcachefs-tools at the pin (UPSTREAM).
set -e
sudo chown -R vscode:vscode "$HOME" /opt/backups 2>/dev/null || true

command -v rustup >/dev/null || curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source "$HOME/.cargo/env"
rustup toolchain install stable
rustup default stable
rustup component add clippy rustfmt
rustup target add x86_64-pc-windows-gnu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"
SHA=$(upstream_field sha)
CLONE=$ROOT/bcachefs-tools
if [[ ! -d "$CLONE/.git" ]]; then
    git clone --no-checkout "$(upstream_field url)" "$CLONE"
    git -C "$CLONE" cat-file -e "$SHA^{commit}" 2>/dev/null || git -C "$CLONE" fetch origin "$SHA"
    git -C "$CLONE" checkout -q --detach "$SHA"
elif [[ "$(git -C "$CLONE" rev-parse HEAD)" != "$SHA" ]]; then
    echo "bcachefs-tools/ is not at the pin $SHA (patched, or another commit): left as it is"
fi

# Wine prefix (first run is slow)
wineboot -i >/dev/null 2>&1 || true

echo
echo "==> done. Next: scripts/apply-patches.sh, then bash .devcontainer/verify-setup.sh"
