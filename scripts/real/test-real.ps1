# SPDX-License-Identifier: GPL-2.0
<#
.SYNOPSIS
  winbcachefs on a real Windows PC: reads a bcachefs filesystem with bcw.exe, read-only, and compares it with
  the manifest made on Linux. Writes one result file to send back. Guide: docs/real-windows-test.md.

.DESCRIPTION
  Never writes to any disk: it runs only bcw.exe's reading commands (version, show-super, list, cat, export
  into a folder in %TEMP% on another disk), and bcw.exe opens a disk for reading only. Nothing here changes a
  disk, a partition or a volume. A disk needs an administrator's PowerShell; an image file does not.

.EXAMPLE
  .\test-real.ps1 -SelfTest
  .\test-real.ps1                                   (lists the disks and asks which)
  .\test-real.ps1 -Disk 2 -Partition 1 -Manifest .\ssd.tsv
  .\test-real.ps1 -Disk 2 -Partition 2,3 -Manifest .\two.tsv   (one filesystem on two partitions)
  .\test-real.ps1 -Image D:\fs.img -Manifest .\fs.tsv
  .\test-real.ps1 -Image D:\a.img,D:\b.img -Manifest .\ab.tsv
#>
param(
    [switch]$SelfTest,
    [int]$Disk = -1,
    [int[]]$Partition = @(),
    [string[]]$Image,
    [string]$Manifest,
    [switch]$Encrypted,
    [string]$Out
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Bcw = Join-Path $Here 'bcw.exe'
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$Report = New-Object System.Collections.Generic.List[string]
$Results = New-Object System.Collections.Generic.List[object]
$DiffsShown = 30
$Script:Passphrase = $null

function Say([string]$line) {
    Write-Host $line
    $Report.Add($line)
}

function Record([string]$name, [bool]$ok, [string]$detail) {
    $word = if ($ok) { 'PASS' } else { 'FAIL' }
    $Results.Add([pscustomobject]@{ Name = $name; Ok = $ok })
    Say ("{0,-4} {1}: {2}" -f $word, $name, $detail)
}

function Skip([string]$name, [string]$why) {
    Say ("SKIP {0}: {1}" -f $name, $why)
}

# One argument as the C runtime and Rust's std split a command line.
function Quote-Arg([string]$a) {
    if ($a.Length -gt 0 -and $a -notmatch '[\s"]') { return $a }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('"')
    $slashes = 0
    foreach ($ch in $a.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$sb.Append([char]'\', 2 * $slashes + 1) }
        elseif ($slashes) { [void]$sb.Append([char]'\', $slashes) }
        $slashes = 0
        [void]$sb.Append($ch)
    }
    [void]$sb.Append([char]'\', 2 * $slashes)
    [void]$sb.Append('"')
    return $sb.ToString()
}

# bcw.exe with @args: exit code, stdout (bytes, or its sha256 with -Hash), stderr. stdin is a pipe with the
# passphrase on it, or empty, so a locked filesystem is refused at once instead of waiting.
function Invoke-Bcw([string[]]$Arguments, [switch]$Hash) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Bcw
    $psi.Arguments = ($Arguments | ForEach-Object { Quote-Arg $_ }) -join ' '
    $psi.UseShellExecute = $false
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardErrorEncoding = $Utf8
    $p = [System.Diagnostics.Process]::Start($psi)
    $err = $p.StandardError.ReadToEndAsync()
    try {
        if ($Script:Passphrase) {
            $bytes = $Utf8.GetBytes($Script:Passphrase + "`n")
            $p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
        }
        $p.StandardInput.Close()
    } catch [System.IO.IOException] {
        # bcw did not read it: it never asked
    }
    $stdout = $p.StandardOutput.BaseStream
    if ($Hash) {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $data = ($sha.ComputeHash($stdout) | ForEach-Object { $_.ToString('x2') }) -join ''
    } else {
        $ms = New-Object System.IO.MemoryStream
        $stdout.CopyTo($ms)
        $data = $ms.ToArray()
    }
    $p.WaitForExit()
    return [pscustomobject]@{ Code = $p.ExitCode; Out = $data; Err = $err.Result }
}

function Last-Lines([string]$text, [int]$n) {
    $lines = @($text -split "`r?`n" | Where-Object { $_ -ne '' })
    return ($lines | Select-Object -Last $n) -join ' | '
}

# What bcw said last on stderr, if it failed.
function Fail-Text($r) {
    if ($r.Code -eq 0) { return '' }
    return Last-Lines $r.Err 2
}

# bcw's escaped path (UTF-8, \\ and \xHH) -> its bytes.
function Unescape-Bcw([string]$s) {
    $out = New-Object System.Collections.Generic.List[byte]
    $i = 0
    while ($i -lt $s.Length) {
        if ($s[$i] -eq '\' -and $i + 1 -lt $s.Length -and $s[$i + 1] -eq '\') {
            $out.Add(0x5c); $i += 2
        } elseif ($s[$i] -eq '\' -and $i + 3 -lt $s.Length -and $s[$i + 1] -eq 'x') {
            $out.Add([Convert]::ToByte($s.Substring($i + 2, 2), 16)); $i += 4
        } else {
            $len = if ([char]::IsHighSurrogate($s[$i])) { 2 } else { 1 }
            $out.AddRange($Utf8.GetBytes($s.Substring($i, $len))); $i += $len
        }
    }
    return , $out.ToArray()
}

# bytes -> the manifest's form: printable ASCII but `\` as itself, every other byte \xHH.
function Escape-Manifest([byte[]]$b) {
    $sb = New-Object System.Text.StringBuilder
    foreach ($c in $b) {
        if ($c -ge 0x21 -and $c -lt 0x7f -and $c -ne 0x5c) { [void]$sb.Append([char]$c) }
        else { [void]$sb.Append(('\x{0:x2}' -f $c)) }
    }
    return $sb.ToString()
}

# `bcw list -R` -> entries: Path (manifest form), Bytes, Kind, Perm, Size, Mtime, Target, Sha256.
function Parse-Listing([string]$text) {
    $entries = New-Object System.Collections.Generic.List[object]
    foreach ($line in ($text -split "`n")) {
        $line = $line.TrimEnd("`r")
        if ($line -eq '') { continue }
        $f = $line.Split([char[]]@(' '), 5)
        $rest, $target = $f[4], '-'
        if ($f[0] -eq 'l') {
            $k = $rest.LastIndexOf(' -> ')
            $target = Escape-Manifest (Unescape-Bcw $rest.Substring($k + 4))
            $rest = $rest.Substring(0, $k)
        }
        $bytes = Unescape-Bcw $rest
        $size = if ('f', 'l' -contains $f[0]) { $f[2] } else { '0' }
        $entries.Add([pscustomobject]@{
            Path = Escape-Manifest $bytes; Bytes = $bytes; Kind = $f[0]; Perm = $f[1]; Size = $size
            Mtime = $f[3]; Target = $target; Sha256 = '-'
        })
    }
    return $entries.ToArray()
}

function Is-LostFound([string]$path) {
    return $path -eq 'lost+found' -or $path.StartsWith('lost+found/')
}

# A manifest file (schema v1, bcachefs-test-images' lib/bti/manifest.py) -> path -> its fields, as one dictionary that tells case apart.
function Read-Manifest([string]$file) {
    $m = New-Object 'System.Collections.Generic.Dictionary[string,string[]]' ([StringComparer]::Ordinal)
    foreach ($line in [System.IO.File]::ReadAllLines($file, $Utf8)) {
        if ($line.StartsWith('# ') -or $line -eq '') { continue }
        $f = $line.Split("`t")
        if (-not (Is-LostFound $f[0])) { $m[$f[0]] = $f }
    }
    return , $m
}

function Write-Manifest($entries, [string]$file) {
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("# path`tkind`tperm`tsize`tmtime`tsha256`ttarget (bytes as \xHH)")
    foreach ($e in ($entries | Sort-Object -Property Path -CaseSensitive)) {
        $lines.Add(($e.Path, $e.Kind, $e.Perm, $e.Size, $e.Mtime, $e.Sha256, $e.Target) -join "`t")
    }
    [System.IO.File]::WriteAllLines($file, $lines, $Utf8)
}

# What differs, as scripts/real/manifest.py compare counts it.
function Compare-Manifests($want, $got) {
    $diffs = New-Object System.Collections.Generic.List[string]
    $names = 'path', 'kind', 'perm', 'size', 'mtime', 'sha256', 'target'
    foreach ($p in $want.Keys) {
        if (-not $got.ContainsKey($p)) { $diffs.Add("missing on Windows: $p"); continue }
        $w, $g = $want[$p], $got[$p]
        $fields = @(1, 2, 6)
        if ('f', 'l' -contains $w[1]) { $fields += 3, 4 }
        if ($w[1] -eq 'f') { $fields += 5 }
        foreach ($i in $fields) {
            if ($w[$i] -cne $g[$i]) { $diffs.Add("${p}: $($names[$i]) $($w[$i]), Windows $($g[$i])") }
        }
    }
    foreach ($p in $got.Keys) {
        if (-not $want.ContainsKey($p)) { $diffs.Add("only on Windows: $p") }
    }
    return , $diffs
}

function File-Sha([string]$path) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $s = [System.IO.File]::OpenRead($path)
    try { return ($sha.ComputeHash($s) | ForEach-Object { $_.ToString('x2') }) -join '' }
    finally { $s.Dispose() }
}

function Is-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function WinFsp-Version {
    foreach ($key in 'HKLM:\SOFTWARE\WOW6432Node\WinFsp', 'HKLM:\SOFTWARE\WinFsp') {
        $props = Get-ItemProperty -Path $key -ErrorAction SilentlyContinue
        if ($props -and $props.PSObject.Properties['InstallDir']) {
            $dir = $props.InstallDir
            $dll = Join-Path $dir 'bin\winfsp-x64.dll'
            if (Test-Path -LiteralPath $dll) { return (Get-Item -LiteralPath $dll).VersionInfo.ProductVersion }
            return "installed in $dir"
        }
    }
    return $null
}

function Show-Disks {
    Get-Disk | Sort-Object Number | Format-Table -AutoSize Number, FriendlyName, BusType,
        @{ n = 'Size (GB)'; e = { [math]::Round($_.Size / 1GB, 1) } }, PartitionStyle, IsSystem, IsBoot |
        Out-Host
    Get-Partition | Sort-Object DiskNumber, PartitionNumber | Format-Table -AutoSize DiskNumber,
        PartitionNumber, @{ n = 'Size (GB)'; e = { [math]::Round($_.Size / 1GB, 1) } }, Type, DriveLetter |
        Out-Host
}

# Partition numbers, given as "2,3", "2 3" or 2,3: the members of one filesystem. 0 (the whole disk) stands alone.
function Partition-List($value) {
    $items = @($value | ForEach-Object { "$_" -split '[,\s]+' } | Where-Object { $_ -ne '' })
    if (-not $items.Count) { throw 'no partition number given' }
    $nums = @(foreach ($i in $items) {
        if ($i -notmatch '^\d{1,3}$') { throw "'$i' is not a partition number" }
        [int]$i
    })
    if ($nums.Count -gt 1 -and $nums -contains 0) { throw '0, the whole disk, cannot go with partitions' }
    if (@($nums | Select-Object -Unique).Count -ne $nums.Count) { throw "a partition is given twice: $($items -join ',')" }
    return , [int[]]$nums
}

# The device path of disk @n, or of its partitions @parts joined by ';' as bcw takes the members of one
# filesystem (0: the whole disk), after the checks.
function Disk-Path([int]$n, [int[]]$parts) {
    $d = Get-Disk -Number $n -ErrorAction SilentlyContinue
    if (-not $d) { throw "there is no disk $n" }
    if ($d.IsSystem -or $d.IsBoot) { throw "disk $n holds Windows itself; pick the disk with the bcachefs filesystem" }
    if ($parts[0] -eq 0) { return "\\.\PhysicalDrive$n" }
    $paths = foreach ($part in $parts) {
        $p = Get-Partition -DiskNumber $n -PartitionNumber $part -ErrorAction SilentlyContinue
        if (-not $p) { throw "disk $n has no partition $part" }
        "\\.\Harddisk${n}Partition$part"
    }
    return $paths -join ';'
}

# Every file's sha256: one export into %TEMP% if it fits there and is not on the disk read, else one
# `bcw cat` a file (slower, but any name and no space needed).
function Hash-Files($entries, [string]$source, [string]$tmpRoot) {
    $files = @($entries | Where-Object { $_.Kind -eq 'f' })
    $total = [int64]0
    foreach ($e in $files) { $total += [int64]$e.Size }
    $how = 'cat'
    $drive = (Get-Item -LiteralPath $tmpRoot).PSDrive
    $tempPart = Get-Partition -DriveLetter $drive.Name -ErrorAction SilentlyContinue
    $tempDisk = if ($tempPart) { $tempPart.DiskNumber } else { -1 }
    if ($Disk -ge 0 -and $tempDisk -eq $Disk) {
        Say "note: %TEMP% is on disk $Disk, the disk read: no export, one cat a file"
    } elseif ($drive.Free -gt 2 * [double]$total + 1GB) {
        $dir = Join-Path $tmpRoot ('bcw-export-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        $r = Invoke-Bcw @('export', '--no-limit', $source, $dir)
        if ($r.Code -eq 0) {
            $how = 'export'
            foreach ($e in $files) {
                $rel = $Utf8.GetString($e.Bytes).Replace('/', '\')
                $e.Sha256 = File-Sha ('\\?\' + (Join-Path $dir $rel))
            }
        } else {
            Say "note: export ended with exit $($r.Code) ($(Last-Lines $r.Err 1)); one cat a file instead"
        }
        if (Test-Path -LiteralPath $dir) { cmd /c "rd /s /q `"\\?\$dir`"" | Out-Null }
    } else {
        Say "note: not $total bytes free twice over in $tmpRoot; one cat a file"
    }
    if ($how -eq 'cat') {
        $i = 0
        foreach ($e in $files) {
            $i++
            Write-Progress -Activity 'bcw cat' -Status "$i of $($files.Count)" -PercentComplete (100 * $i / [math]::Max(1, $files.Count))
            $r = Invoke-Bcw @('cat', '--no-limit', $source, $e.Path) -Hash
            $e.Sha256 = if ($r.Code -eq 0) { $r.Out } else { "cat-exit-$($r.Code)" }
        }
        Write-Progress -Activity 'bcw cat' -Completed
    }
    return "$how, $($files.Count) files, $total bytes"
}

# The checks on @source; @want: the native manifest, or $null; @unclean: it must open as unclean. True if all passed.
function Test-Source([string]$name, [string]$source, [string]$want, [string]$keep, [bool]$unclean = $false) {
    Say ''
    Say "== $name : $source"
    $before = $Results.Count
    $r = Invoke-Bcw @('show-super', $source)
    $super = $Utf8.GetString($r.Out)
    Record 'show-super' ($r.Code -eq 0 -and $super -match 'UUID') "exit $($r.Code) $(Fail-Text $r)"
    if ($r.Err -match '\binvalid_sb_(layout|magic)\b') {
        Say "No bcachefs superblock on $source : pick the partition (or disk) that holds the filesystem."
    } elseif ($r.Code -eq 4 -and $r.Err -match 'passphrase_rejected') {
        Say 'The passphrase was refused: run again and type it once more.'
    } elseif ($r.Code -eq 4 -and $r.Err -match 'no_encryption_key|passphrase') {
        Say 'This filesystem is encrypted: run again with -Encrypted, which asks for the passphrase once.'
    }
    foreach ($l in @($super -split "`n" | Select-Object -First 12)) { if ($l.Trim()) { Say "    $($l.TrimEnd())" } }
    if ($super -match '(?m)^Devices:\s+(\d+)') {
        $members, $given = [int]$Matches[1], @($source -split ';').Count
        Say "    members: $members, given: $given"
        if ($members -gt $given) {
            Say "This filesystem has $members members, $given given: give all of them (-Partition 2,3 or -Image a.img,b.img); with one missing it reads degraded or not at all."
        }
    }
    $r = Invoke-Bcw @('list', $source)
    Record 'list' ($r.Code -eq 0) "exit $($r.Code), $(@($Utf8.GetString($r.Out) -split "`n" | Where-Object { $_ }).Count) entries at the top $(Fail-Text $r)"
    $wasUnclean = $r.Err -match 'recovering from unclean shutdown'
    if ($unclean) {
        Record 'unclean' $wasUnclean 'opened as unclean (not cleanly unmounted), read-only: its journal read in memory'
    } elseif ($wasUnclean) {
        Say '    opened as unclean (not cleanly unmounted), read-only: its journal read in memory'
    }
    $r = Invoke-Bcw @('list', '-R', $source)
    $entries = @()
    if ($r.Code -eq 0) {
        $entries = @(Parse-Listing $Utf8.GetString($r.Out) | Where-Object { -not (Is-LostFound $_.Path) })
    }
    Record 'list -R' ($r.Code -eq 0) "exit $($r.Code), $($entries.Count) paths (lost+found left out) $(Fail-Text $r)"
    if ($r.Code -ne 0) { return $false }

    $native = $null
    if ($want) { $native = Read-Manifest $want }
    $sample = @($entries | Where-Object { $_.Kind -eq 'f' } | Sort-Object -Property { [int64]$_.Size } | Select-Object -Last 3)
    foreach ($e in $sample) {
        $r = Invoke-Bcw @('cat', '--no-limit', $source, $e.Path) -Hash
        $ok = $r.Code -eq 0
        $detail = "exit $($r.Code), sha256 $($r.Out) $(Fail-Text $r)"
        if ($native -and $native.ContainsKey($e.Path)) {
            $ok = $ok -and $r.Out -eq $native[$e.Path][5]
            $detail += ", Linux $($native[$e.Path][5])"
        }
        Record "cat $($e.Path)" $ok $detail
    }
    Skip 'mount' 'not supported yet (docs/gaps.md G9): bcw.exe has no WinFsp mount'

    $how = Hash-Files $entries $source $env:TEMP
    Write-Manifest $entries $keep
    Say "Windows manifest ($how): $keep"
    if ($native) {
        $got = Read-Manifest $keep
        $diffs = Compare-Manifests $native $got
        Record 'manifest' ($diffs.Count -eq 0) "$($native.Count) paths on Linux, $($got.Count) on Windows, $($diffs.Count) differences"
        foreach ($d in ($diffs | Select-Object -First $DiffsShown)) { Say "    $d" }
    } else {
        Skip 'manifest' 'no Linux manifest given (-Manifest): the Windows one is kept for a later comparison'
    }
    return -not (@($Results | Select-Object -Skip $before | Where-Object { -not $_.Ok }).Count)
}

# ---- main ----
if (-not (Test-Path -LiteralPath $Bcw)) { throw "bcw.exe is not next to this script ($Here)" }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
if (-not $Out) { $Out = Join-Path (Get-Location) "bcw-result-$stamp.txt" }
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$version = Invoke-Bcw @('version')
Say "winbcachefs real-Windows test, $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')"
Say "bcw.exe: $($Utf8.GetString($version.Out).Trim())"
Say "Windows: $($os.Caption) $($os.Version) build $($os.BuildNumber), $($os.OSArchitecture)"
Say "Machine: $($cs.Manufacturer) $($cs.Model); hypervisor present: $($cs.HypervisorPresent)"
Say "PowerShell: $($PSVersionTable.PSVersion); administrator: $(Is-Admin)"
$fsp = WinFsp-Version
if ($fsp) { Say "WinFsp: $fsp" } else { Say 'WinFsp: not installed (not needed yet: there is no mount; see README.txt)' }

$work = Join-Path $env:TEMP "bcw-real-$stamp"
New-Item -ItemType Directory -Path $work | Out-Null
$all = $true
try {
    if ($SelfTest) {
        # one manifest a filesystem, ROW.tsv; its image ROW.img, or its members ROW-0.img, ROW-1.img, ...
        $dir = Join-Path $Here 'selftest'
        foreach ($tsv in Get-ChildItem -LiteralPath $dir -Filter *.tsv) {
            $row = $tsv.BaseName
            $imgs = @(Get-ChildItem -LiteralPath $dir -Filter *.img | Where-Object { $_.BaseName -cmatch ('^' + [regex]::Escape($row) + '(-\d+)?$') } |
                Sort-Object Name | ForEach-Object { $_.FullName })
            if (-not $imgs.Count) { Record "self-test $row" $false 'no image beside its manifest'; $all = $false; continue }
            $keep = Join-Path $work "$row.windows.tsv"
            $all = (Test-Source "self-test $row" ($imgs -join ';') $tsv.FullName $keep ($row -ceq 'unclean')) -and $all
        }
    } else {
        if ($Image) {
            $source = @($Image | ForEach-Object { (Resolve-Path -LiteralPath $_).Path }) -join ';'
        } else {
            if (-not (Is-Admin)) { throw 'reading a disk needs an administrator: start PowerShell with "Run as administrator"' }
            if ($Disk -lt 0) {
                Show-Disks
                $Disk = [int](Read-Host 'Number of the disk with the bcachefs filesystem')
                if (-not $Partition) {
                    $Partition = Partition-List (Read-Host 'Its partition number; several for one filesystem on more than one, e.g. 2,3 (0: the whole disk, no partition table)')
                }
            }
            $parts = [int[]]@(0)
            if ($Partition) { $parts = Partition-List $Partition }
            $d = Get-Disk -Number $Disk
            Say "Disk $Disk : $($d.FriendlyName), $($d.BusType), $($d.Size) bytes, $($d.PartitionStyle), partition $($parts -join ',')"
            $source = Disk-Path $Disk $parts
        }
        if ($Encrypted) {
            $secure = Read-Host 'Passphrase' -AsSecureString
            $Script:Passphrase = [Runtime.InteropServices.Marshal]::PtrToStringUni(
                [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
        }
        $want = $null
        if ($Manifest) { $want = (Resolve-Path -LiteralPath $Manifest).Path }
        $all = Test-Source 'filesystem' $source $want (Join-Path $work 'windows.tsv')
    }
} catch {
    Record 'run' $false $_.Exception.Message
    $all = $false
} finally {
    $Script:Passphrase = $null
}

Say ''
$fails = @($Results | Where-Object { -not $_.Ok }).Count
if ($all -and $fails -eq 0) { Say "RESULT: PASS ($($Results.Count) checks)" }
else { Say "RESULT: FAIL ($fails of $($Results.Count) checks failed)" }
$Report.Add('')
foreach ($m in Get-ChildItem -LiteralPath $work -Filter *.tsv) {
    $Report.Add("---- $($m.Name)")
    $Report.AddRange([System.IO.File]::ReadAllLines($m.FullName, $Utf8))
}
[System.IO.File]::WriteAllLines($Out, $Report, $Utf8)
Write-Host "Result file: $Out  (send this one file back)"
if ($all -and $fails -eq 0) { exit 0 } else { exit 1 }
