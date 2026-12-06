# WinFsp licence: a recommendation for the owner to confirm

Status: **draft recommendation, written offline on 2026-12-06.** No copy of WinFsp's `License.txt`
or of its FLOSS exception is on this box (searched the cargo registry, the repository and
/var/tmp/bcw). Everything below about WinFsp's, Dokany's and ProjFS's terms is from memory and
**must be checked online against the current texts** before Thomas decides. Thomas decides
(decision 2026-12-05, "WinFsp licence must be checked before phase 2").

## The question

This tree is GPL-2.0-only (upstream's SPDX). Phase 2 needs a FUSE-like layer on Windows. A GPL-2.0-
only program may not be distributed linked with code under a licence that adds restrictions GPLv2
forbids; GPLv3 code is the classic case (GPLv3 is not GPLv2-compatible, and GPL-2.0-only cannot be
upgraded).

## What WinFsp is believed to offer (to confirm)

- WinFsp (the driver `winfsp-x64.sys`, the DLL `winfsp-x64.dll`, its FUSE layer) is GPLv3 **with a
  FLOSS exception**: a program under one of the listed free licences may link WinFsp and be
  distributed under its own licence, provided WinFsp itself stays under its terms. A commercial
  licence exists for everything else.
- The exception lists licences by name; the GPL in version 2 is believed to be on that list.

To check online, in this order:

1. The current `License.txt` in the WinFsp repository and release installers: is it still GPLv3
   plus the FLOSS exception?
2. The exception's list of licences: is "GNU General Public License, version 2" listed, and is
   there any "or later" condition that GPL-2.0-only would fail?
3. Whether the exception covers linking the DLL from a Rust program (a Rust FUSE binding or our own
   FFI over `winfsp-x64.dll`), and the redistribution of the installer with our binary.
4. The licence of whichever Rust binding we would use (`winfsp`/`winfsp-sys` crates or similar):
   their own licence must be permissive.

## Recommendation

1. **If check 2 holds** (GPL-2.0 on the exception list, no "or later" condition): use WinFsp,
   linking its DLL dynamically, shipping WinFsp's installer unmodified and its licence next to it.
   Record the exact exception text and version in decisions.md. This is the best technical fit:
   a FUSE-like API, read-only first, mature, used by rclone and sshfs-win.
2. **If it does not hold**, in order of preference:
   - **A process boundary.** A small WinFsp front end under a WinFsp-compatible licence in its own
     process, talking to the GPL-2.0 engine process over a pipe with a narrow protocol (lookup,
     getattr, readdir, read). Two programs that communicate at arm's length are not one combined
     work under the FSF's reading; the protocol must stay generic (not exposing engine internals)
     for that to hold. Costs: a copy per read, a protocol to maintain.
   - **ProjFS** (Projected File System, part of Windows 10 1809 and later; no third-party licence).
     Read-only fits it: the provider projects a directory tree and hydrates files on first access.
     But hydrated files become real files on the NTFS volume under the virtualization root (a cache
     the size of what was read), it is not a drive letter of its own, and it must be enabled as an
     optional Windows feature.
   - **Dokany** (believed LGPL-3.0 for the library, MIT for parts). LGPLv3 is believed incompatible
     with GPL-2.0-only for a combined work in the same way GPLv3 is; to check online. Not preferred.
3. Whatever is chosen, keep the mount layer out of `fs/` and `os/windows_user/`: a front-end crate
   (as `crates/bcw` is), so the licence question never reaches the upstream-bound series.

What would change this: the online check of items 1-4 above. Until then phase 2 design work may
assume "a FUSE-like callback API behind a front-end crate", which all three options give.
