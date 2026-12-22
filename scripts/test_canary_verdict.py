#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Tests of canary-verdict.py, and of how .github/workflows/canary.yml uses it: the last step of each
job is taken out of the workflow and run by bash, as the runner does.

usage: python3 -I scripts/test_canary_verdict.py
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPEC = importlib.util.spec_from_file_location("canary_verdict",
                                              os.path.join(HERE, "canary-verdict.py"))
verdict = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verdict)

SEE = "see the job's log and summary"


def steps(**outcomes):
    """GitHub's steps context as JSON: continue-on-error makes every conclusion a success."""
    return json.dumps({name: {"outputs": {}, "outcome": outcome, "conclusion": "success"}
                       for name, outcome in outcomes.items()})


def jobs():
    """job -> its text, from canary.yml."""
    with open(os.path.join(ROOT, ".github/workflows/canary.yml"), encoding="utf-8") as f:
        text = f.read().split("\njobs:\n")[1]
    parts = re.split(r"^  (\w+):\n", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def job_steps(text):
    """The steps of a job's @text, each as its own text."""
    return re.split(r"^      - ", text.split("\n    steps:\n")[1], flags=re.M)[1:]


class Verdict(unittest.TestCase):
    def check(self, code, context, *args):
        """Runs the program on @context, expects exit @code, returns its output."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"STEPS": context}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(verdict.main(list(args)), code)
        return out.getvalue()

    def test_all_ok(self):
        out = self.check(0, steps(apply="success", tests="success"), "T", "x=1")
        self.assertEqual(out, "T: every stage succeeded: apply, tests\n")

    def test_failed_and_not_run(self):
        out = self.check(1, steps(apply="failure", setup="skipped", tests="skipped"), "T")
        self.assertEqual(out, f"::error title=T::failed: apply; not run: setup, tests; {SEE}\n")

    def test_only_skipped(self):
        self.assertIn("::not run: tests;", self.check(1, steps(apply="success", tests="skipped"), "T"))

    def test_cancelled(self):
        self.assertIn("::cancelled: tests;", self.check(1, steps(tests="cancelled"), "T"))

    def test_unknown_outcome_is_not_a_success(self):
        self.assertIn("::ended as new: tests;", self.check(1, steps(tests="new"), "T"))

    def test_detail_and_escapes(self):
        out = self.check(1, steps(a="failure"), "T, u: v", "100%\nx")
        self.assertEqual(out, f"::error title=T%2C u%3A v::failed: a; 100%25%0Ax; {SEE}\n")

    def test_no_stages(self):
        for context in ("", "{}", "[1]", '{"a": {}}'):
            self.assertIn("::error title=T::cannot read", self.check(2, context, "T"))

    def test_usage(self):
        self.assertIn("usage:", self.check(2, "{}"))


class Workflow(unittest.TestCase):
    """canary.yml hides no failure."""

    def test_no_job_continues_on_error(self):
        self.assertEqual(len(jobs()), 5)
        for name, text in jobs().items():
            self.assertNotRegex(text, r"(?m)^    continue-on-error:", name)

    def test_every_stage_that_may_fail_has_an_id(self):
        for name, text in jobs().items():
            for step in job_steps(text):
                if "continue-on-error:" in step:
                    self.assertRegex(step, r"(?m)^        id: \w+$", name)

    def run_last(self, text, context, folder):
        """Runs the last step of the job @text in @folder; (exit code, output)."""
        last = job_steps(text)[-1]
        self.assertIn("        if: always()\n", last)
        self.assertIn("          STEPS: ${{ toJSON(steps) }}\n", last)
        self.assertNotIn("continue-on-error", last)
        script = textwrap.dedent(last.split("        run: |\n")[1].split("\n\n")[0])
        shell = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script]
        done = subprocess.run(shell, cwd=folder, stdout=subprocess.PIPE, text=True, check=False,
                              stderr=subprocess.DEVNULL,
                              env={**os.environ, "STEPS": context, "RUNNER_TEMP": folder})
        return done.returncode, done.stdout

    def test_last_step(self):
        for name, text in jobs().items():
            ids = re.findall(r"(?m)^        id: (\w+)$", text)
            self.assertGreater(len(ids), 1, name)
            with self.subTest(job=name), tempfile.TemporaryDirectory() as folder:
                os.symlink(HERE, os.path.join(folder, "scripts"))
                good = dict.fromkeys(ids, "success")
                self.assertEqual(self.run_last(text, steps(**good), folder)[0], 0)
                for outcome, word in verdict.WORDS.items():
                    code, out = self.run_last(text, steps(**{**good, ids[-1]: outcome}), folder)
                    self.assertEqual(code, 1)
                    self.assertEqual(out.count("::error "), 1)
                    self.assertIn(f"::{word}: {ids[-1]}; {SEE}\n", out)

    def test_details(self):
        with tempfile.TemporaryDirectory() as folder:
            os.symlink(HERE, os.path.join(folder, "scripts"))
            for name, text in (("canary.txt", "ref=master\napply=ok\ncheck=fail\nreason=error\n"),
                               ("hostile-results.toml", "hostile_crash = 2\nhostile_hang = 0\n")):
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    f.write(text)
            for job, detail in (("canary", "apply=ok check=fail"), ("hostile", "hostile_crash = 2")):
                _, out = self.run_last(jobs()[job], steps(**{job: "failure"}), folder)
                self.assertIn(f"::failed: {job}; {detail}; {SEE}\n", out)


if __name__ == "__main__":
    unittest.main()
