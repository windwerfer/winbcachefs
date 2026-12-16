# Results on a real Windows PC

What the owner ran with the kit ([how](real-windows-test.md)) and what came back. Facts only; the statuses
they move are in the [scorecard](scorecard.md) (W1-W4, W11-W13).

## 2026-12-16, kit 2f200a4

**Machine:** Lenovo 20JTS0CV01, Windows 11 Pro 10.0.26100, PowerShell 7.6.9, an administrator's terminal,
WinFsp not installed.

**Disks:**

| Windows disk | What | Sectors | Layout |
|---|---|---|---|
| 1 | the SD card (the test drive) in a "Generic- SD/MMC" USB reader | 512 bytes | GPT: p1 100 G, p2 50 G, p3 50 G, p4 30 G |
| 2 | the NVMe test drive, SAMSUNG MZVLB256, in a USB enclosure | logical 512, physical 4096 | GPT: 4 x 50 G |

**Runs:**

| What | Command | Result |
|---|---|---|
| Self-test (not as administrator) | `test-real.ps1 -SelfTest` | PASS, 14 of 14 |
| SD p2 alone, p3 alone | `bcw show-super`, `bcw list` | show-super: UUID faac1266-3cb2-47e6-b7fa-2ad5f646dfb3, device index 0 and 1, `Devices: 3`, erasure coded, replicas 2. list: exit 6 (`btree_node_read_error`), as expected for one member of a multi-device filesystem |
| SD p2 and p3 together | `bcw ... '\\.\Harddisk1Partition2;\\.\Harddisk1Partition3'` | show-super of both members; list: 8 entries at the top; `list -R`: 50 entries; opened degraded (`very`), the third member absent. `export`: 36 files and 10 directories written, 4 skipped (3 symlinks, 1 FIFO: not exported on Windows yet). The sha256 of all 36 exported files equals `scripts/corpus/manifests/dev-bulk.tsv` (checked 2026-12-16 20:58 CET); the kinds, sizes and symlink targets of `list -R` match it |
| SD p1 | `bcw show-super` | not bcachefs (magic `7949b86a-...`) |
| SD p4, encrypted (UUID 04764deb-9931-4eda-8494-6be94f1335eb) | `test-real.ps1 -Encrypted`, passphrase `test-only passphrase` | PASS, 6 of 6: show-super, list (8), `list -R` (49, lost+found left out), `cat` of 3 bulk files with the sha256 of dev-bulk.tsv |
| SD p4, a wrong passphrase, typed twice | `test-real.ps1 -Encrypted` | refused: exit 4, `ENOKEY_passphrase_rejected`, and the script's hint to run again |
| NVMe p1-p4 | `bcw show-super` | `invalid_sb_layout`: no bcachefs superblock on these partitions |

## Where the SD card's filesystems came from

Checked on Linux, 2026-12-17, by reading only (no write to the card):

- `scorecard/realdev-results.toml` (e1c52e7, 2026-12-13): `dev-ec` (`--replicas=2 --erasure_code`, the dev-bulk
  tree) formatted test partitions 2, 3, 4 in that order, so as members 0, 1, 2. Every later case on the card
  used partition 4 alone (`dev-encrypted-nopass`, then `dev-encrypted`, recorded in 12db2f4 and again in
  8a1539e, the partition node's time 2026-12-13 23:27 UTC).
- The sha256 of the first and of the last GiB of partitions 2 and 3, read on 2026-12-17, equal what `dev-ec`
  recorded after its reads, and those of partition 4 equal what `dev-encrypted` recorded in 8a1539e.

So it is proved that p2 and p3 still hold members 0 and 1 of `dev-ec`, that the third member was p4 and was
overwritten by `dev-encrypted`, and that the Windows runs changed none of those six GiB. It is not proved that
they changed nothing elsewhere on the partitions: only the first and last GiB were hashed.

## What the owner decided on it (2026-12-16 22:03 CET)

- **W13 partial:** the reads above went through a USB SD reader, and the hashes in the section before show they
  left the card unchanged where it was hashed. Not `done`: only the first and last GiB of each partition were
  hashed, and only 512-byte sectors were read.
- The next kit's self-test also holds `v1.37-empty` (an old on-disk version, W1) and `unclean` (W8).

([decisions](agents/decisions.md))

## What was not covered

- Compression (W5), an unclean filesystem (W8), hostile or future-version images (W7), old on-disk versions
  (W1 beyond the current version).
- 4096-byte sectors: the NVMe drive held no bcachefs ([the next test](real-windows-test.md#the-nvme-4k-test)).
- A multi-device filesystem with every member present, and replicas=2 (W12).
- Symlinks and special files on export.
- bcw.exe's own passphrase prompt at a console: the script asks with PowerShell and passes the passphrase on
  stdin.
- A mount (none exists yet, G9).
- Windows 10.
