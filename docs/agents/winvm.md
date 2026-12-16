# The Windows 11 test VM

A headless Windows 11 Pro VM under QEMU/KVM in the dev container, rebuilt from `scripts/winvm/` alone, so
the port can be tested on real Windows and not only under Wine. What it proves: Windows user mode on a
virtual machine. Not raw disks, not WinFsp, not hardware ([AGENTS.md](../../AGENTS.md) 1.5).

## What it is

| Part | Choice |
|---|---|
| Media | `scripts/winvm/winvm.lock` pins the Windows 11 ISO (build 26300, en-US) and virtio-win 0.1.302 by SHA-256; `create.sh` checks both. The ISOs are fetched by hand into `/vm` |
| Firmware | OVMF `OVMF_CODE_4M.secboot.fd` with `OVMF_VARS_4M.ms.fd` (Microsoft keys): Secure Boot on; the ISO's loader is signed by Windows Production PCA 2011, which these keys hold |
| TPM | swtpm 0.7.1, TPM 2.0 over a socket, state in `$WINVM_DIR/tpm`. No `swtpm_setup` (not installed): swtpm makes a fresh TPM itself, without an EK certificate, which setup does not ask for. No LabConfig bypass |
| Machine | q35, KVM, `-cpu host` with Hyper-V hints, 2 vCPUs, 4 GiB (`WINVM_MEM`, at most 6 GiB on this box), 80 GB qcow2 |
| Devices | Disk and DVD on q35's AHCI, network e1000e: Windows has drivers for both in the box, so setup needs no driver path and no guess at drive letters. virtio (viostor, NetKVM) would be faster; the virtio-win ISO is pinned for that switch, not used yet |
| Network | QEMU user networking; the only forward is `127.0.0.1:2222` to the guest's port 22. The guest reaches the internet; setup no longer needs it (OpenSSH comes from the stick) |
| Display | none; `screen.sh` saves the screen as PNG through QMP (`$WINVM_DIR/qmp.sock`) |

The CPU, an i5-6300U, is not on Windows 11's CPU list; a clean install from the ISO does not check that list.

## The unattended install

`create.sh` writes `$WINVM_DIR/unattend/` and gives it to the VM as a read-only FAT USB stick (QEMU's vvfat,
so no `xorriso` or `mtools` is needed); Windows setup finds `autounattend.xml` at the root of removable media.
It holds: Windows 11 Pro by its image name and the generic install key (`VK7JG-...`, installs, never
activates); disk 0 as EFI, MSR and Windows partitions; no device encryption; local administrator `bcw` with a
random password (`$WINVM_DIR/password`, only for the one automatic logon); at first logon `bcw-setup.ps1`.
That script installs OpenSSH from the stick: Microsoft's `OpenSSH-Win64-v10.4.0.0.msi` (PowerShell/Win32-OpenSSH
release 10.4.0.0p1, server only), pinned in `winvm.lock` by the SHA-256 GitHub publishes for the asset and
fetched by hand into `/vm/openssh/` as the ISOs are; without the file on the stick it falls back to Windows
Update's `OpenSSH.Server` capability. The package's directory goes on the machine PATH: sshd starts its sftp
subsystem, which scp speaks, through the shell (without it every scp ends "Connection closed"). It then writes `PasswordAuthentication no` into
`sshd_config`, installs the public half of `$WINVM_DIR/id_ed25519` as `administrators_authorized_keys`
(Administrators and SYSTEM only), opens port 22, turns off hibernation, sleep and automatic updates, and
writes `C:\bcw-setup.done`. `create.sh` presses space during the first 30 s (the ISO asks for a key to boot
from DVD), waits until ssh can read that file, shuts down and saves the snapshot `clean`.

## Use

```sh
scripts/winvm/create.sh            # from nothing to the snapshot `clean` (--force replaces a VM)
scripts/winvm/create.sh --resume   # rejoin an install whose create.sh was stopped; the VM runs on alone
scripts/winvm/start.sh             # boot from the disk, wait for ssh; stop.sh shuts down (--force: plug)
scripts/winvm/start.sh --usb-disk F # also F, a raw image, as a read-only USB disk (repeatable)
scripts/winvm/status.sh            # disk, snapshots, running, ssh
scripts/winvm/ssh.sh 'ver'         # cmd.exe as bcw, an administrator
scripts/winvm/copy-in.sh bcw.exe C:/bcw/    # scp; copy-out.sh C:/bcw/out.txt .
scripts/winvm/snapshot.sh save|restore|delete NAME; snapshot.sh list
scripts/winvm/screen.sh            # $WINVM_DIR/screen.png
scripts/winvm/corpus.sh BUNDLE RESULTS      # corpus.py check-bundle in the VM, from `clean`; see below
scripts/winvm/kit-check.sh ZIP OUT DISK:PART:MANIFEST...   # the real-Windows kit, from `clean`
```

