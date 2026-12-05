#!/bin/bash
# First start (safe to run again): rust toolchain, windows target, bcachefs-tools checkout.
set -e
sudo chown -R vscode:vscode "$HOME" /opt/backups 2>/dev/null || true

command -v rustup >/dev/null || curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source "$HOME/.cargo/env"
rustup toolchain install stable
rustup default stable
rustup component add clippy rustfmt
rustup target add x86_64-pc-windows-gnu

WS="${PWD}"
if [ ! -d "$WS/bcachefs-tools/.git" ]; then
    git clone https://github.com/koverstreet/bcachefs-tools.git "$WS/bcachefs-tools"
fi

# Wine prefix (first run is slow)
wineboot -i >/dev/null 2>&1 || true

echo
echo "==> done. Next: bash .devcontainer/verify-setup.sh"
