#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of corpus.py's hostile run and its command line: a stand-in bcw.exe that crashes, hangs
or refuses on chosen variants; no Wine, no format.

usage: python3 -I scripts/corpus/test_hostile.py
"""

import contextlib
import io
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import corpus  # noqa: E402

BLOCK = 4096
SIZE = 16 * BLOCK
USED = (0, 5, 9)  # the blocks with data in a test image


def image(path):
    d = bytearray(SIZE)
    for b in USED:
        d[b * BLOCK:(b + 1) * BLOCK] = bytes([b + 1]) * BLOCK
    with open(path, "wb") as f:
        f.write(d)


class FakeBcw:
    """bcw.exe by the damaged image's size: empty, refused at open; 511 bytes, a crash; 8191 bytes, a
    hang; else read. @calls: (command, size, key, the other members)."""
    def __init__(self, calls, healthy=False):
        self.calls, self.healthy = calls, healthy

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        size = os.path.getsize(imgs[0])
        self.calls.append((args[0], size, key, tuple(imgs[1:])))
        code, err = 0, b""
        if not self.healthy and size == 0:
            code, err = corpus.Exit.OPEN, b"cannot open"
        elif not self.healthy and size == 511:
            code, err = 0xC0000005, b"access violation"
        elif not self.healthy and size == 8191:
            raise subprocess.TimeoutExpired(args, timeout, stderr=b"\n".join(b"step %d" % i for i in range(10)))
        return corpus.Answer(code, b"", err, corpus.sha(b""), {})


class Variants(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.img = os.path.join(self.dir.name, "a.img")
        image(self.img)

    def test_eight_truncations_and_24_flips_in_used_blocks(self):
        v = list(corpus.variants(self.img, random.Random(1)))
        self.assertEqual(len(v), 32)
        self.assertEqual([h for _, h in v[:8]], [("truncate", n) for n in
                                                (0, 511, 4096, 8191, 65536, 1 << 20, SIZE // 2, SIZE - 512)])
        for name, (how, bits) in v[8:]:
            self.assertEqual(how, "flip")
            self.assertIn(len(bits), (1, 4, 32))
            self.assertEqual({b // 8 // BLOCK for b in bits}, {int(name.split("block")[1])})
            self.assertIn(int(name.split("block")[1]), USED)
        self.assertEqual(v, list(corpus.variants(self.img, random.Random(1))))

    def test_mutate_flips_exactly_the_bits(self):
        dst = os.path.join(self.dir.name, "v.img")
        corpus.mutate(self.img, dst, ("flip", [0, 3, 9 * BLOCK * 8 + 7]))
        with open(self.img, "rb") as f:
            a = f.read()
        with open(dst, "rb") as f:
            b = f.read()
        self.assertEqual([(i, a[i] ^ b[i]) for i in range(SIZE) if a[i] != b[i]], [(0, 0b1001), (9 * BLOCK, 0x80)])
        corpus.mutate(self.img, dst, ("truncate", 511))
        self.assertEqual(os.path.getsize(dst), 511)

    def test_tail_keeps_the_last_lines(self):
        self.assertEqual(corpus.tail(b"a\nb\nc\n", 2), "b | c")
        self.assertEqual(corpus.tail(None), "")


class HostileOne(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.calls = []
        patch = mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls))
        patch.start()
        self.addCleanup(patch.stop)

    def one(self, size):
        img = os.path.join(self.dir.name, "v.img")
        with open(img, "wb") as f:
            f.truncate(size)
        return corpus.hostile_one("bcw.exe", [img], self.dir.name, 7, b"key\n")

    def test_read_and_exported_is_clean(self):
        self.assertEqual(self.one(4096), ("clean", None))
        self.assertEqual(self.calls, [("list", 4096, b"key\n", ()), ("export", 4096, b"key\n", ())])

    def test_refused_at_open_is_clean_without_an_export(self):
        self.assertEqual(self.one(0), ("clean", None))
        self.assertEqual([c[0] for c in self.calls], ["list"])

    def test_a_crash_says_its_exit_code(self):
        self.assertEqual(self.one(511), ("crash", "list: exit 3221225477: access violation"))

    def test_a_hang_kills_wine_and_shows_the_last_lines(self):
        with mock.patch.object(corpus.subprocess, "run") as run:
            worst, what = self.one(8191)
        run.assert_called_once_with(["wineserver", "-k"], capture_output=True)
        self.assertEqual(worst, "hang")
        self.assertEqual(what, "list: no exit within 7s; last output: " + " | ".join("step %d" % i for i in range(2, 10)))


class CmdHostile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.work = self.dir.name
        self.exe = os.path.join(self.work, "bcw.exe")
        with open(self.exe, "wb") as f:
            f.write(b"MZ")
        self.rows = [r for r, s in corpus.ROWS.items() if not s["writer"]]
        for row in self.rows:
            os.makedirs(os.path.join(self.work, row))
            for img in corpus.images_of(row, os.path.join(self.work, row)):
                image(img)
        self.results = os.path.join(self.work, "results.toml")
        self.calls = []

    def hostile(self, healthy=False, **kw):
        out = io.StringIO()
        with mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls, healthy)), \
                mock.patch.object(corpus.subprocess, "run"), contextlib.redirect_stdout(out):
            code = corpus.cmd_hostile(self.work, self.exe, self.results, **kw)
        with open(self.results) as f:
            values = dict(line.split(" = ") for line in f.read().splitlines() if not line.startswith("#"))
        return code, {k: int(v) for k, v in values.items()}, out.getvalue()

    def test_every_row_its_variants_and_a_resumed_run(self):
        n = len(self.rows)
        code, values, out = self.hostile()
        self.assertEqual(code, 1)
        self.assertEqual(values, {"hostile_variants": 32 * n, "hostile_clean": 30 * n, "hostile_crash": n,
                                  "hostile_hang": n, "hostile_rows": n})
        self.assertEqual(out.count("CRASH: "), 2 * n)
        self.assertIn("CRASH: names/truncate-511 list: exit 3221225477: access violation\n", out)
        self.assertNotIn("compress-lz4", out)  # a writer row not built is left out
        # the multi-device row: only the first member damaged, the second as built
        second = corpus.images_of("multi-2dev", os.path.join(self.work, "multi-2dev"))[1]
        self.assertEqual({c[3] for c in self.calls}, {(), (second,)})
        # refused, crashed and hung: list alone; the 29 others: list and export
        self.assertEqual(sum(c[3] == (second,) for c in self.calls), 3 + 29 * 2)
        state = os.path.join(self.work, "hostile-state.jsonl")
        with open(state) as f:
            shards = [json.loads(line) for line in f]
        self.assertEqual([s["row"] for s in shards], self.rows)

        # resumed: nothing runs again, the stored shards are the answer
        self.calls.clear()
        self.assertEqual(self.hostile(healthy=True)[:2], (code, values))
        self.assertEqual(self.calls, [])

        # --rerun: that row again, its new line read last
        code, values, out = self.hostile(healthy=True, rerun=("names",))
        self.assertEqual((values["hostile_crash"], values["hostile_clean"]), (n - 1, 30 * n + 2))
        self.assertEqual(len(self.calls), 64)

    def test_a_new_exe_runs_every_shard_again(self):
        self.hostile(healthy=True)
        with open(self.exe, "ab") as f:
            f.write(b"!")
        self.calls.clear()
        self.assertEqual(self.hostile(healthy=True)[0], 0)
        self.assertEqual(len(self.calls), 64 * len(self.rows))

    def test_a_shard_cut_off_by_a_stop_runs_again(self):
        state = os.path.join(self.work, "s.jsonl")
        self.hostile(healthy=True, state=state)
        with open(state) as f:
            lines = f.readlines()
        with open(state, "w") as f:
            f.writelines(lines[:-1] + [lines[-1][:20]])
        self.calls.clear()
        self.hostile(healthy=True, state=state)
        self.assertEqual(len(self.calls), 64)
        self.assertEqual(corpus.load_shards(os.path.join(self.work, "none.jsonl")), {})

    def test_the_subset_runs_exactly_the_subset_rows(self):
        n = len(corpus.SUBSET)
        code, values, out = self.hostile(healthy=True, rows=corpus.SUBSET)
        self.assertEqual(code, 0)
        self.assertEqual(values, {"hostile_variants": 32 * n, "hostile_clean": 32 * n, "hostile_crash": 0,
                                  "hostile_hang": 0, "hostile_rows": n})
        with open(os.path.join(self.work, "hostile-state.jsonl")) as f:
            self.assertEqual([json.loads(line)["row"] for line in f], list(corpus.SUBSET))
        self.assertNotIn("v1.0-empty", out)
        self.assertEqual(len(self.calls), 64 * n)

    def test_the_subset_needs_only_its_own_images(self):
        for row in self.rows:
            if row not in corpus.SUBSET:
                for img in corpus.images_of(row, os.path.join(self.work, row)):
                    os.remove(img)
        self.assertEqual(self.hostile(healthy=True, rows=corpus.SUBSET)[1]["hostile_rows"], len(corpus.SUBSET))
        code, out = self.missing()  # without --subset, unchanged: every non-writer row is needed
        self.assertEqual(code, 1)
        self.assertIn("v1.0-empty.img missing: run check first", out)

    def test_a_missing_subset_image_stops_the_subset_before_anything_runs(self):
        os.remove(corpus.images_of("v1.37-empty", os.path.join(self.work, "v1.37-empty"))[0])
        code, out = self.missing(rows=corpus.SUBSET)
        self.assertEqual(code, 1)
        self.assertIn("v1.37-empty.img missing: run check first", out)
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(self.results))

    def missing(self, **kw):
        out = io.StringIO()
        with mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls)), contextlib.redirect_stdout(out):
            code = corpus.cmd_hostile(self.work, self.exe, self.results, **kw)
        return code, out.getvalue()

    def test_a_missing_image_stops_before_anything_runs(self):
        os.remove(corpus.images_of("v1.40-plain", os.path.join(self.work, "v1.40-plain"))[0])
        out = io.StringIO()
        with mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls)), contextlib.redirect_stdout(out):
            self.assertEqual(corpus.cmd_hostile(self.work, self.exe, self.results), 1)
        self.assertIn("v1.40-plain.img missing: run check first", out.getvalue())
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(self.results))


class Main(unittest.TestCase):
    def main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = corpus.main(argv)
        return code, out.getvalue()

    def test_each_command_gets_its_arguments(self):
        cases = [
            (["check", "W", "O", "N", "E", "R"], "cmd_check", ("W", "O", "N", "E", "R"), {}),
            (["check", "W", "O", "N", "E", "R", "WR"], "cmd_check", ("W", "O", "N", "E", "R", "WR"), {}),
            (["check", "--subset", "W", "O", "N", "E", "R"], "cmd_check", ("W", "O", "N", "E", "R"),
             {"rows": corpus.SUBSET}),
            (["check", "W", "O", "N", "E", "R", "WR", "F"], "cmd_check", ("W", "O", "N", "E", "R", "WR", "F"), {}),
            (["check", "--subset", "W", "O", "N", "E", "R", "", "F"], "cmd_check", ("W", "O", "N", "E", "R", "", "F"),
             {"rows": corpus.SUBSET}),
            (["bundle", "W", "O", "N", "D"], "cmd_bundle", ("W", "O", "N", "D"), {}),
            (["check-bundle", "D", "E", "R"], "cmd_check_bundle", ("D", "E", "R"), {}),
            (["hostile", "W", "E", "R"], "cmd_hostile", ("W", "E", "R"), {"rerun": []}),
            (["hostile", "W", "--rerun", "names", "E", "R", "S", "--rerun", "unclean"], "cmd_hostile",
             ("W", "E", "R", "S"), {"rerun": ["names", "unclean"]}),
            (["hostile", "--subset", "W", "E", "R"], "cmd_hostile", ("W", "E", "R"),
             {"rerun": [], "rows": corpus.SUBSET}),
            (["hostile", "W", "E", "R", "S", "--rerun", "names", "--subset"], "cmd_hostile",
             ("W", "E", "R", "S"), {"rerun": ["names"], "rows": corpus.SUBSET}),
        ]
        for argv, name, args, kw in cases:
            with mock.patch.object(corpus, name, return_value=5) as cmd:
                self.assertEqual(self.main(argv), (5, ""), argv)
            cmd.assert_called_once_with(*args, **kw)

    def test_anything_else_is_the_usage(self):
        for argv in ([], ["check", "W"], ["hostile", "W", "E", "R", "--rerun", "no-such-row"], ["bundle"],
                     ["hostile", "--subset", "W", "E"]):
            code, out = self.main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("corpus.py check-bundle DIR EXE RESULTS", out)

    def test_gen_writes_the_tree_and_its_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.main(["gen", "names", d]), (0, ""))
            self.assertTrue(corpus.manifest_matches("names", d))


if __name__ == "__main__":
    unittest.main()
