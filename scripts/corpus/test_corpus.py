#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of corpus.py and of realdev.py's arguments: no device, no format, no Wine.

usage: python3 -I scripts/corpus/test_corpus.py
"""

import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import corpus  # noqa: E402
import realdev  # noqa: E402


def entry(kind="f", perm=0o644):
    return {"kind": kind, "perm": perm, "size": 1, "mtime": "1.0", "target": None}


MANIFEST = {b"d0": entry("d", 0o755), b"d0/a": entry(), b"d0/b": entry()}
LOST_FOUND = {corpus.LOST_FOUND: entry("d", 0o700)}


class ExitCodes(unittest.TestCase):
    def test_they_are_bcw_core_s(self):
        with open(os.path.join(corpus.HERE, "..", "..", "crates", "bcw-core", "src", "error.rs")) as f:
            codes = {re.sub(r"(?<!^)([A-Z])", r"_\1", name).upper(): int(code)
                     for name, code in re.findall(r"Class::(\w+) => (\d+),", f.read())}
        self.assertEqual(codes, {e.name: e.value for e in corpus.Exit})


class CompareGenerator(unittest.TestCase):
    def compare(self, listing, row="unclean"):
        t = corpus.Tally()
        return corpus.compare_generator(t, row, MANIFEST, listing), t

    def test_an_empty_unclean_listing_fails(self):
        for listing in ({}, LOST_FOUND):
            ok, t = self.compare(listing)
            self.assertIs(ok, False)
            self.assertEqual((t.checks, len(t.failures)), (2, 1))

    def test_a_part_of_the_tree_passes(self):
        ok, t = self.compare({**LOST_FOUND, b"d0": MANIFEST[b"d0"]})
        self.assertIs(ok, True)
        self.assertEqual((t.checks, t.failures), (2, []))

    def test_a_path_the_generator_did_not_make_fails(self):
        ok, t = self.compare({**MANIFEST, b"other": entry()})
        self.assertIs(ok, False)
        self.assertEqual(len(t.failures), 1)

    def test_a_wrong_mode_fails(self):
        ok, t = self.compare({**MANIFEST, b"d0/a": entry(perm=0o600)})
        self.assertIs(ok, False)
        self.assertEqual(len(t.failures), 1)

    def test_a_cleanly_written_row_must_be_whole(self):
        self.assertTrue(self.compare(MANIFEST, "v1.40-plain")[0])
        self.assertFalse(self.compare({b"d0": MANIFEST[b"d0"]}, "v1.40-plain")[0])


ORACLE = """#!/bin/sh
# stand-in for `bcachefs list -b dirents`: files appear from the call number in $0.from on
n=$(($(cat "$0.calls") + 1))
echo $n > "$0.calls"
echo 'u64s 8 type dirent 4096:1:U32_MAX len 0 ver 0  : lost+found -> 5 type dir'
[ $n -lt "$(cat "$0.from")" ] || echo 'u64s 7 type dirent 4096:2:U32_MAX len 0 ver 0  : d0 -> 6 type dir'
"""


class FormatKilled(unittest.TestCase):
    def format_killed(self, files_from, clean=0):
        """The delays slept and the oracle's calls; @files_from is the build that has files."""
        with tempfile.TemporaryDirectory() as d:
            oracle = os.path.join(d, "oracle")
            for name, text in ((oracle, ORACLE), (oracle + ".calls", "0"), (oracle + ".from", str(files_from))):
                with open(name, "w") as f:
                    f.write(text)
            os.chmod(oracle, 0o755)
            img = os.path.join(d, "x.img")
            try:
                # corpus's name only: subprocess sleeps too while it waits
                with mock.patch.object(corpus, "time") as time, \
                        mock.patch.object(corpus.superblock, "fields", return_value={"clean": clean}):
                    corpus.format_killed(["true"], oracle, [img])
            finally:
                self.delays = [c.args[0] for c in time.sleep.call_args_list]
                with open(oracle + ".calls") as f:
                    self.calls = int(f.read())

    def test_files_at_once_need_no_second_build(self):
        self.format_killed(1)
        self.assertEqual((self.delays, self.calls), ([corpus.KILL_AFTER], 1))

    def test_an_empty_image_is_built_again_with_twice_the_delay(self):
        self.format_killed(3)
        self.assertEqual(self.delays, [corpus.KILL_AFTER * f for f in (1, 2, 4)])

    def test_it_gives_up_after_the_last_retry(self):
        with self.assertRaisesRegex(RuntimeError, "before it wrote a file"):
            self.format_killed(100)
        self.assertEqual(self.calls, corpus.KILL_RETRIES + 1)

    def test_a_finished_format_is_an_error_not_a_retry(self):
        with self.assertRaisesRegex(RuntimeError, "finished before it was killed"):
            self.format_killed(1, clean=1)
        self.assertEqual((len(self.delays), self.calls), (1, 0))


STDIN = "import os, sys; sys.stdout.write('%d ' % os.fstat(0).st_mode); sys.stdout.write(sys.stdin.read())"


class RunStdin(unittest.TestCase):
    def stdin(self, **given):
        """Whether the command's stdin was a pipe, and what it read there to the end."""
        r = corpus.run([sys.executable, "-I", "-c", STDIN], timeout=60, **given)
        mode, text = r.stdout.split(b" ", 1)
        return stat.S_ISFIFO(int(mode)), text

    def test_without_a_secret_it_is_an_empty_pipe(self):
        self.assertEqual(self.stdin(), (True, b""))

    def test_a_secret_is_written_to_it(self):
        self.assertEqual(self.stdin(secret=corpus.PASSPHRASE), (True, corpus.PASSPHRASE))


class RealdevPartitions(unittest.TestCase):
    """Which partitions a run erases: the SD card's unless --on names others."""

    def setUp(self):
        real = realdev.run
        self.addCleanup(setattr, realdev, "run", real)
        self.asked = []
        realdev.run = self.refuse

    def refuse(self, cmd):
        self.asked.append(cmd[1:])
        return subprocess.CompletedProcess(cmd, 1, b"", b"refused")

    def test_the_default_is_the_sd_card(self):
        self.assertEqual(realdev.options(["dev-plain", "--full-hash"]), (True, [], ["dev-plain"]))
        for n, names in ((1, ["4"]), (2, ["2", "3"]), (3, ["2", "3", "4"])):
            self.assertRaises(RuntimeError, realdev.partitions, n, [])
            self.assertEqual(self.asked.pop(), ["path"] + names)

    def test_on_names_them(self):
        self.assertEqual(realdev.options(["--on", "nvme1,nvme2", "dev-plain"]), (False, ["nvme1", "nvme2"], ["dev-plain"]))
        self.assertRaises(RuntimeError, realdev.partitions, 1, ["nvme1", "nvme2"])
        self.assertEqual(self.asked, [["path", "nvme1"]])

    def test_too_few_never_fall_back(self):
        self.assertRaises(RuntimeError, realdev.partitions, 3, ["nvme1", "nvme2"])
        self.assertEqual(self.asked, [])

    def test_wrong_arguments(self):
        for args in (["--on"], ["--on", ""], ["--on", "nvme1,nvme1"], ["--on", "nvme1,"], ["nvme1"], ["--nvme"]):
            self.assertIsNone(realdev.options(args), args)


if __name__ == "__main__":
    unittest.main()
