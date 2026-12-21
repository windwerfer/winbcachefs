winbcachefs: test kit for a real Windows PC
============================================

Read-only. Nothing in this kit writes to any disk. Guide, step by step, in English and German:
real-windows-test.md (in this zip).

Contents
  bcw.exe              winbcachefs's reader (bcw.exe version shows the commit it was built from)
  test-real.ps1        the test: run it in PowerShell as administrator
  selftest\            five small bcachefs filesystems and their Linux manifests: one on two image
                       files, an old on-disk version (1.37), one left unclean (a format killed midway):
                       .\test-real.ps1 -SelfTest   (it ends with: RESULT: PASS (33 checks))
  linux\manifest.sh    on Linux, before: the manifest of your filesystem (read-only)
  nvme\                only if this kit is for the NVMe 4K test: the manifests of the prepared drive
                       and nvme\README.txt with the commands to run
  SHA256SUMS           the sha256 of every file here

Short version
  1. Linux, the filesystem mounted read-only:  linux/manifest.sh /mnt/ssd ssd.tsv
  2. Windows, PowerShell as administrator, in this folder:
       Set-ExecutionPolicy -Scope Process Bypass
       Get-ChildItem -Recurse | Unblock-File
       .\test-real.ps1 -SelfTest
       .\test-real.ps1 -Manifest .\ssd.tsv          (lists the disks and asks which; several
                                                     partitions of one filesystem: 2,3)
  3. Send back the bcw-result-*.txt files it writes.

The test filesystems this repository makes are locked with the passphrase:  test-only passphrase
(the whole string, with the space; see real-windows-test.md).

WinFsp
  Not needed for this test: bcw.exe has no mount yet. For later:
    https://github.com/winfsp/winfsp/releases/download/v2.2/winfsp-2.2.26323.msi
    sha256 36ce01f9eedbbe6842b7fb4bedc79d7d4f71983e8aceb6877b46a07b331c7e19
  WinFsp - Windows File System Proxy, Copyright (C) Bill Zissimopoulos
  https://github.com/winfsp/winfsp

Licence
  GPL-2.0 (LICENSE). Source: https://github.com/windwerfer/winbcachefs at the commit bcw.exe version
  names, with bcachefs-tools at the commit it names and the patches in patches/ there.
