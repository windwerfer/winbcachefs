#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run every Python test of the repository and write the line coverage of every Python file.

The tests are the git-tracked test_*.py files, run in one process; the measured files are all
git-tracked *.py files, so a file no test imports counts with all its lines uncovered. A line is
executable when a statement starts on it and the compiled file has code there (the measure of
coverage.py: one line per statement); sys.monitoring records the lines that ran. The
report is SonarCloud's generic coverage format (sonar.coverageReportPaths); a per-file summary goes
to stderr. Standard library only. Exit 1 when a test fails (then no report is written), 2 on a
usage or setup error.

usage: python3 -I scripts/pycover.py OUT.xml
"""

import ast
import importlib.util
import os
import subprocess
import sys
import types
import unittest
from xml.sax.saxutils import quoteattr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tracked(root):
    """The git-tracked *.py files under @root, relative and sorted."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--", "*.py"],
                         capture_output=True, check=True).stdout
    return sorted(p for p in out.decode().split("\0") if p)


def executable_lines(source, path):
    """The first lines of @source's statements that compile to code."""
    starts = {n.lineno for n in ast.walk(ast.parse(source, path)) if isinstance(n, ast.stmt)}
    lines = set()
    stack = [compile(source, path, "exec")]
    while stack:
        code = stack.pop()
        lines.update(n for _, _, n in code.co_lines() if n in starts)
        stack.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
    return lines


def measure(paths, run, tool=sys.monitoring.COVERAGE_ID):
    """Call @run() and return its result and {path: lines that ran} for the absolute @paths."""
    want = {os.path.realpath(p) for p in paths}
    real = {}
    hits = {}
    mon = sys.monitoring

    def line(code, n):
        name = code.co_filename
        if name not in real:
            real[name] = os.path.realpath(name)
        if real[name] in want:
            hits.setdefault(real[name], set()).add(n)
        return mon.DISABLE

    mon.use_tool_id(tool, "pycover")
    try:
        mon.register_callback(tool, mon.events.LINE, line)
        mon.set_events(tool, mon.events.LINE)
        result = run()
    finally:
        mon.set_events(tool, 0)
        mon.register_callback(tool, mon.events.LINE, None)
        mon.free_tool_id(tool)
    return result, hits


def report(root, rels, hits):
    """The generic coverage XML of the files @rels under @root, and [(rel, covered, total)]."""
    xml = ['<coverage version="1">']
    rows = []
    for rel in rels:
        path = os.path.realpath(os.path.join(root, rel))
        with open(path, "rb") as f:
            lines = executable_lines(f.read(), path)
        if not lines:
            continue
        ran = hits.get(path, set())
        rows.append((rel, len(lines & ran), len(lines)))
        xml.append("  <file path=%s>" % quoteattr(rel))
        xml += ['    <lineToCover lineNumber="%d" covered="%s"/>' % (n, str(n in ran).lower())
                for n in sorted(lines)]
        xml.append("  </file>")
    xml.append("</coverage>\n")
    return "\n".join(xml), rows


def summary(rows):
    """A table of @rows, most uncovered lines first, and the total."""
    out = ["%6s %6s %6s  %s" % ("lines", "missed", "cover", "file")]
    for rel, cov, tot in sorted(rows, key=lambda r: (r[1] - r[2], r[0])):
        out.append("%6d %6d %5.1f%%  %s" % (tot, tot - cov, 100 * cov / tot, rel))
    cov = sum(r[1] for r in rows)
    tot = sum(r[2] for r in rows)
    out.append("%6d %6d %5.1f%%  total" % (tot, tot - cov, 100 * cov / tot if tot else 100))
    return "\n".join(out)


def load_tests(paths):
    """A suite of the unittest cases in the test files @paths."""
    suite = unittest.TestSuite()
    names = set()
    for p in paths:
        name = os.path.splitext(os.path.basename(p))[0]
        if name in names:
            raise ValueError("two test files are named %s" % name)
        names.add(name)
        spec = importlib.util.spec_from_file_location(name, p)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
    return suite


def main(argv, root=ROOT, stream=sys.stderr, tool=sys.monitoring.COVERAGE_ID):
    if len(argv) != 1:
        print(__doc__.rsplit("\n\n", 1)[1].strip(), file=stream)
        return 2
    try:
        rels = tracked(root)
    except (OSError, subprocess.CalledProcessError) as e:
        print("pycover: cannot list the tracked files of %s: %s" % (root, e), file=stream)
        return 2
    paths = [os.path.join(root, r) for r in rels]
    tests = [p for p in paths if os.path.basename(p).startswith("test_")]
    if not tests:
        print("pycover: no test_*.py file is tracked under %s" % root, file=stream)
        return 2
    result, hits = measure(paths, lambda: unittest.TextTestRunner(stream=stream).run(
        load_tests(tests)), tool)
    if not result.wasSuccessful():
        return 1
    xml, rows = report(root, rels, hits)
    with open(argv[0], "w") as f:
        f.write(xml)
    print(summary(rows), file=stream)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
