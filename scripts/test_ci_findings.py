#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests of ci-findings.py: urlopen is replaced by made-up answers in the shape GitHub gave on
2026-12-22, so nothing here uses the network.

usage: python3 -I scripts/test_ci_findings.py
"""

import contextlib
import datetime
import email.message
import http.client
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("ci_findings", os.path.join(HERE, "ci-findings.py"))
ci = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci)

NOW = datetime.datetime(2026, 12, 22, 12, 0, tzinfo=datetime.UTC)
LINK = "https://github.com/windwerfer/winbcachefs/actions/runs/"
FILES = {
    ".github/workflows/ci.yml": "name: CI\non:\n  push:\n",
    ".github/workflows/canary.yml": "on:\n  schedule:\n    - cron: '23 3 * * *'\n",
    ".github/workflows/codeql.yml": 'on:\n  schedule:\n    # staggered\n    - cron: "27 7 * * 3"\n',
    ".github/dependabot.yml": "updates:\n  - schedule:\n      interval: weekly\n",
}
CI, CANARY, CODEQL, DEPENDABOT = 1, 2, 3, 4
EXIT_ONE = "Process completed with exit code 1."


def workflow(ident, name, path, state="active"):
    return {"id": ident, "name": name, "path": path, "state": state,
            "created_at": "2026-12-05T17:24:51.000Z", "html_url": f"https://github.com/w/{ident}"}


def run(ident, owner, day, conclusion="success", event="push", status="completed", name="run"):
    return {"id": ident, "workflow_id": owner, "name": name, "event": event, "status": status,
            "conclusion": conclusion, "created_at": f"2026-12-{day:02}T10:00:00Z",
            "head_sha": "3bc8259a84d2", "check_suite_id": ident * 10, "html_url": f"{LINK}{ident}"}


def job(ident, name="build", conclusion="success", annotations=0):
    return {"id": ident, "name": name, "conclusion": conclusion, "html_url": f"{LINK}1/job/{ident}",
            "output": {"annotations_count": annotations}}


def note(level, title, message):
    return {"annotation_level": level, "title": title, "message": message}


def refusal(code, **headers):
    message = email.message.Message()
    for key, value in headers.items():
        message[key.replace("_", "-")] = value
    return urllib.error.HTTPError("https://api.github.com", code, "refused", message, io.BytesIO())


class Answer(io.BytesIO):
    headers = {"x-ratelimit-remaining": "42"}


class CiFindings(unittest.TestCase):
    """A green GitHub in self.answers, by the start of the path; each test breaks something."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        for path, text in FILES.items():
            self.write(path, text)
        self.accept("")
        self.workflows = [workflow(CI, "CI", ".github/workflows/ci.yml"),
                          workflow(CANARY, "Canary", ".github/workflows/canary.yml"),
                          workflow(CODEQL, "CodeQL", ".github/workflows/codeql.yml"),
                          workflow(DEPENDABOT, "Dependabot Updates",
                                   "dynamic/dependabot/dependabot-updates")]
        self.runs = [run(11, CI, 22), run(21, CANARY, 22, event="schedule"), run(31, CODEQL, 22),
                     run(41, DEPENDABOT, 20, event="dynamic", name="cargo in /. - Update #7")]
        self.jobs = {11: [job(111), job(112, "skipped one", "skipped")], 21: [job(211)],
                     31: [job(311)]}
        self.answers = {
            "/pulls?": [],
            f"/actions/workflows/{CODEQL}/runs?branch=main&event=schedule":
                {"total_count": 1, "workflow_runs": [run(30, CODEQL, 16, event="schedule")]}}
        self.asked = []

    def write(self, path, text):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def accept(self, text):
        self.write("scripts/ci-accepted.toml", text)

    def urlopen(self, request, timeout):
        self.assertTrue(timeout)
        self.assertEqual(request.get_method(), "GET")
        self.assertTrue(request.full_url.startswith(ci.API))
        path = request.full_url[len(ci.API):]
        self.asked.append(path)
        everything = {
            "/actions/workflows?": {"total_count": len(self.workflows), "workflows": self.workflows},
            "/actions/runs?branch=main": {"total_count": 222, "workflow_runs": self.runs}}
        for ident, jobs in self.jobs.items():
            everything[f"/check-suites/{ident * 10}/"] = {"total_count": len(jobs),
                                                          "check_runs": jobs}
        for start, answer in [*self.answers.items(), *everything.items()]:
            if path.startswith(start):
                if isinstance(answer, Exception):
                    raise answer
                return Answer(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
        raise AssertionError(f"unexpected request {path}")

    def check(self, code):
        """Runs the program, expects exit @code, returns its output."""
        out = io.StringIO()
        with mock.patch("urllib.request.urlopen", self.urlopen), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = ci.main([], self.root, NOW)
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def lines(self, code, word):
        return [line for line in self.check(code).splitlines() if line.startswith(word)]


class Found(CiFindings):
    def test_green(self):
        self.assertEqual(len(self.lines(0, "ok")), 5)
        self.assertLess(len(self.asked), 10)

    def test_red_run(self):
        self.runs[0]["conclusion"] = "failure"
        self.jobs[11].append(job(113, "Port", "failure", 1))
        self.answers["/check-runs/113/"] = [note("failure", None, EXIT_ONE)]
        [line] = self.lines(1, "FINDING")
        self.assertIn(f"CI: Port: ended as failure | {EXIT_ONE}; {LINK}1/job/113", line)

    def test_red_run_without_a_red_job(self):
        self.runs[0]["conclusion"] = "startup_failure"
        self.jobs[11] = []
        [line] = self.lines(1, "FINDING")
        self.assertIn(f"the run ended as startup_failure; {LINK}11", line)

    def test_red_run_whose_jobs_cannot_be_read(self):
        self.runs[0]["conclusion"] = "failure"
        self.answers["/check-suites/110/"] = refusal(500)
        self.assertEqual(len(self.lines(1, "FINDING")), 1)
        self.assertEqual(len(self.lines(1, "UNKNOWN")), 1)

    def test_red_job_in_a_green_run(self):
        self.jobs[11].append(job(113, "Port, tests on Windows", "failure"))
        self.assertIn("Windows: ended as failure;", self.lines(1, "FINDING")[0])

    def test_red_job_whose_annotations_cannot_be_read(self):
        self.jobs[11].append(job(113, "Port", "failure", 1))
        self.answers["/check-runs/113/"] = refusal(500)
        self.assertEqual(len(self.lines(1, "FINDING")), 1)

    def test_hidden_failure_in_a_green_run(self):
        self.jobs[21] = [job(211, "Front end", annotations=2)]
        self.answers["/check-runs/211/"] = [
            note("warning", "Front end on master", "failed: apply; see the job summary"),
            note("failure", "", EXIT_ONE)]
        [line] = self.lines(1, "FINDING")
        self.assertIn("Canary: Front end: hidden in a green job: Front end on master: failed: apply",
                      line)
        self.assertNotIn(EXIT_ONE, line)

    def test_red_canary_is_one_line_per_job(self):
        """A failed stage, then canary-verdict.py's error and exit: the cause stands there once."""
        self.runs[1]["conclusion"] = "failure"
        self.jobs[21] = [job(211, "Series", "failure", 3), job(212, "Front end", "failure", 3),
                         job(213, "Reused files")]
        for ident, title in ((211, "Upstream canary"), (212, "Front end on upstream master")):
            self.answers[f"/check-runs/{ident}/"] = [
                note("failure", "", EXIT_ONE), note("failure", title, "failed: apply; not run: setup"),
                note("failure", "", EXIT_ONE)]
        series, front = self.lines(1, "FINDING")
        self.assertIn("Canary: Series: ended as failure | Upstream canary: failed: apply; "
                      f"not run: setup; {LINK}1/job/211", series)
        self.assertEqual(front.count("failed: apply"), 1)
        self.assertNotIn(EXIT_ONE, series + front)

    def test_failed_step_without_a_warning(self):
        self.jobs[21] = [job(211, annotations=1)]
        self.answers["/check-runs/211/"] = [note("failure", "", EXIT_ONE)]
        self.assertIn(EXIT_ONE, self.lines(1, "FINDING")[0])

    def test_notice_is_no_finding(self):
        self.jobs[21] = [job(211, annotations=1)]
        self.answers["/check-runs/211/"] = [note("notice", "Skipped", "no token")]
        self.check(0)

    def test_text_from_github_stays_on_one_line(self):
        self.jobs[21] = [job(211, annotations=1)]
        self.answers["/check-runs/211/"] = [note("warning", "a\x1b[2J\nok  CI", "x" * 1000)]
        [line] = self.lines(1, "FINDING")
        self.assertNotIn("\x1b", line)
        self.assertLess(len(line), 500)

    def test_dependabot_pull_request(self):
        self.answers["/pulls?"] = [
            {"number": 5, "title": "Bump serde", "user": {"login": "dependabot[bot]"}},
            {"number": 6, "title": "Other", "user": {"login": "someone"}}]
        [line] = self.lines(1, "FINDING")
        self.assertIn("Bump serde; https://github.com/windwerfer/winbcachefs/pull/5", line)

    def test_dependabot_run(self):
        name = "actions in / - Update #"
        self.runs += [run(42, DEPENDABOT, 21, "failure", "dynamic", name=name + "9"),
                      run(43, DEPENDABOT, 19, "success", "dynamic", name=name + "8")]
        self.assertIn("ended as failure", self.lines(1, "FINDING")[0])
        self.runs.append(run(44, DEPENDABOT, 22, "success", "dynamic", name=name + "10"))
        self.check(0)


class Which(CiFindings):
    """Which run counts."""

    def test_older_failure_does_not_count(self):
        self.runs.append(run(10, CI, 21, "failure"))
        self.check(0)

    def test_running_one_is_passed_over(self):
        self.runs.append(run(12, CI, 23, None, status="in_progress"))
        self.assertIn("CI: 2 job(s)", self.check(0))

    def test_cancelled_and_replaced(self):
        self.runs += [run(12, CI, 23, "cancelled"), run(13, CI, 24, None, status="queued")]
        self.check(0)

    def test_cancelled_and_not_replaced(self):
        self.runs.append(run(12, CI, 23, "cancelled"))
        self.jobs[12] = [job(121, conclusion="cancelled")]
        self.assertIn("ended as cancelled", self.lines(1, "FINDING")[0])

    def test_run_outside_the_first_page(self):
        del self.runs[0]
        self.answers[f"/actions/workflows/{CI}/runs?"] = {"workflow_runs": [run(11, CI, 9)]}
        self.assertIn("CI: 2 job(s) at 3bc8259, 2026-12-09", self.check(0))

    def test_no_run_at_all(self):
        del self.runs[0]
        self.answers[f"/actions/workflows/{CI}/runs?"] = {"workflow_runs": []}
        self.assertEqual(len(self.lines(0, "none")), 1)


class Schedule(CiFindings):
    def test_stale(self):
        self.runs[1] = run(21, CANARY, 20, event="schedule")
        self.assertIn("last scheduled run 2026-12-20, due every 1 day(s)",
                      self.lines(1, "FINDING")[0])

    def test_a_push_does_not_hide_a_stale_schedule(self):
        self.answers[f"/actions/workflows/{CODEQL}/runs?branch=main&event=schedule"] = {
            "workflow_runs": [run(30, CODEQL, 2, event="schedule")]}
        self.assertIn("CodeQL: the schedule stopped", self.lines(1, "FINDING")[0])

    def test_never_ran(self):
        self.answers[f"/actions/workflows/{CODEQL}/runs?branch=main&event=schedule"] = {
            "workflow_runs": []}
        self.assertIn("no scheduled run yet", self.lines(1, "FINDING")[0])

    def test_switched_off_by_github(self):
        self.workflows[1]["state"] = "disabled_inactivity"
        self.assertIn("switched it off", self.lines(1, "FINDING")[0])

    def test_switched_off_by_hand_and_removed(self):
        self.workflows[0]["state"] = "disabled_manually"
        os.remove(os.path.join(self.root, ".github/workflows/canary.yml"))
        self.assertEqual(len(self.lines(0, "off")), 2)

    def test_intervals(self):
        self.assertEqual([ci.cron_days(c) for c in ("1 2 * * *", "1 2 * * 3", "1 2 3 * *")],
                         [1, 7, 31])
        with self.assertRaises(ci.Unknown):
            ci.cron_days("*/5 * * * *")

    def test_unreadable_schedule(self):
        for text in ("on:\n  schedule: [{cron: x}]\n", "on:\n  schedule:\n    - cron: '1 */2 * * *'\n"):
            self.write(".github/workflows/canary.yml", text)
            self.assertEqual(len(self.lines(3, "UNKNOWN")), 1)
        self.write(".github/dependabot.yml", "")
        self.assertEqual(len(self.lines(3, "UNKNOWN")), 2)


class NotChecked(CiFindings):
    def test_rate_limit_from_the_start(self):
        self.answers["/actions/workflows?"] = refusal(403, x_ratelimit_remaining="0",
                                                      x_ratelimit_reset="1797935989")
        text = self.check(3)
        self.assertIn("rate limit is reached", text)
        self.assertIn("after 10:39 UTC", text)
        self.assertNotIn("\nok", "\n" + text)
        self.assertEqual(len(self.asked), 1)

    def test_rate_limit_halfway_keeps_the_findings(self):
        self.jobs[11].append(job(113, "Port", "failure"))
        self.answers["/check-suites/210/"] = refusal(429)
        text = self.check(1)
        self.assertIn("run this again in an hour", text)
        self.assertIn("CodeQL: GitHub's rate limit", text)

    def test_other_refusal(self):
        self.answers["/check-suites/110/"] = refusal(403, x_ratelimit_remaining="9")
        self.assertIn("answered 403", self.lines(3, "UNKNOWN")[0])

    def test_no_network(self):
        for error in (urllib.error.URLError("Name or service not known"), TimeoutError(),
                      http.client.IncompleteRead(b"")):
            self.asked.clear()
            self.answers["/actions/workflows?"] = error
            self.assertIn("no answer from GitHub", self.check(3))
            self.assertEqual(len(self.asked), 1)

    def test_damaged_answers(self):
        good = dict(self.answers)
        for start in ("/actions/workflows?", "/actions/runs?", "/check-suites/110/", "/pulls?"):
            for answer in (b"", b"<html>", b"\xff", {}, None, {"message": "x"}, 7,
                           {"total_count": 0, "workflows": [], "workflow_runs": [],
                            "check_runs": []}):
                with self.subTest(start=start, answer=answer):
                    self.answers = {**good, start: answer}
                    self.assertTrue(self.lines(3, "UNKNOWN"))

    def test_incomplete_lists(self):
        self.answers["/check-suites/110/"] = {"total_count": 101, "check_runs": [job(111)]}
        self.assertIn("more than one page", self.lines(3, "UNKNOWN")[0])
        self.jobs[21] = [job(211, annotations=2)]
        self.answers["/check-runs/211/"] = [note("notice", "", "x")]
        self.assertIn("1 of 2 annotations", self.lines(3, "UNKNOWN")[1])


class Accepted(CiFindings):
    ENTRY = ('[[accepted]]\nworkflow = "Canary"\njob = "build"\nmessage = "old and harmless"\n'
             'reason = "goes away"\n')

    def test_accepted_warning(self):
        self.jobs[21] = [job(211, "build (x)", annotations=1)]
        self.answers["/check-runs/211/"] = [note("warning", "Old", "this is old and harmless")]
        self.check(1)
        self.accept(self.ENTRY)
        self.assertIn("1 accepted warning(s)", self.check(0))

    def test_another_warning_is_still_found(self):
        self.accept(self.ENTRY)
        self.jobs[21] = [job(211, annotations=2)]
        self.answers["/check-runs/211/"] = [note("warning", "", "old and harmless"),
                                            note("warning", "", "new and bad")]
        [line] = self.lines(1, "FINDING")
        self.assertNotIn("harmless", line)

    def test_a_red_job_cannot_be_accepted(self):
        self.accept(self.ENTRY)
        self.jobs[21] = [job(211, conclusion="failure", annotations=1)]
        self.answers["/check-runs/211/"] = [note("warning", "", "old and harmless")]
        self.check(1)

    def test_damaged_list(self):
        for text in ("[[accepted]\n", self.ENTRY.replace('reason = "goes away"\n', ""),
                     self.ENTRY.replace("old and harmless", "a")):
            self.accept(text)
            self.assertIn("ci-accepted.toml", self.check(2))
        self.assertEqual(self.asked, [])

    def test_the_real_list(self):
        ci.load_accepted(os.path.join(HERE, "ci-accepted.toml"))


if __name__ == "__main__":
    unittest.main()
