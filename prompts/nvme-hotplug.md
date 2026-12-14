# Task: hot-pluggable NVMe test drive (one session)

Work in /workspaces/winbcachefs (the dev container) on branch main. Do not push (the container cannot; the owner Thomas
pushes himself). Do not touch /vm. Never sudo, never install system packages. Never rewrite history, never force-push,
never move tags, never touch /workspace/neurofeed. Do NOT edit scripts/run-gated.sh this session: it is the watchdog that
runs you. **No real-device writes in this session**: do not run scripts/realdev.sh run, no mkfs/dd on any device. Nothing
that needs host root can be tested from here; say so honestly in HANDOFF ("not proved") wherever that applies.

**This session runs under a usage watchdog and may be stopped at any moment** (a SIGINT, then a short wrap-up resume).
Commit after every finished step, in small logical commits; keep the top HANDOFF.md section current as you go (Done,
State, exact next step); leave half-done work uncommitted and listed in HANDOFF; never `git stash`. Do not manage usage
yourself. Be economical.

## Rules
Read docs/contracts/code-quality.md and follow it: good code, no shortcuts, minimal upstream diff, comments only where
truly necessary, notes go to docs/agents. **Identity for every commit: author and committer "Thomas Barth
<windwerfer@gmail.com>"** (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL). **Every commit
message ends with a blank line and exactly these two trailers:**
```
Assisted-by: Claude Opus 5.5 via Claude Code (implementation)
Assisted-by: Grok (project management and review)
```
Do not add Co-authored-by or "Generated with" lines. Commit path-limited (git commit -- <paths>). Never `git commit -a` or
`git add -A`. Do not invent results: what is not proved is written as not proved. Contacting upstream is out of scope.

## Goal
A second, hot-pluggable real test drive next to the existing SD-card test drive, **without listing it as `--device` in
devcontainer.json** (a listed device that is missing stops the container from starting; this drive is plugged in only
sometimes). A container start must never depend on the drive being present.

**Drive:** Samsung PM981 256 GB NVMe (model MZVLB256HAHQ) in a JMicron JMS583 USB enclosure (USB id 152d:a583, uas
driver, 5 Gbit/s). Currently /dev/sdb on the host, but it is matched by serial + exact size (+ WWN if present), exactly
like the existing script does. Thomas allows wiping it completely. 512 B logical / 4096 B physical sectors.
**TRIM:** the enclosure supports UNMAP (sg_vpd -p lbpv: LBPU=1, LBPRZ=0, so trimmed blocks do NOT have to read back as zeros;
no test may assume zeros). The kernel defaults to provisioning_mode=full (discard off), so the host udev rule must set
provisioning_mode=unmap on the scsi_disk of this drive (and Thomas verified that `echo unmap` there gives discard_max_bytes
of 4 GB). Flush works (write-back cache), no FUA, write-zeroes works.
**Purpose:** speed comparisons (winbcachefs vs NTFS/ext4 on the same drive) and TRIM tests. The SD card stays the permanent
correctness drive. **Its setup must keep working unchanged:** .devcontainer/host/install-testdrive.sh, its udev file
/etc/udev/rules.d/99-bcachefs-test.rules, /dev/bcachefs-test2..4, and /vm. Do not change the SD behaviour, and do not
let the new script overwrite or delete anything of the SD setup.

