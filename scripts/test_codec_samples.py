#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Tests of scripts/codec-samples.py, on samples made here: another version of a library may make other bytes than the
committed ones.

usage: scripts/test_codec_samples.py"""

import contextlib
import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("codec_samples", Path(__file__).with_name("codec-samples.py"))
samples = importlib.util.module_from_spec(spec)
spec.loader.exec_module(samples)


class CodecSamples(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.addCleanup(setattr, samples, "TESTDATA", samples.TESTDATA)
        samples.TESTDATA = Path(scratch.name)
        for name in ("lz4", "zstd"):
            if not samples.ctypes.util.find_library(name):
                self.skipTest(f"lib{name} is not installed")
        self.assertEqual(self.run_main("write", scratch.name)[0], 0)

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = samples.main(list(args))
        return code, out.getvalue()

    def test_what_was_written_is_the_same_and_unpacks_to_the_plain_text(self):
        self.assertEqual(self.run_main("check")[0], 0)
        code, out = self.run_main("show")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("4096 bytes, as plain() makes them"), 3)
        self.assertIn("\nbcachefs-windows bcachefs-windows ", out)

    def test_another_byte_is_noticed(self):
        path = samples.TESTDATA / "seeded.lz4"
        data = bytearray(path.read_bytes())
        data[5] ^= 1
        path.write_bytes(data)
        code, out = self.run_main("check")
        self.assertEqual(code, 1)
        self.assertIn("seeded.lz4: OTHER bytes", out)
        self.assertIn("seeded.lz4: 4096 bytes, NOT as plain()", self.run_main("show")[1])

    def test_the_plain_content_never_changes(self):
        self.assertEqual(hashlib.sha256(samples.plain()).hexdigest(), "40b6d3343ecab91a372c82f94f9bfe41f6bea264a6a63db885a8836b2ec75102")

    def test_wrong_arguments_print_the_usage(self):
        self.assertEqual(self.run_main()[0], 2)


if __name__ == "__main__":
    unittest.main()