Snapshots are taken with the VM stopped: a qcow2 internal snapshot of the disk, and copies of the UEFI
variables and the TPM state in `$WINVM_DIR/snapshots/NAME/`, so a restore brings all three back together.
Live (`savevm`) snapshots are not possible: the UEFI variable store is a raw pflash file. Go back to a fresh
Windows with `snapshot.sh restore clean`.

Everything the VM writes is under `$WINVM_DIR` (default `/vm/winvm`), outside the repository: disk, keys,
password, TPM state, logs. Never commit any of it.

**The spare VM** (owner, 2026-12-16): `/vm/winvm-msi` is a second VM of the same install, built in session W2b
with the pinned OpenSSH package, snapshot `clean`, ssh on port 2223. Every script takes it with
`WINVM_DIR=/vm/winvm-msi WINVM_SSH_PORT=2223`. It stays, for when `/vm/winvm` is busy or broken.

**What the VM proves:** Windows user mode on a virtual machine. It is no evidence for alpha or beta (owner,
2026-12-16, [decisions](decisions.md)): a workflow reaches alpha only on a real Windows PC.

## The corpus in the VM

`scripts/winvm/corpus.sh BUNDLE RESULTS` runs `corpus.py check-bundle` on Windows, as CI's
`port-windows-corpus` job does: it builds `bcw.exe` (windows-gnu, release), restores `clean`, boots, copies in
`bcw.exe`, `scripts/corpus/` and the bundle, runs the checks in the guest, copies the counts out to RESULTS (all
it printed to `RESULTS.log`) and stops the VM. BUNDLE comes from `scripts/port-tests.sh bundle WORK ORACLE DIR`
on this box, or CI's `corpus-bundle` artifact.

Python in the guest is Python.org's **embeddable package** for Windows amd64, pinned in `winvm.lock` by the
SHA-256 python.org publishes on the release page (checked by hand when pinned, by the script on every run). It is
fetched by hand into `/vm/python/`, as the ISOs are, and unpacked in the guest; nothing is installed. Chosen over
running the checks from Linux over ssh: corpus.py then runs exactly as on CI's Windows runner (its `ON_WINDOWS`
path, Windows paths, files hashed where they were written), and no second way of calling bcw.exe exists.

Then, still in the same boot, `scripts/winvm/console.py` types passphrases at bcw.exe's prompt in a real
Windows console (gaps G11): from this box over `ssh -tt`, so Windows' sshd gives the session a pseudo console
(ConPTY), and a local pty of ours sees what that console shows. With a pty Windows' sshd ends every session
with status 0, so the remote is `cmd /v:on /c "... & echo bcw-exit=!errorlevel!"`. Cases: the right
passphrase; a wrong one then the right; a wrong one then end of input (Ctrl-Z, Enter); a non-ASCII passphrase
(`Grüße-ß`, on `umlaut.img`: the bundle's `encrypted.img` with its passphrase changed by the Linux oracle's
`set-passphrase`, made by `corpus.sh`); Ctrl-C at the prompt, after which cmd's `set /p` must echo again. Each
wants the exit code, the number of prompts and refusals, the listing of bcw on Linux (from the bundle) and no
passphrase on screen. The control is cmd's own prompt, `set /p`, which echoes: the typed text must be seen there, or "not
shown" proves nothing. `corpus.sh` exits 0 only if both parts pass.

## Measured (session W1, 2026-12-15, this box, other sessions running)

- `create.sh`: 09:39-11:45 UTC, **125 min** to the first ssh login. Screenshots: the desktop by minute 56,
  with `Add-WindowsCapability OpenSSH.Server` (a download from Windows Update) already running; that took
  the rest. The pinned OpenSSH package on the stick (session W2b) cut it to 62 min. The shell
  running `create.sh` was stopped by the agent's 2-hour limit for a background command at 120 min; the
  VM went on, `create.sh --resume` finished it. Disk after install: 22 GB of 80.
- `start.sh` from `clean` to ssh: 55-103 s; `stop.sh`: 47 s.
- In the guest: `ver` prints `Microsoft Windows [Version 10.0.26300.9457]`; Windows 11 Pro (generic key, activation not tried);
  `Confirm-SecureBootUEFI` True; TPM present and ready; C: fully decrypted. Login with a password is
  refused (`Permission denied (publickey)`).
