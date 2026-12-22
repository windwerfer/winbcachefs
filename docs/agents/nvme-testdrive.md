# The hot-pluggable NVMe test drive

A Samsung PM981 (MZVLB256HAHQ, 256 GB) in a JMicron JMS583 USB enclosure (152d:a583, `uas`), for speed
comparisons and TRIM tests (decision 2026-12-14). The SD card stays the correctness drive and keeps its own
script, rules and paths. Commands: the dev container's `README.md`, kept outside this repository in
`${BCW_DEVCONTAINER:-../.devcontainer}`.

**Since 2026-12-22** the SD card is retired and this drive is always plugged in: `nvme1` to `nvme4` are 12 GB each,
and a fifth partition (btrfs) holds the container's `/var/tmp` and `/vm`, set up by the dev container's
`host/setup-ssd.sh`. Unplugging it now has a cost ([pitfalls](pitfalls.md#this-machine)). The text below describes
the drive as it was set up on 2026-12-14.

## Mechanism

1. `host/install-nvme-testdrive.sh` (host, sudo, once) partitions the drive, GPT names `bcw-nvme1`..`N`, and
   installs a udev rule, a unit, a helper and the directory `/var/lib/bcw-hot`.
2. devcontainer.json binds that **directory** to `/dev/bcw-hot`. It is always there, so the container starts
   without the drive, and what the host creates in it later shows up at once.
3. On plug-in udev (serial, size, WWN) turns TRIM on, gives the partitions to the user (0600) and asks systemd
   for `bcw-hot@sdXN.service`. That copies the partition's device node to `/var/lib/bcw-hot/nvmeN`.
4. The unit is bound to the device (`BindsTo=`): on unplug systemd stops it and it removes the node.
5. In the container `testdrive.sh path nvme` (of the dev container) lists a node only if sysfs says its number is
   partition N, named `bcw-nvmeN`, of that model on USB; `scripts/realdev.sh` adds its own checks.

The whole disk stays root's and is never in the directory.

## Why this way

- **A copied node, not a bind-mounted one:** a file in an already bound directory needs no mount propagation.
- **A unit, not udev `RUN`:** no time limit or sandbox of udev's, and the removal needs no second rule.
- **On disk, not `/run`:** `/run` is `nodev`. A crash can leave nodes behind, so tmpfiles.d (`D!`) empties the
  directory at boot, before `sysinit.target` and therefore before the unit can start.
- **The mount line is written by the host script,** like the SD card's block: podman refuses a bind whose source
  does not exist ([podman docs, `--volume`](https://github.com/containers/podman/blob/main/docs/source/markdown/options/volume.md)),
  so a host where the script never ran must not have the line.
- **No `:Z`:** the directory is root's, and the rootless user may not relabel it.

## Checked facts

Sources read 2026-12-14 on their main branches, not at the host's versions.

| Question | Answer | Source |
|---|---|---|
| `nodev` | A node opens only if neither the mount nor its superblock forbids devices. The podman docs call `nodev` the default for volumes, so the mount says `dev`. The script refuses a source that is itself `nodev`. | `may_open_dev()`, Linux `fs/namei.c`; podman docs |
| Device cgroup | crun ignores a failure to install the device filter when rootless, so file mode and owner decide. | `write_devices_resources()`, crun `cgroup-resources.c` |
| User namespace | The host user maps to uid 1000, which owns the SD card's nodes (0600) here. | `/proc/self/uid_map`, `ls -l /dev/bcachefs-test2` here |
| SELinux | This container's processes are `spc_t`, an unconfined type, and the SD card's nodes are `fixed_disk_device_t`; `cp -a` is meant to keep that label. A `container_t` container would need the `container_use_devices` boolean, for both drives. | `/proc/self/attr/current`, `ls -Z` here; `container.te` |
| TRIM rule | `ATTR{}` assignments resolve `*` in a path, so the disk's own event can set it, where serial and size are known. | `attr_subst_subdir()`, systemd `udev-rules.c` |
| TRIM is forgotten | Rereading the partition table (`BLKRRPART`) revalidates the disk and sets the mode from what the drive announces: `full`. The rule runs on every event but `remove`, and the script triggers one after partitioning. | `sd_need_revalidate()`, `sd_discard_mode()`, Linux `sd.c` |
| `SYSTEMD_WANTS` | Acted on only when a device first appears, so the script starts the units itself after partitioning. | systemd.device(5) |

## Stale nodes and double plugs

- A pulled drive's number can go to another disk. The node is removed on unplug; if that fails, sysfs no
  longer shows the drive and partition name behind it, and `testdrive.sh` does not list it.
- Replugged as another `sdX` before the old unit has stopped: the new node replaces the old, and the old
  unit leaves a node that belongs to a live partition of another name.
- Another disk, even the same model, has another serial: no rule matches.
- Between the check and the use of a path the drive could still be swapped, as with the SD card.

## Using it

- Trimmed blocks need not read back as zeros (LBPRZ=0): no test may assume zeros. Whether they always read
  back the same was not checked; if a hash changes in a `realdev.sh run --on` case, look at the write
  counter beside it first.
- `realdev.sh run --on` prints its result and does not record it: `realdev-results.toml` is the SD card's.
- `realdev.sh prepare-nvme` erases all four partitions into the filesystems of the 4K test on a real Windows
  PC ([real-windows-test](../real-windows-test.md#the-nvme-4k-test)); it checks model, size, physical block
  size and that nothing on the disk is mounted, and asks for the partitions to be typed first.

## Proved and not proved

Proved in the container on 2026-12-14: the refusals (`realdev.sh selftest`); the check command on the real sysfs
of the drive, not yet partitioned; the scripts' logic on made-up sysfs trees
(the dev container's `host/test-nvme-testdrive.sh`); that `systemd-analyze verify` accepts the unit (with
`/bin/true` as the helper).

**Not proved, it needs the host:** the installer itself, the udev rules (no `udevadm` here), copying a node,
the mount with `dev`, opening a node through it, plug and unplug, emptying at boot, and every SELinux step on
the host.
