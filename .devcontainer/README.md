# bcachefs -> Windows workbench

Copy this folder to a new project dir on the host as `.devcontainer`, open it, "Reopen in Container",
then `bash .devcontainer/post-setup.sh` and `bash .devcontainer/verify-setup.sh`.

What runs where:
- **Linux side** (build bcachefs-tools, `bcachefs format`/`fsck`/`fusemount` on images or the test drive):
  fully in the container, userspace only. The bcachefs kernel module is NOT needed.
- **Windows userspace** (phases 1-2: cross-compiled `bcachefs.exe` reading images): `cargo test/run
  --target x86_64-pc-windows-gnu` runs the .exe under Wine automatically. No VM.
- **WinFsp mount** (phase 3+): needs a real Windows kernel -> headless Windows VM via QEMU/KVM in this
  container, driven over SSH, with the test drive passed through.

Test drive: put in a DEDICATED drive (USB SSD or SD card), then on the host:
`sudo bash .devcontainer/host/install-testdrive.sh /dev/sdX` (WIPES it). Partition 1 becomes the VM
folder (`/mnt/vm/data` on the host, `/vm` in the container); partitions 2..N appear as `/dev/bcachefs-test2`
.. `N`. Rebuild the container afterwards; it only starts while the drive is plugged in.
Use `testdrive.sh path` to get the test partitions. Your system disk stays inaccessible.
