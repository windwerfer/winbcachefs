#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Did any GitHub job of this project find something? Read-only, no login, about 20 requests.

Looks at the newest completed run on main of every active workflow and prints one line for it:

  ok       it succeeded and none of its jobs hides a failure
  FINDING  a run or job that did not succeed, a warning or failure annotation (a step or job with
           continue-on-error fails without turning the run red), a schedule that stopped, or an
           open pull request of Dependabot; one line each, with the link
  none     no completed run on main: the workflow is only called by others or runs on pull requests
  off      disabled by hand, or no longer in this checkout
  UNKNOWN  could not be checked, and why

A cancelled run that a newer one replaced is passed over. Accepted warnings are in
scripts/ci-accepted.toml. Schedules are read from this checkout's .github/.

usage: python3 -I scripts/ci-findings.py

exit codes: 0 nothing found; 1 findings (even if something else is UNKNOWN); 2 wrong arguments or a
damaged ci-accepted.toml; 3 no findings, but something could not be checked.
"""

import argparse
import datetime
import http.client
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.github.com/repos/windwerfer/winbcachefs"
PULLS = "https://github.com/windwerfer/winbcachefs/pull/"
TIMEOUT = 30  # seconds for one request
PAGE = 100  # GitHub's largest page
FINE = ("success", "skipped", "neutral")  # conclusions of a job that found nothing
DEPENDABOT = {"daily": 1, "weekly": 7, "monthly": 31}
NOT_COVERED = ("Dependabot alerts and code scanning alerts (GitHub wants a login), job logs and "
               "summaries, warnings that a tool only prints")


class Unknown(Exception):
    """Something could not be checked; the text says why."""


def when(stamp):
    """GitHub's time @stamp as an aware datetime."""
    return datetime.datetime.fromisoformat(stamp)


def clean(text, limit=300):
    """@text from GitHub on one line, without control characters, cut to @limit characters."""
    line = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return line if len(line) <= limit else line[:limit - 3] + "..."


