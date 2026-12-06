# WinFsp licence: checked against the current texts, a recommendation for the owner to confirm

Status: **verified online on 2026-12-06 against the current texts; still a recommendation, not legal
advice.** Thomas decides (decision 2026-12-05, "WinFsp licence must be checked before phase 2"). The
facts below carry the URL and the version they were read from.

## The question

This tree is GPL-2.0-only (upstream's SPDX). Phase 2 needs a FUSE-like layer on Windows. WinFsp is
GPLv3, and GPLv3 code cannot be combined with GPL-2.0-only code (GPL-2.0-only cannot be upgraded). The
question is whether WinFsp's own exception removes that obstacle, and what we may link.

## Verified facts

1. **WinFsp's licence is GPLv3 plus a FLOSS exception.** `License.txt` on the default branch and at
   release v2.2 (WinFsp 2026, published 2026-11-19) are byte-identical (sha256
   `68ae2fa9d8e6110ebdc9a236beecf118e279f8a26530daf09c9e682c231f7879`, blob
   `372164f96a3c976286f082eb4cece6c2287c60a5`; the file last changed in 2021 for the ARM64 port, the
   exception itself dates from 2017). Source:
   https://github.com/winfsp/winfsp/blob/master/License.txt
   (raw: https://raw.githubusercontent.com/winfsp/winfsp/v2.2/License.txt). Exact wording:

   > The WinFsp project is Copyright (C) Bill Zissimopoulos. It is licensed
   > under the terms of the GPLv3.
   >
   > As a special exception to GPLv3, Bill Zissimopoulos grants additional
   > permissions to Free/Libre and Open Source Software ("FLOSS") without requiring
   > that such software is covered by the GPLv3.
   >
   >     1. Permission to link with a platform specific version of the WinFsp DLL
   >     (one of: winfsp-a64.dll, winfsp-x64.dll, winfsp-x86.dll, winfsp-msil.dll).
   >
   >     2. Permission to distribute unmodified binary releases of the WinFsp
   >     installer (as released by the WinFsp project).
   >
   >     These permissions (and no other) are granted provided that the software:
   >
   >     1. Is distributed under a license that satisfies the Free Software
   >     Definition Version 1.141 (https://www.gnu.org/philosophy/free-sw.en.html)
   >     or the Open Source Definition Version 1.9 (https://opensource.org/osd).
   >
   >     2. Includes the copyright notice "WinFsp - Windows File System Proxy,
   >     Copyright (C) Bill Zissimopoulos" and a link to the WinFsp repository in
   >     its user-interface and any user-facing documentation.
   >
   >     3. Is not linked or distributed with proprietary (non-FLOSS) software.
   >     [You cannot mix FLOSS and proprietary software while using WinFsp under
   >     this special exception.]
   >
   > Commercial licensing options are also available: Please contact
   > Bill Zissimopoulos.

2. **The exception names no list of licences.** The earlier draft assumed one; there is none. The test
   is whether our licence satisfies the Free Software Definition or the Open Source Definition.
   GPL-2.0-only satisfies both (the GPLv2 is on the FSF's list of free licences and is OSI-approved),
   and "or later" plays no part. **So GPL-2.0-only qualifies**, on the text. The permission is for
   dynamic linking of the DLL (item 1) and for redistributing the unmodified installer (item 2): both
   are what phase 2 needs. Conditions we must meet: the copyright notice and the repository link in
   the user interface and the user documentation, and nothing proprietary linked or shipped with it
   (item 3 reads on the whole distribution, so no closed-source codec or helper in the same package).
3. **The Rust bindings are GPL-3.0 without that exception, so they are out.** The `winfsp` crate
   (0.13.2+winfsp-2.1) and `winfsp-sys` (0.12.1+winfsp-2.1), repository
   https://github.com/SnowflakePowered/winfsp-rs, are licensed "under the terms of the GNU General
   Public License version 3" (its README, "Legal"; crates.io licence field `GPL-3.0`; no exception
   text in `LICENSE.md`). The WinFsp exception covers linking the DLL, not combining another
   author's GPLv3 code into our program, so using the crate would put GPLv3-only code into a
   GPL-2.0-only program. Do not depend on it. Write our own small FFI (a few `extern` declarations,
   loaded with `LoadLibrary`/`GetProcAddress` or delay-load) in the front-end crate.
4. **Residual risks to settle with a lawyer or the author, not by us:** (a) `inc/winfsp/winfsp.h`
   carries a GPLv3-only notice with no exception text of its own
   (https://github.com/winfsp/winfsp/blob/master/inc/winfsp/winfsp.h); the repository-level
   `License.txt` is where the exception lives, and the exception is about linking the DLL. Writing
   our own declarations from the documented API is the usual reading, but copying the header's text
   is not covered in so many words. (b) The exception depends on the author's goodwill and on its
   text staying as is; pin the version we tested and keep a copy of `License.txt` next to the
   binary. (c) A ready answer would be a short written confirmation from Bill Zissimopoulos
   (the contact is in `License.txt`).

## Alternatives, verified

- **Dokany** (https://github.com/dokan-dev/dokany, release v2.3.1.1000 of 2025-09-28). Its README
  ("Licensing") says "Dokan contains LGPL and MIT licensed programs": the driver `dokan3.sys`, the
  user-mode library `dokan3.dll`, `dokannp3.dll`, `dokanfuse3.dll` and the installer are **LGPL**
  (`license.lgpl.txt` is the GNU Lesser General Public License version 3); `dokanctl.exe`, the
  samples and the conformance tests are MIT. GitHub shows no single licence for the repository.
  The LGPLv3 allows linking from a program under other terms (its section 4) but the combined
  work must let users replace the library and modify it, and the FSF treats GPLv3-family licences as
  incompatible with GPL-2.0-only for combined works; whether section 4 rescues a GPL-2.0-only
  program is a lawyer's question. Not preferred. A Rust binding exists (`dokan` crate 0.3.1+dokan206,
  MIT) but targets Dokan 2.0.6, not the current 2.3.1.
- **ProjFS** (Windows Projected File System, part of Windows 10 1809 and later): no third-party
  licence. The Win32 API is exposed by `windows-sys` (feature `Win32_Storage_ProjectedFileSystem`,
  licence `MIT OR Apache-2.0`). Read-only fits it: the provider projects a directory tree and
  hydrates files on first access. Limits: hydrated files become real files on an NTFS volume under
  the virtualization root, it is not a drive of its own, and it is an optional Windows feature.
- **A process boundary** keeps any licence question out of the engine process: a small WinFsp (or
  Dokan) front end in its own process, talking to the GPL-2.0 engine process over a pipe with a
  narrow, generic protocol (lookup, getattr, readdir, read). Cost: a copy per read and a protocol to
  maintain. It is the fallback if the residual risks in item 4 are not accepted.

## Recommendation

1. **Use WinFsp**, linking `winfsp-x64.dll` dynamically through our own FFI, shipping the WinFsp
   installer unmodified with `License.txt` next to it, showing the required notice and repository
   link in the program's UI and README, and shipping nothing proprietary alongside. This is the best
   technical fit (a FUSE-like API, read-only first, mature) and the exception's text covers it,
   with GPL-2.0-only qualifying.
2. **Do not use the `winfsp` or `winfsp-sys` crates** (GPL-3.0, no exception).
3. Ask the author for a one-line confirmation before the first public release (item 4c); if he
   declines or the text changes, fall back to ProjFS for read-only, or a process boundary.
4. Keep the mount layer out of `fs/` and `os/windows_user/`: a front-end crate (as `crates/bcw` is),
   so the licence question never reaches the upstream-bound series.
5. Record the version tested (WinFsp v2.2, `License.txt` blob `372164f9...`) and the exact exception
   in decisions.md when Thomas decides.
