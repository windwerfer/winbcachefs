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

Test drive: plug in a DEDICATED USB SSD, then on the host: `sudo bash host/install-testdrive-rule.sh /dev/sdX`.
In the container it appears as `/host-dev/bcachefs-test`; use `testdrive.sh path` to get it.
Your system disk stays inaccessible (normal file permissions).