class Api:
    """Reads the public API. Once the network or the rate limit fails, every later call fails."""

    def __init__(self):
        self.requests = 0
        self.left = "?"
        self.dead = None

    def get(self, path):
        """The decoded answer to GET @path."""
        if self.dead:
            raise Unknown(self.dead)
        self.requests += 1
        request = urllib.request.Request(API + path, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "ci-findings"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
                self.left = answer.headers.get("x-ratelimit-remaining", "?")
                body = answer.read()
        except urllib.error.HTTPError as e:
            raise Unknown(self.refused(e, path)) from e
        except (OSError, http.client.HTTPException) as e:
            self.dead = f"no answer from GitHub: {clean(str(e)) or type(e).__name__}"
            raise Unknown(self.dead) from e
        try:
            return json.loads(body)
        except ValueError as e:
            raise Unknown(f"damaged answer to {path}: {e}") from e

    def refused(self, error, path):
        """Why GitHub refused; a rate limit ends all further requests."""
        left = error.headers.get("x-ratelimit-remaining")
        if error.code == 429 or (error.code == 403
                                 and (left == "0" or "retry-after" in error.headers)):
            reset = error.headers.get("x-ratelimit-reset", "")
            again = "in an hour"
            if left == "0" and reset.isdecimal():
                at = datetime.datetime.fromtimestamp(int(reset), datetime.UTC)
                again = f"after {at:%H:%M} UTC"
            self.dead = ("GitHub's rate limit is reached (60 requests an hour without a login); "
                         f"run this again {again}")
            return self.dead
        return f"GitHub answered {error.code} to {path}"

    def listing(self, path, key):
        """The list @key of the answer to @path, which must be complete."""
        answer = self.get(path)
        if len(answer[key]) < answer["total_count"]:
            raise Unknown(f"{path} has more than one page ({answer['total_count']} entries)")
        return answer[key]


def newest(runs):
    """The newest completed run, passing over cancelled ones that a newer run replaced."""
    for i, run in enumerate(sorted(runs, key=lambda r: when(r["created_at"]), reverse=True)):
        if run["status"] == "completed" and not (run["conclusion"] == "cancelled" and i):
            return run
    return None


def cron_days(cron):
    """The interval of @cron in days, for the shapes our workflows use."""
    fields = cron.split()
    if len(fields) == 5 and fields[0].isdecimal() and fields[1].isdecimal() and fields[3] == "*":
        day, weekday = fields[2], fields[4]
        if day == "*" and weekday == "*":
            return 1
        if day == "*" and weekday.isdecimal():
            return 7
        if day.isdecimal() and weekday == "*":
            return 31
    raise Unknown(f"cannot tell the interval of cron '{cron}': extend cron_days() in this script")


def interval(root, path):
    """The days between two scheduled runs of workflow @path, or None without a schedule."""
    if path.startswith("dynamic/dependabot/"):
        with open(os.path.join(root, ".github/dependabot.yml"), encoding="utf-8") as f:
            found = re.findall(r"^\s+interval:\s*[\"']?(\w+)", f.read(), re.M)
        if not found or not set(found) <= set(DEPENDABOT):
            raise Unknown(f"cannot tell Dependabot's interval from {found}")
        return min(DEPENDABOT[i] for i in found)
    if path.startswith("dynamic/"):
        return None
    with open(os.path.join(root, path), encoding="utf-8") as f:
        text = f.read()
    crons = re.findall(r"^\s*-\s*cron:\s*([\"']?)(.*?)\1\s*(?:#.*)?$", text, re.M)
    if not crons and re.search(r"^\s+schedule:", text, re.M):
        raise Unknown(f"cannot read the schedule in {path}")
    return min((cron_days(cron) for _, cron in crons), default=None)


def load_accepted(path):
    """The entries of ci-accepted.toml; ValueError when one is incomplete or too broad."""
    with open(path, "rb") as f:
        entries = tomllib.load(f).get("accepted", [])
    for entry in entries:
        if (set(entry) != {"workflow", "job", "message", "reason"}
                or not all(isinstance(v, str) and v.strip() for v in entry.values())
                or len(entry["message"]) < 10):
            raise ValueError(f"needs workflow, job, message (10 or more characters), reason: {entry}")
    return entries


class Check:
    """One pass over all workflows; report() prints and keeps the tally."""

    def __init__(self, api, root, accepted, now):
        self.api, self.root, self.accepted, self.now = api, root, accepted, now
        self.tally = {}
        self.accepted_seen = 0

    def report(self, word, name, text):
        self.tally[word] = self.tally.get(word, 0) + 1
        print(f"{word:<8} {clean(name)}: {text}", flush=True)

    def guarded(self, name, check, *args):
        """Runs @check; whatever keeps it from an answer is UNKNOWN, never ok."""
        try:
            check(*args)
        except Unknown as e:
            self.report("UNKNOWN", name, str(e))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            self.report("UNKNOWN", name, f"GitHub's answer is not as expected: {e!r}")
        except OSError as e:
            self.report("UNKNOWN", name, f"cannot read this checkout: {e}")

    def bad(self):
        """How many lines so far are not fine."""
        return self.tally.get("FINDING", 0) + self.tally.get("UNKNOWN", 0)

    def everything(self):
        """Checks all workflows, then the pull requests."""
        self.guarded("workflows", self.workflows)
        self.guarded("Dependabot", self.pull_requests)

    def workflows(self):
        workflows = self.api.listing(f"/actions/workflows?per_page={PAGE}", "workflows")
        runs = self.api.get(f"/actions/runs?branch=main&per_page={PAGE}")["workflow_runs"]
        if not workflows or not runs:
            raise Unknown("GitHub lists no workflows or no runs on main")
        for w in workflows:
            own = [r for r in runs if r["workflow_id"] == w["id"]]
            self.guarded(w["name"], self.workflow, w, own)

    def workflow(self, w, runs):
        name, path, state = w["name"], w["path"], w["state"]
        dynamic = path.startswith("dynamic/")  # GitHub's own, without a file
        if not dynamic and not os.path.isfile(os.path.join(self.root, path)):
            self.report("off", name, f"{clean(path)} is not in this checkout, not checked")
            return
        if state == "disabled_inactivity":
            self.report("FINDING", name, "GitHub switched it off after 60 days without activity; "
                        f"enable it again: {w['html_url']}")
            return
        if state != "active":
            self.report("off", name, f"state {clean(state)}, not checked")
            return
        self.guarded(name, self.stale, w, runs)
        if dynamic:
            self.dynamic(name, runs)
        else:
            self.newest_run(w, runs)

    def stale(self, w, runs):
        """A finding when the last scheduled run is older than twice the interval."""
        days = interval(self.root, w["path"])
        if days is None:
            return
        event = "dynamic" if w["path"].startswith("dynamic/") else "schedule"
        runs = [r for r in runs if r["event"] == event] or self.api.get(
            f"/actions/workflows/{w['id']}/runs?branch=main&event={event}&per_page=1"
        )["workflow_runs"]
        last = max((when(r["created_at"]) for r in runs), default=None)
        if self.now - (last or when(w["created_at"])) > datetime.timedelta(days=2 * days):
            since = f"last scheduled run {last:%Y-%m-%d}" if last else "no scheduled run yet"
            self.report("FINDING", w["name"], f"the schedule stopped: {since}, due every "
                        f"{days} day(s); {w['html_url']}")

    def dynamic(self, name, runs):
        """Dependabot starts one run per update: the newest of each from the last two weeks."""
        titles = {}
        for r in runs:
            if self.now - when(r["created_at"]) <= datetime.timedelta(days=14):
                titles.setdefault(r["name"].split(" - Update #")[0], []).append(r)
        last = [r for r in map(newest, titles.values()) if r]
        bad = [r for r in last if r["conclusion"] != "success"]
        for r in bad:
            self.report("FINDING", name, f"{clean(r['name'])}: ended as "
                        f"{clean(str(r['conclusion']))}; {r['html_url']}")
        if not bad:
            self.report("ok" if last else "none", name,
                        f"{len(last)} update(s) in the last 14 days, by their conclusion only")

    def newest_run(self, w, runs):
        """Checks the newest completed run and its jobs."""
        run = newest(runs) or newest(self.api.get(
            f"/actions/workflows/{w['id']}/runs?branch=main&per_page=20")["workflow_runs"])
        if run is None:
            self.report("none", w["name"], "no completed run on main")
            return
        before, found = self.bad(), self.tally.get("FINDING", 0)
        accepted = self.accepted_seen
        jobs = []
        try:
            jobs = self.api.listing(
                f"/check-suites/{run['check_suite_id']}/check-runs?per_page={PAGE}", "check_runs")
            for job in jobs:
                self.guarded(w["name"], self.job, w["name"], job)
        finally:
            # a failed run is a finding even if its jobs cannot be read or do not show why
            if run["conclusion"] != "success" and self.tally.get("FINDING", 0) == found:
                self.report("FINDING", w["name"], f"the run ended as "
                            f"{clean(str(run['conclusion']))}; {run['html_url']}")
        if not jobs:
            raise Unknown(f"GitHub lists no jobs for {run['html_url']}")
        if self.bad() == before:
            accepted = self.accepted_seen - accepted
            note = f", {accepted} accepted warning(s)" if accepted else ""
            self.report("ok", w["name"], f"{len(jobs)} job(s) at {run['head_sha'][:7]}, "
                        f"{run['created_at'][:10]}{note}")

    def job(self, workflow, job):
        """Reports @job if it did not succeed or hides a failure."""
        name, failed = clean(job["name"]), job["conclusion"] not in FINE
        notes = []
        try:
            notes = self.annotations(job)
        except Unknown as e:
            if not failed:
                raise Unknown(f"{name}: {e}") from e
        texts = []
        for note in notes:
            if note["annotation_level"] == "notice":
                continue
            text = clean(": ".join(t for t in (note["title"], note["message"]) if t))
            if any(a["workflow"] == workflow and job["name"].startswith(a["job"])
                   and a["message"] in text for a in self.accepted):
                self.accepted_seen += 1
            else:
                texts.append(text)
        # "Process completed with exit code 1." says nothing beside a real message
        texts = [t for t in texts if not t.startswith("Process completed with")] or texts[:1]
        if failed:
            texts.insert(0, f"ended as {clean(str(job['conclusion']))}")
        elif texts:
            texts[0] = "hidden in a green job: " + texts[0]
        if texts:
            self.report("FINDING", workflow, f"{name}: {' | '.join(texts)}; {job['html_url']}")

    def annotations(self, job):
        """The annotations of @job, all of them."""
        count = job["output"]["annotations_count"]
        if not count:
            return []
        notes = self.api.get(f"/check-runs/{job['id']}/annotations?per_page={PAGE}")
        if len(notes) < count:
            raise Unknown(f"GitHub gave {len(notes)} of {count} annotations; {job['html_url']}")
        return notes

    def pull_requests(self):
        pulls = self.api.get(f"/pulls?state=open&per_page={PAGE}")
        if not isinstance(pulls, list):
            raise Unknown("damaged answer to /pulls: not a list")
        own = [p for p in pulls if p["user"]["login"] == "dependabot[bot]"]
        for p in own:
            self.report("FINDING", "Dependabot", f"open pull request: {clean(p['title'])}; "
                        f"{PULLS}{int(p['number'])}")
        if not own:
            self.report("ok", "Dependabot", "no open pull request")


def main(argv, root=ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args(argv)
    try:
        accepted = load_accepted(os.path.join(root, "scripts", "ci-accepted.toml"))
    except (OSError, ValueError) as e:
        print(f"ci-findings: scripts/ci-accepted.toml: {e}", file=sys.stderr)
        return 2
    api = Api()
    check = Check(api, root, accepted, now or datetime.datetime.now(datetime.UTC))
    check.everything()
    findings, unknown = check.tally.get("FINDING", 0), check.tally.get("UNKNOWN", 0)
    print(f"not covered: {NOT_COVERED}")
    print(f"ci-findings: {findings} finding(s), {unknown} could not be checked "
          f"({api.requests} requests, {clean(api.left)} left this hour)")
    if findings:
        return 1
    return 3 if unknown else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
