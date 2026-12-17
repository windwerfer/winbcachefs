#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of pycover.py. They measure with sys.monitoring's PROFILER_ID, so they also run under
pycover itself (which uses COVERAGE_ID).

usage: python3 -I scripts/test_pycover.py
"""

import io
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import pycover  # noqa: E402

TOOL = sys.monitoring.PROFILER_ID

SAMPLE = textwrap.dedent('''\
    """Doc."""
    # a comment
    import os


    def pick(x):
        """Doc of pick."""
        if x:
            return call(1,
                        2)
        return 0


    def call(a, b):
        return a + b
    ''')
SAMPLE_LINES = {1, 3, 6, 8, 9, 11, 14, 15}


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def git_repo(files):
    d = tempfile.TemporaryDirectory()
    for rel, text in files.items():
        write(d.name, rel, text)
    subprocess.run(["git", "init", "-q", d.name], check=True)
    subprocess.run(["git", "-C", d.name, "add", "."], check=True)
    return d


def load(path, name):
    """Import @path as a fresh module @name."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ExecutableLines(unittest.TestCase):
    def test_one_line_per_statement_without_comments_or_function_docstrings(self):
        self.assertEqual(pycover.executable_lines(SAMPLE, "sample.py"), SAMPLE_LINES)

    def test_a_file_of_comments_has_none(self):
        self.assertEqual(pycover.executable_lines("# only\n\n", "c.py"), set())

    def test_a_syntax_error_is_raised(self):
        with self.assertRaises(SyntaxError):
            pycover.executable_lines("def (:\n", "bad.py")


class Measure(unittest.TestCase):
    def test_only_the_lines_that_ran_of_the_measured_files(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "sample.py", SAMPLE)
            other = write(d, "other.py", "X = 1\n")

            def run():
                load(other, "pycover_other")
                return load(path, "pycover_sample").pick(0)

            result, hits = pycover.measure([path], run, TOOL)
        self.assertEqual(result, 0)
        self.assertEqual(hits, {os.path.realpath(path): {1, 3, 6, 8, 11, 14}})

    def test_the_tool_is_free_again_after_an_exception(self):
        def run():
            raise KeyError("boom")
        with self.assertRaises(KeyError):
            pycover.measure([], run, TOOL)
        self.assertIsNone(sys.monitoring.get_tool(TOOL))


class Report(unittest.TestCase):
    def test_the_xml_and_the_rows(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "a&b/sample.py", SAMPLE)
            write(d, "empty.py", "# nothing\n")
            xml, rows = pycover.report(d, ["a&b/sample.py", "empty.py"],
                                       {os.path.realpath(path): {1, 3, 6, 14, 99}})
        self.assertEqual(rows, [("a&b/sample.py", 4, 8)])
        self.assertTrue(xml.startswith('<coverage version="1">\n  <file path="a&amp;b/sample.py">\n'))
        self.assertIn('<lineToCover lineNumber="3" covered="true"/>', xml)
        self.assertIn('<lineToCover lineNumber="9" covered="false"/>', xml)
        self.assertNotIn('lineNumber="99"', xml)
        self.assertNotIn("empty.py", xml)
        self.assertTrue(xml.endswith("</coverage>\n"))

    def test_the_summary_puts_the_most_missed_first(self):
        text = pycover.summary([("a.py", 9, 10), ("b.py", 0, 4), ("c.py", 4, 4)]).splitlines()
        self.assertEqual([line.split()[-1] for line in text], ["file", "b.py", "a.py", "c.py", "total"])
        self.assertEqual(text[-1].split()[:3], ["18", "5", "72.2%"])
        self.assertEqual(pycover.summary([]).splitlines()[-1].split()[:3], ["0", "0", "100.0%"])


PASSING = textwrap.dedent('''\
    import os, sys, unittest
    sys.path.insert(0, os.path.dirname(__file__))
    import lib_pycover_t


    class T(unittest.TestCase):
        def test_it(self):
            self.assertEqual(lib_pycover_t.pick(1), 3)
    ''')


class Main(unittest.TestCase):
    def run_main(self, argv, root):
        stream = io.StringIO()
        code = pycover.main(argv, root, stream, TOOL)
        for name in ("lib_pycover_t", "test_pycover_t"):
            sys.modules.pop(name, None)
        return code, stream.getvalue()

    def test_a_passing_suite_writes_the_report(self):
        files = {"pkg/lib_pycover_t.py": SAMPLE, "pkg/test_pycover_t.py": PASSING}
        with git_repo(files) as d:
            out = os.path.join(d, "out.xml")
            code, err = self.run_main([out], d)
            with open(out) as f:
                xml = f.read()
        self.assertEqual(code, 0, err)
        self.assertIn('<file path="pkg/lib_pycover_t.py">', xml)
        self.assertIn('<lineToCover lineNumber="9" covered="true"/>', xml)
        self.assertIn('<lineToCover lineNumber="11" covered="false"/>', xml)
        self.assertRegex(err, r"\n +8 +1 +87\.5%  pkg/lib_pycover_t\.py\n")

    def test_a_failing_test_writes_nothing(self):
        files = {"pkg/lib_pycover_t.py": SAMPLE,
                 "pkg/test_pycover_t.py": PASSING.replace("pick(1), 3", "pick(1), 4")}
        with git_repo(files) as d:
            out = os.path.join(d, "out.xml")
            code, err = self.run_main([out], d)
            self.assertFalse(os.path.exists(out))
        self.assertEqual(code, 1)
        self.assertIn("FAILED", err)

    def test_no_test_file_is_an_error(self):
        with git_repo({"lib_pycover_t.py": SAMPLE}) as d:
            code, err = self.run_main([os.path.join(d, "out.xml")], d)
        self.assertEqual((code, err.split(":")[0]), (2, "pycover"))
        self.assertIn("no test_*.py", err)

    def test_outside_a_git_checkout_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            code, err = self.run_main([os.path.join(d, "out.xml")], os.path.join(d, "none"))
        self.assertEqual(code, 2)
        self.assertIn("cannot list the tracked files", err)

    def test_the_usage(self):
        self.assertEqual(self.run_main([], "."), (2, "usage: python3 -I scripts/pycover.py OUT.xml\n"))

    def test_two_test_files_of_one_name_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [write(d, "a/test_same.py", ""), write(d, "b/test_same.py", "")]
            with self.assertRaisesRegex(ValueError, "two test files are named test_same"):
                pycover.load_tests(paths)
            sys.modules.pop("test_same", None)

    def test_the_repository_lists_this_file(self):
        self.assertIn("scripts/test_pycover.py", pycover.tracked(pycover.ROOT))


if __name__ == "__main__":
    unittest.main()
