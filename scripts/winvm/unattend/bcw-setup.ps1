# SPDX-License-Identifier: GPL-2.0
# First logon of the Windows 11 test VM: OpenSSH server with key-only login for the
# administrators' key, no device encryption, no sleep, no automatic updates. Log: C:\bcw-setup.log.
$ErrorActionPreference = 'Stop'
Start-Transcript -Path C:\bcw-setup.log
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sshDir = Join-Path $env:ProgramData 'ssh'
$attempts = 30

reg add HKLM\SYSTEM\CurrentControlSet\Control\BitLocker /v PreventDeviceEncryption /t REG_DWORD /d 1 /f
reg add HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU /v NoAutoUpdate /t REG_DWORD /d 1 /f
powercfg /hibernate off
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 3
powercfg /setactive SCHEME_CURRENT

# Microsoft's Win32-OpenSSH package on the stick: Windows Update's capability takes about 80 min
$msi = Join-Path $here 'OpenSSH-Win64.msi'
if (-not (Get-Service sshd -ErrorAction SilentlyContinue) -and (Test-Path $msi)) {
    $p = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', 'ADDLOCAL=Server' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "msiexec $msi exited $($p.ExitCode)" }
    # sshd starts its sftp subsystem, which scp speaks, through the shell: on PATH, as the capability's is
    $path = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    [Environment]::SetEnvironmentVariable('Path', "$path;$(Join-Path $env:ProgramFiles 'OpenSSH')", 'Machine')
}
if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {
    $name = (Get-WindowsCapability -Online -Name 'OpenSSH.Server*').Name
    for ($i = 1; ; $i++) {
        try { Add-WindowsCapability -Online -Name $name; break }
        catch {
            if ($i -ge $attempts) { throw }
            Write-Host "Add-WindowsCapability $name, attempt ${i}: $_"
            Start-Sleep -Seconds 20
        }
    }
}

# The first start writes the host keys and the default sshd_config.
Start-Service sshd
Stop-Service sshd
$config = Join-Path $sshDir 'sshd_config'
$keyOnly = "PubkeyAuthentication yes`r`nPasswordAuthentication no`r`nKbdInteractiveAuthentication no`r`n"
Set-Content -Path $config -Value ($keyOnly + (Get-Content -Raw $config)) -Encoding ascii -NoNewline

$keys = Join-Path $sshDir 'administrators_authorized_keys'
Copy-Item (Join-Path $here 'authorized_keys') $keys -Force
icacls $keys /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F'
if ($LASTEXITCODE -ne 0) { throw "icacls $keys failed" }

if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' `
        -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -Profile Any
}
Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Profile Any -Enabled True
Set-Service sshd -StartupType Automatic
Start-Service sshd

Set-Content -Path C:\bcw-setup.done -Value (Get-Date -Format o)
Stop-Transcript
