# Session R3b: finish R3 (harness in git, pwsh in the devcontainer, kit rebuild)

R3 (`prompts/r3.md`, 929d68b) stopped at the usage watchdog after items 1 and 2 (663b21d, 12a185f, 0fb3f14).
Read `prompts/r3.md` and the HANDOFF first; everything there still holds. Do items 0, 3 and 4 below.

## Owner decisions (2026-12-17 04:52 CET)
- Writing to `.devcontainer/` is allowed for this work (a pwsh installer script, the Dockerfile, README.md).
  `.claude/settings.local.json` allows Edit/Write there. **The owner wants to be told about every
  `.devcontainer/` change**: list each changed file, what changed and why, in the final message and in HANDOFF.
- Installing the library PowerShell needs (`libicu76`, plus anything else pwsh really needs) in the Dockerfile is approved.
- Order: this session, then a SonarCloud session. Do not touch Sonar items here.

## Items (commit after each, path-limited)
0. Re-run the kit self-test through R2's harness (`/var/tmp/r2/harness`, pwsh from `/var/tmp/r2/pwshl`) on the
   current kit build, because the unclean message wording changed in 12a185f after the 33/33 run. Report the count.
3. As in `prompts/r3.md` item 3: the harness into git, pinned pwsh 7.4.22 with sha256 in the devcontainer
   (installer script + Dockerfile with libicu76 + README), wired into `cargo xtask verify` (or a clearly named gate)
   with a clean skip message when pwsh is absent; until the container is rebuilt the harness finds pwsh under /var/tmp.
   Document what the stubs replace and what stays untested.
   If a `.devcontainer/` write is still refused, do not work around it: put the exact file contents under
   `tmp/devcontainer-staged/` (ignored), say so in HANDOFF, and continue with the rest.
4. As in `prompts/r3.md` item 4. `/var/tmp/bcw/nvme-kit` now exists (prepare-nvme ran 2026-12-16, exit 0:
   dev-plain 4/4, dev-replicas 5/5, encrypted-zstd 6/6, block size 4096), so build the kit with
   `--manifests /var/tmp/bcw/nvme-kit`. HANDOFF top: what Thomas does next (rebuild the container for pwsh; push;
   on Windows the self-test and the NVMe run per the kit's nvme\README.txt), devlog, ROADMAP sessions row.
   Give the kit zip path and its commit.

## Rules and gates
Same as `prompts/r3.md`: `cargo xtask ci` and `cargo xtask verify` pass before each commit; git status clean at the end;
no SD or NVMe writes, no prepare-nvme, no VM, no push, no sudo, never edit `scripts/run-gated.sh`.
Commit identity and trailers as before (Assisted-by: Claude Opus 5.5 via Claude Code (implementation) and
Assisted-by: Grok (project management and review)).
