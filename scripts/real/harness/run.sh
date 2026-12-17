#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# A kit's test-real.ps1 on Linux PowerShell, its bcw.exe under Wine (docs/real-windows-test.md, "How the kit is
# tested here"). usage: run.sh KIT.zip WORK [ARGS...]
#   KIT.zip  what scripts/real/kit.sh made; WORK  a directory, replaced; ARGS  test-real.ps1's (no spaces)
# $PWSH is the pwsh to run (check.sh finds it). Unix paths in ARGS reach bcw.exe as Z:\ paths.
set -euo pipefail
[[ $# -ge 2 ]] || { echo "usage: run.sh KIT.zip WORK [ARGS...]" >&2; exit 2; }
zip=$1 work=$2
shift 2
H=$(cd "$(dirname "$0")" && pwd)
rm -rf "$work"
mkdir -p "$work/temp"
python3 -I -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$zip" "$work"
kit=$(echo "$work"/winbcachefs-real-kit-*)
[[ -f "$kit/test-real.ps1" ]] || { echo "run.sh: no kit in $zip" >&2; exit 2; }

# bcw.exe -> a wrapper that runs the real one under Wine, each Unix path (or ;-list of them) as Z:\...
mv "$kit/bcw.exe" "$kit/bcw.real.exe"
cat >"$kit/bcw.exe" <<W
#!/bin/bash
args=()
for a in "\$@"; do
  if [[ \$a == /* ]]; then
    out=""; IFS=';' read -ra parts <<<"\$a"
    for p in "\${parts[@]}"; do out+="\${out:+;}Z:\${p//\//\\\\}"; done
    a=\$out
  fi
  args+=("\$a")
done
exec wine "$kit/bcw.real.exe" "\${args[@]}"
W
chmod +x "$kit/bcw.exe"

# Two functions of the script cannot run on Linux; the copy gets stand-ins (the original stays in the zip):
# Is-Admin asks Windows' security API -> never an administrator; File-Sha opens \\?\C:\... -> the plain path.
python3 -I - "$kit/test-real.ps1" <<'P'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s, n1 = re.subn(r"function Is-Admin \{.*?\n\}\n", "function Is-Admin { return $false }\n", s, flags=re.S)
s, n2 = re.subn(r"(function File-Sha\(\[string\]\$path\) \{\n)",
                r"\1    $path = $path.Replace('\\\\?\\', '').Replace('\\', '/')\n", s)
if n1 != 1 or n2 != 1:
    sys.exit("run.sh: test-real.ps1 no longer has the Is-Admin and File-Sha this harness replaces")
open(p, "w", encoding="utf-8").write(s)
P

cd "$kit"
export TEMP="$work/temp" WINEDEBUG=-all WINEPREFIX=${WINEPREFIX:-/var/tmp/bcw/wineprefix}
exec "${PWSH:?run.sh: set PWSH}" -NoProfile -Command ". '$H/prelude.ps1'; & ./test-real.ps1 $*; exit \$LASTEXITCODE"
