#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# PowerShell for Linux, pinned: runs the real-Windows kit's test-real.ps1 here (scripts/real/harness/).
# usage: install-pwsh.sh DIR [TARBALL]
#   DIR      where pwsh goes (DIR/pwsh); the Dockerfile uses /opt/pwsh, without root /var/tmp/bcw/pwsh-7.4.22
#   TARBALL  the release tarball if already downloaded; otherwise it is fetched from GitHub
# The sha256 is checked either way; DIR is replaced only after the check.
# Needs libicu (libicu76 in the Dockerfile); libssl3 and libgssapi-krb5-2 come with curl.
set -euo pipefail
VERSION=7.4.22
NAME=powershell-$VERSION-linux-x64.tar.gz
SHA256=9de443bef974f219c98a33b0f4096aace7f30b42188f37a1b14c5da7e82c8a6a
URL=https://github.com/PowerShell/PowerShell/releases/download/v$VERSION/$NAME

die() { echo "install-pwsh: $*" >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 ]] || die "usage: install-pwsh.sh DIR [TARBALL]"
dir=$1 tarball=${2:-}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [[ -z "$tarball" ]]; then
  tarball=$tmp/$NAME
  curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$tarball" "$URL"
fi
echo "$SHA256  $tarball" | sha256sum -c --quiet - || die "$tarball is not $NAME (sha256 differs)"
mkdir "$tmp/x"
tar -xzf "$tarball" -C "$tmp/x"
chmod 0755 "$tmp/x/pwsh"
"$tmp/x/pwsh" -NoProfile -NonInteractive -Command '$PSVersionTable.PSVersion.ToString()' | grep -qx "$VERSION" ||
  die "the unpacked pwsh does not start or is not $VERSION (libicu missing?)"
rm -rf "$dir"
mkdir -p "$(dirname "$dir")"
mv "$tmp/x" "$dir"
echo "install-pwsh: PowerShell $VERSION in $dir"
