# SPDX-License-Identifier: GPL-2.0
# Stand-ins for the Windows-only commands test-real.ps1 calls on the paths the harness runs (run.sh loads this
# first). What they replace and what stays untested: docs/real-windows-test.md, "How the kit is tested here".

# CIM (WMI): the report's Windows and machine lines only.
function global:Get-CimInstance([string]$Class) {
    [pscustomobject]@{ Caption = 'Linux pwsh harness'; Version = '0'; BuildNumber = '0'; OSArchitecture = 'x64'
        Manufacturer = 'none'; Model = 'harness'; HypervisorPresent = $true }
}

# Storage module: %TEMP% is on no Windows partition, so the export is never refused for being on the disk read.
function global:Get-Partition { $null }

# cmd's `rd /s /q "\\?\DIR"`, which removes the export folder.
function global:cmd { if ("$args" -match '\\\\\?\\([^"]+)') { Remove-Item -Recurse -Force -LiteralPath $Matches[1] } }
