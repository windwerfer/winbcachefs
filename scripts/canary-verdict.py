#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The last step of every job in .github/workflows/canary.yml: fail the job if one of its stages did.

A stage is a step with an id. Most have continue-on-error, so that the later stages, the summary and
the artifact still come; this step then turns the job red, with one error annotation that names the
stages (scripts/ci-findings.py shows it). A stage that did not run counts too: it is only ever
skipped because an earlier one failed.

usage: STEPS='${{ toJSON(steps) }}' python3 -I scripts/canary-verdict.py TITLE [DETAIL]

exit codes: 0 every stage succeeded; 1 one did not; 2 wrong arguments or no stages in STEPS.
"""

import json
import os
import sys

WORDS = {"failure": "failed", "cancelled": "cancelled", "skipped": "not run"}


def error(title, text):
    """Prints @text as an error annotation; GitHub reads ":" and "," in a title as syntax."""
    for char in "%\r\n":
        title, text = (t.replace(char, f"%{ord(char):02X}") for t in (title, text))
    title = title.replace(":", "%3A").replace(",", "%2C")
    print(f"::error title={title}::{text}")


def verdict(steps):
    """What did not succeed in @steps, as "failed: a, b; not run: c"; empty when all did."""
    groups = {word: [] for word in WORDS.values()}
    for name, step in steps.items():
        outcome = step["outcome"]
        if outcome != "success":
            groups.setdefault(WORDS.get(outcome, f"ended as {outcome}"), []).append(name)
    return "; ".join(f"{word}: {', '.join(names)}" for word, names in groups.items() if names)


def main(argv):
    if len(argv) not in (1, 2):
        print(__doc__, file=sys.stderr)
        return 2
    title, detail = argv[0], "".join(argv[1:])
    try:
        steps = json.loads(os.environ.get("STEPS", ""))
        if not steps:
            raise ValueError("no stage has a result")
        bad = verdict(steps)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        error(title, f"cannot read the stages from STEPS: {e!r}")
        return 2
    if not bad:
        print(f"{title}: every stage succeeded: {', '.join(steps)}")
        return 0
    error(title, "; ".join(t for t in (bad, detail, "see the job's log and summary") if t))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
