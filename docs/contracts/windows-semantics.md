# Windows semantics contract

> **Last reviewed:** 2026-12-20 · **Last updated:** 2026-12-20 · **Change:** minor (subvolumes and snapshots; decision 2026-12-20) · **Target:** bcachefs-tools at 66f0d49 (2026-12-15) · **Status:** draft, owner review needed before freezing

How a bcachefs file tree is presented to Windows. It applies to the image reader's export and to the
WinFsp mount (phase 2); the engine underneath never changes. This is the part of the project most
likely to lose or merge files, so it is drafted early and frozen only after the owner has read it
(G8).

## Principles

1. **Lossless first.** Every bcachefs entry stays reachable, and the mapping is reversible: from a
   Windows name the original byte name is recoverable.
2. **Deterministic.** The same image gives the same Windows names on every run and machine.
3. **Visible, not silent.** A name that had to change is reported (a log line, and a listing in the
   export manifest); nothing is dropped quietly.
4. **Read-only attributes.** In phases 1–3 every file is read-only to Windows.

## Names

bcachefs names are byte strings (not necessarily UTF-8) separated by `/`. Windows needs valid UTF-16
without `< > : " | ? * \`, control characters, trailing dots or spaces, or reserved device names
(`CON`, `PRN`, `AUX`, `NUL`, `COM1…9`, `LPT1…9`, with or without an extension).

Draft mapping (to be settled with the owner):

| Case | Treatment |
|---|---|
| Valid UTF-8, no forbidden character | unchanged |
| Forbidden character, control character | replaced by `U+F0xx` private-use codepoints (the SFM convention used by SMB and several tools), reversible |
| Trailing dot or space | last character mapped the same way |
| Reserved device name | prefix with a private-use marker, reversible |
| Invalid UTF-8 byte | `U+F7xx` private-use codepoint per byte (reversible; no replacement characters) |
| Longer than 255 UTF-16 units, or path over the limit | long-path prefix (`\\?\`) for the reader; mount reports the limit |
| Two names that collide after mapping or case folding | deterministic suffix (`~` plus a short hash of the original bytes), logged |

## Case

Windows is case-insensitive and case-preserving by default; bcachefs is case-sensitive except for
casefolded directories (format 1.24). Two entries differing only in case can exist in an ordinary
directory. The mount lists both under the collision rule above. A casefolded directory keeps its
own folding; the front end must not claim a rule upstream does not implement (verify in phase 2
against `fs/` and the `casefold` image).

## Metadata

| bcachefs | Windows | Notes |
|---|---|---|
| ns timestamps (atime, mtime, ctime, btime where present) | `FILETIME` (100 ns since 1601) | clamp, never wrap; times before 1601 clamp and are logged |
| size, allocated size | `EndOfFile`, `AllocationSize` | sparse files stay sparse in the report |
| holes, on export | zero blocks skipped, length set at the end | sparse where the host makes it so (Linux today; NTFS needs `FSCTL_SET_SPARSE`, not wired yet); content is exact either way. `cat` and `export` refuse more than an output limit (default 64 GiB, holes counted; `--max-output`, `--no-limit`) with exit 8 before writing |
| mode, uid, gid | read-only attribute, plus a synthesized security descriptor | SDDL choice is open; start with "Everyone: read and execute", no uid mapping |
| symlink | `IO_REPARSE_TAG_SYMLINK` reparse point, or the target's content, as the owner decides | needs a decision: Windows symlinks need privilege to create but not to read |
| hardlink | same file, same file id | the file id derives from the inode number and subvolume |
| fifo, socket, device node | hidden, reported in the manifest | not representable |
| xattrs | alternate data streams are **not** used | exposed through the manifest first |
| subvolumes and snapshots | a directory at its dirent | a subvolume or snapshot appears as a directory at its dirent; a snapshot hides the subvolumes nested in its source (`list -R` and `export` today; the mount, G9, keeps plain directories per D8) |

## Tests

Golden listings for the `names`, `casefold` and `big-dir` images are produced from the oracle and
the generator ([test-images](test-images.md)); a change to this contract re-blesses them with a
written reason. Until those images exist, MNT-2 and MNT-5 stay `missing` in the scorecard.

## Revision history

| Date | Change | Summary |
|---|---|---|
| 2026-12-05 | major | First draft: name, case and metadata mapping, with the open questions listed |
| 2026-12-06 | minor | Export: holes written sparse where the host can, an output limit with exit 8 (decision 2026-12-06) |
| 2026-12-18 | minor | Target: the pin is 66f0d49 (2026-12-15); the format range is unchanged (decision 2026-12-18) |
| 2026-12-20 | minor | Subvolumes and snapshots: a directory at its dirent; a snapshot hides its source's nested subvolumes (decision 2026-12-20) |
