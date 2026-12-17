# SPDX-License-Identifier: GPL-2.0
# Unit checks of test-real.ps1 that need no bcw.exe and no Wine: it parses, and its pure functions (taken out of
# the script by its syntax tree, not run as a whole) answer as meant. usage: pwsh -File units.ps1 test-real.ps1
# Prints one line a check; the exit code is the number of wrong answers.
param([Parameter(Mandatory)][string]$Script)
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $Script).Path, [ref]$tokens, [ref]$errors)
$bad = 0
if ($errors.Count) { foreach ($e in $errors) { "WRONG parse: $($e.Extent.StartLineNumber): $($e.Message)" }; exit 1 }
'ok: parses'

$Utf8 = New-Object System.Text.UTF8Encoding($false)
foreach ($name in 'Partition-List', 'Quote-Arg', 'Unescape-Bcw', 'Escape-Manifest') {
    $f = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true))
    if ($f.Count -ne 1) { "WRONG: test-real.ps1 has $($f.Count) functions $name"; exit 1 }
    . ([scriptblock]::Create($f[0].Extent.Text))
}

function Check([string]$what, [string]$got, [string]$want) {
    if ($got -ceq $want) { "ok: $what -> $got" } else { "WRONG: $what -> '$got', want '$want'"; $script:bad++ }
}

# Partition numbers: accepted
foreach ($c in @(@('2,3', '2 3'), @('2, 3', '2 3'), @('2 3', '2 3'), @('0', '0'), @('4', '4'))) {
    Check "Partition-List '$($c[0])'" ((Partition-List $c[0]) -join ' ') $c[1]
}
Check 'Partition-List int[] 2,3' ((Partition-List ([int[]]@(2, 3))) -join ' ') '2 3'
# ... and refused
foreach ($c in '0,2', '2,2', 'x', '', '-1', '2;3', '1234') {
    try { $got = Partition-List $c; "WRONG: Partition-List accepted '$c' -> $got"; $bad++ }
    catch { "ok: Partition-List refused '$c': $($_.Exception.Message)" }
}

# One argument as the C runtime and Rust's std split a command line
foreach ($c in @(@('abc', 'abc'), @('', '""'), @('a b', '"a b"'), @('a"b', '"a\"b"'), @('C:\x\', 'C:\x\'),
        @('C:\a b\', '"C:\a b\\"'), @('a\"b c', '"a\\\"b c"'), @('Grüße ß', '"Grüße ß"'))) {
    Check "Quote-Arg '$($c[0])'" (Quote-Arg $c[0]) $c[1]
}

# bcw's escaped path -> bytes -> the manifest's form
foreach ($c in @(@('plain/name.txt', 'plain/name.txt'), @('a\\b', 'a\x5cb'), @('x\xffy', 'x\xffy'),
        @('sp ace', 'sp\x20ace'), @('ü', '\xc3\xbc'), @('😀', '\xf0\x9f\x98\x80'))) {
    Check "Escape-Manifest(Unescape-Bcw '$($c[0])')" (Escape-Manifest (Unescape-Bcw $c[0])) $c[1]
}
exit $bad
