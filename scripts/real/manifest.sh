#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# The native manifest of a bcachefs filesystem on Linux, for the test on a real Windows PC
# (docs/real-windows-test.md). Read-only: a tree must be on a read-only mount, a device or image is read by
# bcw, which opens it read-only. Never writes to the device.
# usage: scripts/real/manifest.sh DIR OUT.tsv                 the tree of a filesystem mounted with -o ro
#        scripts/real/manifest.sh --bcw BCW SOURCE OUT.tsv    a device or image, read by bcw built for Linux
#        scripts/real/manifest.sh compare WANT.tsv GOT.tsv    two manifests; exit 1 if they differ
set -euo pipefail
exec python3 -I "$(dirname "$0")/manifest.py" "$@"
