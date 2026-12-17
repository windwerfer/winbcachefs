# bcachefs -> Windows workbench

Open the repository, "Reopen in Container", then `bash .devcontainer/post-setup.sh` (it needs the repository:
it clones bcachefs-tools at the pin in `UPSTREAM`), `scripts/apply-patches.sh` and
`bash .devcontainer/verify-setup.sh`.

What runs where:
- **Linux side** (build bcachefs-tools, `bcachefs format`/`fsck`/`fusemount` on images or the test drive):
  fully in the container, userspace only. The bcachefs kernel module is NOT needed.
- **Windows userspace** (phases 1-2: cross-compiled `bcachefs.exe` reading images): `cargo test/run
  --target x86_64-pc-windows-gnu` runs the .exe under Wine automatically. No VM.
- **The real-Windows kit's PowerShell** (`scripts/real/test-real.ps1`): PowerShell for Linux, pinned to 7.4.22
  with its sha256 in `install-pwsh.sh`, which the Dockerfile runs (into `/opt/pwsh`, `pwsh` on the PATH; it needs
  `libicu76`, installed with the other packages). `scripts/real/harness/check.sh` runs the kit's script with it
  and bcw.exe under Wine, on every `cargo xtask verify`. Without a rebuild, install it without root:
  `bash .devcontainer/install-pwsh.sh /var/tmp/bcw/pwsh-7.4.22` (the harness looks there too).
- **WinFsp mount** (phase 3+): needs a real Windows kernel -> headless Windows VM via QEMU/KVM in this
  container, driven over SSH, with the test drive passed through.

Test drive: put in a DEDICATED drive (USB SSD or SD card), then on the host:
`sudo bash .devcontainer/host/install-testdrive.sh /dev/sdX` (WIPES it). Partition 1 becomes the VM
folder (`/mnt/vm/data` on the host, `/vm` in the container); partitions 2..N appear as `/dev/bcachefs-test2`
.. `N`. Rebuild the container afterwards; it only starts while the drive is plugged in.
Use `testdrive.sh path` to get the test partitions. Your system disk stays inaccessible.

Second test drive, hot-pluggable (a PM981 NVMe in a USB enclosure, for speed and TRIM tests; the container
starts with or without it): on the host,
`sudo bash .devcontainer/host/install-nvme-testdrive.sh /dev/sdX [SIZE...]` (WIPES it; default four
partitions of 50G), then rebuild the container once. Its partitions are `/dev/bcw-hot/nvme1` .. `N` while it
is plugged in: `testdrive.sh nvme` shows it, `testdrive.sh path nvme` lists them. `--uninstall` in place of the
device undoes the setup. Until the script has run, devcontainer.json does not mount the directory; do not add
the line by hand, podman refuses to start with a missing source.
[How it works](../docs/agents/nvme-testdrive.md).
