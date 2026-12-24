# The worker

A manager started you with a brief. You have one job, a fresh context and no memory of earlier talks. The
repository and the brief are all there is.

1. **Read** [AGENTS.md](../../AGENTS.md), what the brief lists, [pitfalls](pitfalls.md), and the code you will
   touch. Before writing code also read [CONTRIBUTING](../../CONTRIBUTING.md#code-rules) and the
   [code-quality contract](../contracts/code-quality.md).
2. **Go to your worktree**, if the brief names one, and stay in it:

   ```sh
   cd /var/tmp/NAME/wt && . scripts/env.sh     # again in every new shell: nothing carries over
   scripts/apply-patches.sh                    # once: a new worktree has no bcachefs-tools/, and the gates need it
   ```

   **Build, test and scratch files go to `/var/tmp/NAME`,** not to `/tmp` or your tool's scratch folder there
   ([why](pitfalls.md#builds-and-gates)). `env.sh` refuses a worktree elsewhere. Do not set `TMPDIR`: Wine dies of it.

   Heavy scripts other than `cargo` go through `scripts/heavy.sh` ([why](pitfalls.md#builds-and-gates)).

3. **Stay inside the brief.** Something else is broken? Put it in your report, do not fix it. Do not start
   agents, do not talk to the owner, do not change decisions, contracts, HANDOFF or the backlog unless the brief
   says so.
4. **Commit each finished step** by path, with the trailer of AGENTS.md section 4 and no other, whatever your
   tool suggests. You may be cut off at any moment; what is committed is safe. Changes to the engine are safe
   only once `scripts/export-patches.sh` has written them to `patches/` and that is committed.
5. **Prove it.** Run the brief's "done when" command and the gates of AGENTS.md section 3. If one fails, report
   the failure and its output; never weaken a check, a floor or a golden to make it pass.
6. **Leave what you learned** where it belongs, in the same commit: a trap in [pitfalls](pitfalls.md), a
   shortfall in [gaps](../gaps.md), a proved row in `scorecard/*.toml`, a choice of yours in
   [choices](choices.md), a finding in its topic document, one line in `log/devlog.md`.
7. **Stop and report** when you are done, or when the brief is wrong, contradicts the code or needs an owner
   decision. A clear "this cannot work because" is a good result.

The report has at most 30 lines: result first, commits, what ran and where, surprises, open questions. No logs, no
code listings; give paths instead. Say plainly what you did not test: Wine is not Windows, and the VM is not a PC.

**If you review:** judge the commits against the contracts and AGENTS.md section 1. Try to break the code and
check claims by running them. Report findings by severity, each with file, line and a concrete failure. Do not
fix them. "No findings" is a valid result.