## Read first
.devcontainer/devcontainer.json (rootless podman, `--userns=keep-id:uid=1000,gid=1000`, the block between
testdrive-devices-begin and testdrive-devices-end, the existing `-v /mnt/vm/data:/vm:Z`),
.devcontainer/host/install-testdrive.sh (runs on the Fedora host with sudo, wipes the drive, writes udev rules owned by the user,
rewrites the devcontainer block), .devcontainer/testdrive.sh, .devcontainer/README.md, scripts/realdev.sh,
scripts/corpus/realdev.py, docs/development.md, docs/agents/*, AGENTS.md (section 1.1), docs/contracts/test-images.md,
scorecard/realdev-results.toml, and everything `rg 'bcachefs-test|realdev|whitelist|testdrive'` finds.

## Design (Claude may improve it, but must justify every deviation in HANDOFF)
**1. A new host script** (a separate file, e.g. .devcontainer/host/install-nvme-testdrive.sh, or a careful generalisation that
leaves the SD behaviour byte-identical; a separate file is preferred), run once with sudo, on the Fedora host. As safe as
the existing one: refuse a non-whole-disk, refuse non-USB, refuse a disk with mounted partitions, match by serial + exact
size (+ WWN), print the lsblk and the match, require typing YES. It wipes the NVMe, creates N raw test partitions (no VM
partition, no filesystem; sensible default sizes for a 256 GB drive, e.g. a few partitions for TRIM/speed work, and
leave room; arguments for sizes), and writes **its own** udev rules file (e.g. /etc/udev/rules.d/99-bcachefs-nvme.rules)
that:
 - sets provisioning_mode=unmap on the scsi_disk of this drive (match by serial/size; check the correct subsystem/device
   level for a SCSI disk attribute from a udev rule, e.g. SUBSYSTEM=="scsi_disk" or ATTR{} on the disk's parent; verify
   against the kernel docs/udev man pages, the drive is visible in /sys from this container, read-only, to check the
   sysfs layout);
 - makes the test partitions owned by the user, mode 0600, and keeps the whole disk root-only;
 - keeps udisks from automounting (UDISKS_IGNORE=1 like the existing rule);
 - names the partitions with a distinct scheme from the SD card (e.g. SYMLINK/hot-plug name nvme2.., never /dev/bcachefs-testN).
It must be idempotent on re-run (same drive again) and must not touch /etc/fstab.

**2. Hot-plug path, no container restart on plug-in.** Candidate mechanism (the simplest one that can work; check it and
improve or replace it): a dedicated host directory (e.g. /var/lib/bcw-hot, or a small tmpfs the script mounts through a
systemd unit; it must NOT be on a nodev mount, and /run on Fedora is nodev) that is bind-mounted into the container once
as a **directory** (`-v /var/lib/bcw-hot:/dev/bcw-hot:dev,rslave,Z` or the --mount form; rootless podman adds nosuid,nodev to
bind mounts by default, so the `dev` option is needed). On plug-in, a udev rule (RUN, or better a systemd unit started
through SYSTEMD_WANTS/systemd-run, because udev's RUN runs in a restricted namespace and short time limit) creates the
partition's device node in that directory, either with mknod using the partition's major:minor (a plain directory then needs
no mount propagation at all: files created later on the host are visible through the existing bind mount) or by
bind-mounting the node (then mount propagation matters). Node owner is the user, mode 0600. On unplug (udev remove) the
nodes are removed so that no stale node can ever answer to a reused major:minor. The container then sees the partitions at
a fixed path such as /dev/bcw-hot/nvme2 without a restart. The container's whole-disk device is never exposed.
Things you must check and write down (with sources, not guesses):
 - nodev on the source and on the container side; `dev` option behaviour of rootless podman/crun with --userns=keep-id;
 - SELinux on Fedora: the existing /vm mount needs :Z; what label do device nodes created by the helper get, and can
   container_t open them (container_use_devices boolean, a udev SECLABEL or chcon in the helper, or the :z/:Z on the dir)?
   Be honest where this cannot be decided without the host;
 - rootless user-namespace device access: opening a host block node from inside the user namespace works when the mode/owner
   allow it (the user is mapped by keep-id); is a cgroup device controller involved for rootless podman? mknod inside the
   container is not allowed, which is fine since the host creates the node;
 - stale nodes, double plug, plug of a different disk with the same name, partition numbering and `PARTN`;
 - the container may start before the directory exists: the host script creates it (and the systemd unit/tmpfiles entry
   recreates it at boot). Say in the docs what happens on a host where the script was never run (podman refuses a missing
   bind source: state it, and consider whether the devcontainer.json mount can be made harmless; do not invent behaviour).
If you conclude the hot-plug approach cannot work under rootless podman, document exactly why and implement the fallback
instead: an optional device list that is applied only when the drive is present (written by the host script, or a tiny
launcher that adds `--device` for the present partitions), with a container restart whenever it is plugged in. Either
way: the container start must not fail when the drive is absent.
Edit .devcontainer/devcontainer.json only with the minimum change needed (and keep the existing block exactly as is).

**3. Container side (whitelist).** The realdev tooling must accept the NVMe partitions only through the same kind of whitelist
as the SD partitions: scripts/realdev.sh `guard`/`paths`, .devcontainer/testdrive.sh and scripts/corpus/realdev.py. Never the
whole disk, never an unlisted path, never a symlink to somewhere else, a partition of a USB disk only; keep the existing
checks that the node is the passed-in node. SD behaviour and numbering unchanged: `scripts/realdev.sh run` still defaults to the SD
partitions and must NOT start formatting the NVMe by accident; the NVMe partitions are reachable only by naming them
explicitly (design the command line; keep it simple). Extend `realdev.sh selftest` with refusals for the new paths (whole
disk, wrong name, symlink, path outside /dev/bcw-hot, SD path given as NVMe and vice versa) and make it pass without any
device. Add a **read-only check command** (e.g. `.devcontainer/testdrive.sh nvme` or scripts/realdev.sh nvme-check) that prints
what is present and what the drive reports from sysfs: USB link speed (`/sys/.../speed`), the driver, provisioning_mode,
discard_max_bytes, logical/physical block size, write cache; exits 0 when the drive is absent (printing "not present" and
how to plug it) and warns loudly (non-zero exit with a clear message when asked with a --strict flag, or a plain warning) if
the link is USB 2 (480 Mbit/s) or TRIM is off. It must never open or write a device node. You can test its output logic on
this container's real sysfs: the NVMe is plugged in at /dev/sdb on the host and visible under /sys here (the host's lsblk/ sysfs
is visible, device nodes are not), and the SD reader is there too; use them read-only to test.
Anything shell with tests: add the same sort of tests the repo already has for shell scripts, if it has any (look first).

**4. Docs.** Update the relevant docs: .devcontainer/README.md, docs/development.md, docs/agents (a note: mechanism, why, risks,
what was and was not proved), AGENTS.md section 1.1 and docs/contracts/test-images.md if they list the whitelist. Record the
owner decision in docs/agents/decisions.md, dated 2026-12-14: the NVMe (PM981 256 GB in JMS583) is a whitelisted second
test drive for speed and TRIM tests, wiped by the host script; the SD card remains the correctness drive. Keep docs short and
exact.

## Verify what you can
bash -n and shellcheck (if installed) on every script; the realdev.sh selftest; the read-only check command against the
real sysfs here; the udev rule syntax is checked by reading the udev man pages (udevadm verify only if installed; it can
check rule files without root). Test the helper that creates and removes nodes against a temporary directory with a fake
major:minor in a user-writable path, where mknod is not possible as a non-root user, test its argument handling and its
path logic only, and say what could not be tested.

## Gates, at the end and before each commit that touches code
`cargo xtask ci`, `cargo xtask verify`, `cargo xtask verify --range origin/main..HEAD`, `cargo xtask scorecard --check`, `cargo xtask roadmap --check`.
No device and no image differential is needed (no engine code changes).

## Finish
New top HANDOFF.md section (one only): Done per item, the chosen mechanism and why, what was and was not proved, Open risks,
**Instructions for Thomas, exact and numbered**: (1) the host sudo command line to run, with the NVMe as it is now (/dev/sdb,
say how to look the name up, and that the name does not matter for later plugging), arguments, what it asks, what it changes on the
host (files and units it installs); (2) whether and how to restart the container once (with or without rebuild) and the exact
effect on the devcontainer.json; (3) how to verify: the container commands (the check command, the realdev selftest, a
read-only `lsblk`/`ls -l /dev/bcw-hot`) and the host commands (`udevadm info`, `cat .../provisioning_mode`); (4) how to
test unplug and replug; (5) how to undo everything (the script's uninstall or the exact files to remove). Then Commits, Next
step (session C, started separately by the manager). One devlog entry. Leave the tree committed. Do not push. Final message:
what changed per item, gate results with numbers, what is still open, any question as NEED_MANAGER.

