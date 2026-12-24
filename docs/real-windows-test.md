# The test on a real Windows PC / Der Test auf einem echten Windows-PC

A workflow of winbcachefs reaches alpha only once it ran on a real Windows PC
([ROADMAP](../ROADMAP.md#stage-gates)). This is that test: bcw.exe reads your bcachefs filesystem on
Windows, and what it reads is compared, file by file, with what Linux reads. **Nothing writes to any disk.**

Ein Ablauf von winbcachefs ist erst Alpha, wenn er auf einem echten Windows-PC lief. Dies ist dieser Test:
bcw.exe liest dein bcachefs-Dateisystem unter Windows, und das Gelesene wird Datei für Datei mit dem verglichen,
was Linux liest. **Nichts schreibt auf irgendeine Platte.**

## English

You need: the kit zip (`scripts/real/kit.sh OUT` makes it), a Windows 10 or 11 PC where you are an
administrator, and the disk with the bcachefs filesystem (a USB SSD, say), which Linux can read.

**On Linux, before:**

1. Unmount the filesystem if it is mounted, so it is clean.
2. Mount it read-only, so not even an access time changes:
   `sudo mount -t bcachefs -o ro,nochanges /dev/sdX1 /mnt/ssd` (your device and folder).
3. In the unpacked kit: `linux/manifest.sh /mnt/ssd ssd.tsv`. It refuses a folder that is not on a read-only
   mount. It prints how many paths and files it found.
   (No bcachefs in your kernel? Build bcw for Linux in this repository and run
   `linux/manifest.sh --bcw path/to/bcw /dev/sdX1 ssd.tsv` instead.)
4. Unmount: `sudo umount /mnt/ssd`. Copy `ssd.tsv` into the kit folder.

**On Windows:**

5. Copy the unpacked kit folder to the PC. Plug in the disk. Windows may offer to format or initialise it:
   **say no**, close the dialog.
6. Start PowerShell **as administrator** (right click, "Run as administrator") and go to the kit folder.
7. `Set-ExecutionPolicy -Scope Process Bypass` (only for this window), then
   `Get-ChildItem -Recurse | Unblock-File` (the zip came from another machine).
8. `.\test-real.ps1 -SelfTest`: it must end with `RESULT: PASS`. It needs no disk and no administrator. Its
   five small filesystems include one on two image files, an old on-disk version (1.37) and one left unclean.
9. `.\test-real.ps1 -Manifest .\ssd.tsv`: it lists the disks and partitions. Type the number of the disk
   with bcachefs on it, then its partition number (0 if bcachefs is on the whole disk, without a partition
   table). One filesystem on several partitions (multi-device): type them all, e.g. `2,3`, or give
   `-Disk 1 -Partition 2,3`. The disk with Windows on it is refused. Encrypted filesystem: add `-Encrypted`;
   the passphrase is asked once and never written down. An image file instead of a disk: `-Image D:\fs.img`
   (several members: `-Image D:\a.img,D:\b.img`). "No bcachefs superblock on ..." means that partition holds
   no bcachefs: pick another one.

**The passphrase of the test filesystems.** The test filesystems this repository makes (the corpus's
encrypted images, and `dev-encrypted` and `encrypted-zstd` of `scripts/realdev.sh run` and `prepare-nvme`) are locked with the passphrase `test-only passphrase` (`PASSPHRASE` in `scripts/corpus/corpus.py`). The whole
string is the passphrase: both words and the space between them, without the quotes. Your own filesystem has
your own passphrase.
10. It reads the superblock, the top directory, the whole tree, three large files, then every file, and
    compares everything with `ssd.tsv`. Large filesystems take a while.

**Send back:** the `bcw-result-*.txt` files the two runs wrote into the kit folder. One file each, text.
They hold the Windows and PC versions, the disk's model and size, every check, the differences, and the
list of paths with their sha256 (file names, but no file contents).

**A pass looks like this:** every line starts with `PASS` (`mount` says `SKIP`: there is no mount yet),
`PASS manifest: N paths on Linux, N on Windows, 0 differences`, and the last line `RESULT: PASS`.
Anything else is worth sending just the same.

**Optional, afterwards on Linux:** mount read-only again and make a second manifest; it must equal the first
(`linux/manifest.sh compare ssd.tsv ssd-after.tsv`): Windows changed nothing.

## Deutsch

Du brauchst: das Kit-Zip (`scripts/real/kit.sh OUT` baut es), einen PC mit Windows 10 oder 11, auf dem du
Administrator bist, und die Platte mit dem bcachefs-Dateisystem (etwa eine USB-SSD), die Linux lesen kann.

**Unter Linux, vorher:**

1. Das Dateisystem aushängen, falls es eingehängt ist, damit es sauber ist.
2. Nur lesend einhängen, damit sich nicht einmal eine Zugriffszeit ändert:
   `sudo mount -t bcachefs -o ro,nochanges /dev/sdX1 /mnt/ssd` (dein Gerät und Ordner).
3. Im entpackten Kit: `linux/manifest.sh /mnt/ssd ssd.tsv`. Es verweigert einen Ordner, der nicht nur lesend
   eingehängt ist. Es zeigt, wie viele Pfade und Dateien es fand.
   (Kein bcachefs im Kernel? bcw für Linux in diesem Repository bauen und stattdessen
   `linux/manifest.sh --bcw pfad/zu/bcw /dev/sdX1 ssd.tsv` aufrufen.)
4. Aushängen: `sudo umount /mnt/ssd`. `ssd.tsv` in den Kit-Ordner kopieren.

**Unter Windows:**

5. Den entpackten Kit-Ordner auf den PC kopieren. Die Platte anstecken. Bietet Windows an, sie zu formatieren
   oder zu initialisieren: **ablehnen**, Fenster schließen.
6. PowerShell **als Administrator** starten (Rechtsklick, „Als Administrator ausführen“) und in den
   Kit-Ordner wechseln.
7. `Set-ExecutionPolicy -Scope Process Bypass` (gilt nur für dieses Fenster), dann
   `Get-ChildItem -Recurse | Unblock-File` (das Zip kam von einem anderen Rechner).
8. `.\test-real.ps1 -SelfTest`: muss mit `RESULT: PASS` enden. Braucht keine Platte und keinen Administrator.
   Unter seinen fünf kleinen Dateisystemen sind eines über zwei Image-Dateien, eine alte Version (1.37) und eines,
   das unsauber blieb.
9. `.\test-real.ps1 -Manifest .\ssd.tsv`: zeigt die Platten und Partitionen. Die Nummer der Platte mit
   bcachefs eingeben, dann die Partitionsnummer (0, wenn bcachefs ohne Partitionstabelle auf der ganzen Platte
   liegt). Ein Dateisystem über mehrere Partitionen (multi-device): alle eingeben, etwa `2,3`, oder
   `-Disk 1 -Partition 2,3` angeben. Die Platte mit Windows wird verweigert. Verschlüsseltes Dateisystem:
   `-Encrypted` anhängen; die Passphrase wird einmal abgefragt und nirgends gespeichert. Eine Image-Datei statt
   einer Platte: `-Image D:\fs.img` (mehrere Mitglieder: `-Image D:\a.img,D:\b.img`). „No bcachefs superblock
   on ...“ heißt: auf dieser Partition liegt kein bcachefs, eine andere wählen.

**Die Passphrase der Test-Dateisysteme.** Die Test-Dateisysteme dieses Repositorys (die verschlüsselten
Images des Korpus, `dev-encrypted` und `encrypted-zstd` von `scripts/realdev.sh run` und `prepare-nvme`) sind mit der Passphrase `test-only passphrase` gesperrt (`PASSPHRASE` in
`scripts/corpus/corpus.py`). Die ganze Zeichenkette ist die Passphrase: beide Wörter und das Leerzeichen
dazwischen, ohne die Anführungszeichen. Ein eigenes Dateisystem hat die eigene Passphrase.
10. Es liest den Superblock, das oberste Verzeichnis, den ganzen Baum, drei große Dateien, dann jede Datei, und
    vergleicht alles mit `ssd.tsv`. Große Dateisysteme dauern eine Weile.

**Zurückschicken:** die Dateien `bcw-result-*.txt`, die die beiden Läufe in den Kit-Ordner schrieben. Je eine
Textdatei. Darin stehen Windows- und PC-Version, Modell und Größe der Platte, jede Prüfung, die Unterschiede
und die Liste der Pfade mit ihrem sha256 (Dateinamen, aber keine Dateiinhalte).

**So sieht ein Erfolg aus:** jede Zeile beginnt mit `PASS` (`mount` sagt `SKIP`: es gibt noch kein
Einhängen), `PASS manifest: N paths on Linux, N on Windows, 0 differences`, und die letzte Zeile
`RESULT: PASS`. Alles andere bitte genauso schicken.

**Wahlweise, danach unter Linux:** wieder nur lesend einhängen und ein zweites Manifest machen; es muss dem
ersten gleichen (`linux/manifest.sh compare ssd.tsv ssd-after.tsv`): Windows hat nichts verändert.

## The NVMe 4K test

The NVMe test drive (MZVLB256 in a USB enclosure, [how it is plugged in](development.md#real-device-tests)) has
4096-byte physical sectors; the SD card has 512. On 2026-12-16 it held no bcachefs
([results](real-windows-results.md)). Two steps make it a test.

**1. Linux, in the dev container, the drive plugged in** (no sudo: the drive's partitions already belong to
you there, through the hot-plug unit `host/install-nvme-testdrive.sh` installed once):

```sh
scripts/realdev.sh prepare-nvme --dry-run /var/tmp/bcw/nvme-kit   # checks and the plan; writes nothing
scripts/realdev.sh prepare-nvme /var/tmp/bcw/nvme-kit             # asks you to type: ERASE nvme1 nvme2 nvme3 nvme4
scripts/real/kit.sh --manifests /var/tmp/bcw/nvme-kit /var/tmp/bcw/kit   # the kit, with the manifests in nvme\
```

It takes the partitions only by name through `testdrive.sh path nvme` of the dev container
(`${BCW_DEVCONTAINER:-../.devcontainer}`), and refuses unless they
are partitions of one disk of model MZVLB256HAHQ on USB, of the drive's exact size, with 4096-byte physical
blocks and nothing on it mounted or held. It **erases all four partitions**, then formats them with the Linux
oracle: `dev-plain` (nvme1, one device), `dev-replicas` (nvme2 and nvme3, `--replicas=2`) and
`encrypted-zstd` (nvme4, locked with the test passphrase, zstd). Each must have 4096-byte blocks and hold what
it is named for; bcw for Linux then reads it into its manifest, which must equal the generator's, while the
write counters and the first and last GiB of every partition stay the same. The rest of the drive is not
touched. Output: the manifests, `results.toml` and `README.txt` with the Windows commands.

**2. Windows:** the kit as above (steps 5 to 8), the drive plugged in, then the three commands of
`nvme\README.txt`, for example `.\test-real.ps1 -Disk 2 -Partition 2,3 -Manifest .\nvme\dev-replicas.tsv`.
Send back the three result files.

### Deutsch

**1. Linux, im Dev-Container, die Platte angesteckt** (kein sudo): die drei Befehle oben. Der zweite fragt
nach `ERASE nvme1 nvme2 nvme3 nvme4` und **löscht alle vier Partitionen** der NVMe-Testplatte, sonst nichts;
er verweigert jede andere Platte (Modell, Größe, 4096-Byte-Sektoren, USB, nichts eingehängt).
**2. Windows:** das Kit wie oben (Schritte 5 bis 8), dann die drei Befehle aus `nvme\README.txt`; die drei
Ergebnisdateien zurückschicken.

## What it proves, and what not

It proves that bcw.exe, on that PC, lists and reads that filesystem as Linux does: W1 to W4 (and W5, W7, W8 as
far as the filesystem has compression or an unclean journal) on a real PC, and W13 on a real USB device. The
self-test adds an old on-disk version (W1) and an unclean image (W8), whose manifest is what bcw on Linux read
when the corpus bundle was made (the generator cannot know what the kill left). It
proves nothing about a mount (there is none yet, [G9](gaps.md#g9-read-only-winfsp-mount-and-its-licence)),
and the script cannot itself show that Windows wrote nothing: bcw.exe opens the disk for reading only, and the
optional second manifest on Linux is the check. How the kit was tested before it was sent: on the Windows 11
VM ([winvm](agents/winvm.md)), which is no evidence for alpha, and on Linux by the harness below.
The kit links WinFsp 2.2 (`winfsp-2.2.26323.msi`, in `README.txt`) instead of bundling it: there is no mount yet,
so nothing in the kit needs it.

## How the kit is tested here

`scripts/real/harness/check.sh` runs on every `cargo xtask verify` (a failure fails it; a skip is a note with
its reason). It needs PowerShell for Linux, pinned to 7.4.22 with its sha256 in the dev container's `install-pwsh.sh`
(on the PATH after a container rebuild; until then `/var/tmp/bcw/pwsh-7.4.22/pwsh`), Wine, and a corpus bundle
(`BCW_BUNDLE`, default `/var/tmp/bcw/bundle`). Without pwsh it skips; without Wine or a bundle it runs only the
units, then skips. `BCW_SKIP_KIT=1` skips it, saying so. A full run takes about four minutes (2026-12-17, this
container: almost all of it bcw.exe starting under Wine).

What it runs, from a kit `scripts/real/kit.sh` builds of the working tree:
- `units.ps1`: `test-real.ps1` parses; `Partition-List` (accepted and refused forms), `Quote-Arg` (the C
  runtime's quoting) and `Unescape-Bcw`/`Escape-Manifest`, taken out of the script by its syntax tree.
- `run.sh KIT.zip WORK ARGS`: the kit's own `test-real.ps1`, on Linux pwsh, with bcw.exe under Wine:
  the self-test must say `RESULT: PASS (33 checks)` (five filesystems, `unclean` opened as unclean);
  `-Image` of an all-zero file must give the no-superblock hint; `-Image` of one member of `multi-2dev` the
  members hint; `-Image encrypted.img -Encrypted -Manifest` must pass with the passphrase typed at a terminal
  (`pty.py`; Read-Host wants a console) and not show it.

What the stand-ins replace (`prelude.ps1`, and `run.sh` on its copy of the script; the kit is unchanged):
- `Is-Admin` (Windows' security API) answers no: the harness runs as an ordinary user, as the self-test does.
- `Get-CimInstance` (WMI) answers a fixed "Linux pwsh harness" for the report's Windows and machine lines.
- `Get-Partition` answers nothing: %TEMP% is on no Windows partition, so the export is always tried.
- `cmd /c rd /s /q "\\?\DIR"` is a `Remove-Item` of DIR; `File-Sha` drops the `\\?\` prefix.
- bcw.exe is a wrapper that runs it under Wine with each Unix path as `Z:\...` (Wine's view of `/`).

What stays untested here, so only a Windows PC (or the VM, `scripts/winvm/kit-check.sh`) shows it: `-Disk`
and `-Partition` (`Get-Disk`, `Get-Partition`, `Show-Disks`, the questions without arguments, the refusal of the
Windows disk), `\\.\PhysicalDriveN` and `\\.\HarddiskNPartitionM`, an administrator's PowerShell, the
`\\?\` long paths, the real `rd`, WinFsp's registry keys, Windows PowerShell 5.1 (the harness runs 7.4), a
Windows console, and %TEMP% on the disk read.
