#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Tests of scripts/heavy.sh and of what scripts/env.sh does to a shell.

usage: scripts/test_heavy.py"""
import os
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HEAVY = os.path.join(HERE, "heavy.sh")


class Heavy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.env = {k: v for k, v in os.environ.items() if k != "BCW_HEAVY"}
        self.env["BCW_HEAVY_LOCK"] = os.path.join(self.dir, "new", "lock")

    def run_heavy(self, *cmd, **kw):
        return subprocess.run([HEAVY, *cmd], env=self.env, capture_output=True, text=True, timeout=30, **kw)

    def test_lowest_priority_and_the_exit_code(self):
        r = self.run_heavy("bash", "-c", "ps -o ni= -p $$; ionice -p $$; exit 7")
        self.assertEqual((r.returncode, r.stdout.split(), r.stderr), (7, ["19", "idle"], ""))

    def test_no_command(self):
        self.assertEqual(self.run_heavy().returncode, 2)

    def test_two_jobs_do_not_overlap(self):
        log = os.path.join(self.dir, "log")
        job = 'echo start >> "$0"; sleep 0.5; echo end >> "$0"'
        jobs = [subprocess.Popen([HEAVY, "bash", "-c", job, log], env=self.env, stderr=subprocess.DEVNULL)
                for _ in range(3)]
        self.assertEqual([j.wait(timeout=30) for j in jobs], [0, 0, 0])
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read().split(), ["start", "end"] * 3)

    def test_a_job_inside_a_job_does_not_wait_for_itself(self):
        r = self.run_heavy(HEAVY, "echo", "inner")
        self.assertEqual((r.returncode, r.stdout), (0, "inner\n"))

    def test_what_a_job_leaves_behind_does_not_keep_the_lock(self):
        r = self.run_heavy("bash", "-c", "sleep 20 > /dev/null 2>&1 & echo $!")
        self.addCleanup(subprocess.run, ["kill", r.stdout.strip()], check=False)
        begin = time.monotonic()
        self.assertEqual(self.run_heavy("true").returncode, 0)
        self.assertLess(time.monotonic() - begin, 10)


class Env(unittest.TestCase):
    def test_a_worktree_outside_var_tmp_is_refused(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            main, tree = os.path.join(tmp, "main"), os.path.join(tmp, "wt")
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
            subprocess.run([*git, "init", "-q", main], check=True)
            for name in ("CORPUS", "UPSTREAM"):
                with open(os.path.join(main, name), "w", encoding="utf-8"):
                    pass
            subprocess.run([*git, "-C", main, "add", "."], check=True)
            subprocess.run([*git, "-C", main, "commit", "-q", "-m", "t"], check=True)
            subprocess.run([*git, "-C", main, "worktree", "add", "-q", tree], check=True, capture_output=True)
            r = subprocess.run(["bash", "-c", '. "$0"', os.path.join(HERE, "env.sh")], cwd=tree,
                               capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(r.returncode, 1)
            self.assertIn("make the worktree as /var/tmp/NAME/wt", r.stderr)


if __name__ == "__main__":
    unittest.main()