- `bcw.exe` (windows-gnu, release, built as `scripts/port-tests.sh` builds it): `--version`; `list -R`,
  `show-super`, `list` and `cat /d0/f0.txt` of `v1.40-plain.img`, byte-equal to native `bcw` on Linux.

## Measured (session W2, 2026-12-15, this box)

- `corpus.sh` from `clean`, a bundle made here (`port-tests.sh bundle`, 452 of 452 on Linux): **4 min 38 s**,
  Python 3.15.3 on `Windows-11-10.0.26300-SP0`. **448 of 452**: 7 of 8 rows, every refusal and the output
  limit pass; the `unclean` row fails 4 checks. Its `list` and `export` end with exit 3221226356,
  `0xC0000374`, STATUS_HEAP_CORRUPTION, after "recovering from unclean shutdown". Under Wine the same bundle
  passes. Cause and evidence: [gaps G2](../gaps.md#g2-os-port-threads-time-memory-stubs).

## Measured (session W2b, 2026-12-15, this box, load about 14 from other sessions)

- `corpus.sh` from `clean`, W2's bundle, before the fix of the heap corruption: **17 min**; corpus **448 of 452**
  (`unclean` as in W2); console **16 of 16**: the control echoed, bcw's prompt asked once, twice, twice, and
  showed no passphrase; exit codes 0, 0, 4.
- `corpus.sh` from `clean`, the same bundle, bcw.exe with patch 0004 (gaps G2): **12 min 56 s**; corpus
  **452 of 452**, console **16 of 16**, exit 0.
- `create.sh` with the pinned OpenSSH package (in `WINVM_DIR=/vm/winvm-msi`, port 2223): first ssh login after
  **55 min** (W1: 125 min). A first try without the PATH line got to ssh in 62 min, but every scp ended
  "Connection closed". On the rebuilt VM, `corpus.sh`: 452 of 452, console 16 of 16 (OpenSSH 10.4.0.0 from the
  package, not the inbox one).

## Measured (session R1, 2026-12-16, this box)

- `corpus.sh` from `clean`, W2's bundle, bcw.exe of 8c0da6e's tree: corpus **452 of 452**, console **24 of 24**:
  the six cases above; `Grüße-ß` unlocks and lists as Linux; Ctrl-C ends bcw.exe with exit -1073741510
  (`0xC000013A`, STATUS_CONTROL_C_EXIT), nothing listed, the typed text not shown, and the next `set /p` echoes.
- **Windows Terminal** 1.24.11911.0 is in the box (inbox app package; `wt.exe` under the user's WindowsApps). Driven
  by hand, not by a script: over ssh a scheduled task (`schtasks /ru bcw /it`) starts `wt.exe` with a cmd file in the
  logged-on desktop session; keys typed through QMP `send-key` (Alt+Tab first, the new window does not get the
  focus); the screen read from `screen.sh` shots. With bcw.exe's stdout to a file: a wrong passphrase then the
  right: prompt shown twice, "incorrect passphrase" once, nothing typed shown, exit 0, 7 lines listed (the
  root of `encrypted.img`); the control `set /p` after it shows what is typed. Ctrl-C at the prompt: nothing
  shown of what was typed, cmd asks "Terminate batch job (Y/N)?" and echoes the answer, exit -1073741510, nothing
  listed. Not in `console.py`: it needs the desktop session and reading pixels; the ConPTY cases cover the
  same prompt code.
- Raw disks (patch 0013): `start.sh --usb-disk` with two images made here, a 256 MiB bcachefs on the whole disk
  (the `v1.40-plain` tree) and a 512 MiB GPT disk with zstd-compressed bcachefs on partition 1 (the `dev-bulk`
  tree, 48 MB in 36 files). Windows lists them as disks 1 and 2, BusType USB, IsReadOnly True. As administrator
  over ssh, `bcw.exe list -R`, `cat` and `export` of `\\.\PhysicalDrive1` and `\\.\Harddisk2Partition1` equal
  their Linux manifests (37 and 49 paths, 0 differences); both images' sha256 unchanged after.
- The kit (`scripts/real/kit.sh`, 2f200a4) by `kit-check.sh` from `clean`, the two disks above: self-test 14 of 14,
  each disk 7 of 7, 0 differences; 4 min 53 s. `corpus.sh` from `clean` with the bcw.exe of patch 0013:
  452 of 452, console 24 of 24, 6 min 28 s (after two runs that stopped at the first ssh command, the banner
  slower than the 10 s timeout then; now 60 s).
