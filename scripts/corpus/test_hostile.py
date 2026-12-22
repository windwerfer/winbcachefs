#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of corpus.py's hostile run and its command line: a stand-in bcw.exe that crashes, hangs
or refuses on chosen variants; and of the damaged subvolume rows (DAMAGED), with stand-in readers that
answer as the fixed bcw does. No Wine, no format.

usage: python3 -I scripts/corpus/test_hostile.py
"""

import contextlib
import dataclasses
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import corpus  # noqa: E402
import fakebti  # noqa: E402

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


KEEP_SHA = "50c6dc519122ee28540c3fa12b7203aa7546108e9ce254fed5611b9a4a871f46"
MANIFEST = {p: {"kind": "f", "sha256": KEEP_SHA} for p in (b"keep/k", b"snaps/s1/keep/k")}


def damaged_reply(name, args):
    """What bcw answers to @args on the DAMAGED row @name's image: stderr as the fs/ log and bcw's line."""
    for want_args, code, want in corpus.DAMAGED[name]:
        if want_args == args:
            break
    else:
        raise AssertionError("%s: %r is not asked" % (name, args))
    if code:
        line = re.sub(rb"\(\?m\)\^|\\", b"", want)
        return corpus.Answer(code, b"", b"missing subvolume 999\n" + line + b"ENOENT\n", corpus.sha(b""), {})
    if args[0] == "cat":
        return corpus.Answer(0, b"<k>", b"", MANIFEST[want]["sha256"], {})
    return corpus.Answer(0, b"d 0755 0 1.5 back\n", b"", corpus.sha(b"d 0755 0 1.5 back\n"), {})


class FakeReader:
    """A reader of DAMAGED images by their file name; @flaw(args, answer) may change its answer. OUT is
    removed first, as corpus.Program does."""
    def __init__(self, flaw=None):
        self.flaw = flaw

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        shutil.rmtree(places["out"], ignore_errors=True)
        a = damaged_reply(os.path.basename(imgs[0])[:-4], args)
        return self.flaw(args, a) if self.flaw else a


class Damaged(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def check(self, name, windows_flaw=None):
        img = os.path.join(self.dir.name, name + ".img")
        with open(img, "wb") as f:
            f.write(name.encode())
        t = corpus.Tally()
        p = corpus.Programs(None, FakeReader(), FakeReader(windows_flaw), False)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            good = corpus.check_damaged(t, name, img, p, MANIFEST)
        return good, t, out.getvalue()

    def test_every_row_passes_as_the_fixed_bcw_answers(self):
        for name, cmds in corpus.DAMAGED.items():
            good, t, out = self.check(name)
            self.assertTrue(good, t.failures)
            self.assertEqual((t.checks, t.passes), (len(cmds) + 1, len(cmds) + 1))
            self.assertEqual(out, "%-14s damaged ok\n" % name)

    def test_a_message_that_does_not_name_the_directory_fails(self):
        def unfixed(args, a):  # bcw before the fix
            return dataclasses.replace(a, stderr=a.stderr.replace(b"/keep: reading", b"reading")) if a.returncode else a
        good, t, out = self.check("dangling-subvol", unfixed)
        self.assertFalse(good)
        self.assertEqual(len(t.failures), 3, t.failures)
        self.assertTrue(t.failures[0].startswith("dangling-subvol: list /keep: exit 6 (native 6), want 6"), t.failures)
        self.assertEqual(out, "dangling-subvol damaged FAIL\n")

    def test_a_crash_a_wrong_file_or_other_stdout_fails(self):
        for flaw in (lambda args, a: dataclasses.replace(a, returncode=0xC0000005),
                     lambda args, a: dataclasses.replace(a, sha=corpus.sha(b"other")) if args[0] == "cat" else a,
                     lambda args, a: dataclasses.replace(a, stdout=a.stdout + b"x", sha=corpus.sha(a.stdout + b"x"))):
            good, t, _ = self.check("drop-subvol", flaw)
            self.assertFalse(good)

    def test_a_recorded_cat_keeps_only_its_sha(self):
        # check-bundle: the recorded native cat has no stdout (corpus.Recorder), only its sha
        for name, cmds in corpus.DAMAGED.items():
            for args, code, want in cmds:
                if args[0] == "cat" and code == 0:
                    w = damaged_reply(name, args)
                    n = dataclasses.replace(w, stdout=None)
                    self.assertTrue(corpus.damaged_wanted(args, code, want, w, n, MANIFEST), (name, args))
                    other = dataclasses.replace(n, sha=corpus.sha(b"other"))
                    self.assertFalse(corpus.damaged_wanted(args, code, want, w, other, MANIFEST), (name, args))

    def test_a_list_without_the_loop_dirent_fails(self):
        def empty(args, a):
            return dataclasses.replace(a, stdout=b"", sha=corpus.sha(b"")) if args[0] == "list" else a
        good, t, _ = self.check("subvol-loop", empty)
        self.assertFalse(good)
        self.assertEqual(len(t.failures), 1, t.failures)

    def test_a_failed_export_that_wrote_something_fails(self):
        def writes(args, a):
            if args[0] == "export":
                os.makedirs(os.path.join(self.dir.name, "dangling-subvol.img.wine.out"))
            return a
        good, t, _ = self.check("dangling-subvol", writes)
        self.assertFalse(good)
        self.assertEqual(len(t.failures), 1, t.failures)

    def test_a_read_that_changes_the_image_fails(self):
        def writes(args, a):
            with open(os.path.join(self.dir.name, "subvol-loop.img"), "ab") as f:
                f.write(b"!")
            return a
        good, t, _ = self.check("subvol-loop", writes)
        self.assertFalse(good)
        self.assertEqual(t.failures, ["subvol-loop: the image changed"])


class Variants(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.img = os.path.join(self.dir.name, "a.img")
        image(self.img)

    def test_bti_mutate_s_eight_truncations_and_24_flips_in_used_blocks(self):
        v = list(corpus.variants(self.img, "a"))
        self.assertEqual(len(v), 32)
        self.assertEqual([h for _, h in v[:8]], [("truncate", n) for n in
                                                (0, 511, 4096, 8191, 65536, 1 << 20, SIZE // 2, SIZE - 512)])
        for name, (how, bits) in v[8:]:
            self.assertEqual(how, "flip")
            self.assertIn(len(bits), (1, 4, 32))
            self.assertEqual({b // 8 // BLOCK for b in bits}, {int(name.split("block")[1])})
            self.assertIn(int(name.split("block")[1]), USED)
        self.assertEqual(v, list(corpus.variants(self.img, "a")))
        self.assertNotEqual(v, list(corpus.variants(self.img, "b")))

    def test_an_image_bti_cannot_mutate_is_an_error(self):
        with open(self.img, "wb") as f:
            f.truncate(SIZE)
        with self.assertRaisesRegex(RuntimeError, "bti mutate .* exited 1: .*nothing to flip"):
            list(corpus.variants(self.img, "a"))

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
        self.assertEqual(self.calls, [("list", 4096, b"key\n", ()), ("export", 4096, b"key\n", ()),
                                      ("subvolumes", 4096, b"key\n", ())])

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


FULL = [r for r, kind in corpus.profile_rows(corpus.FULL) if kind == "image"]
SUBSET = [r for r, kind in corpus.profile_rows(corpus.SUBSET) if kind == "image"]
REAL_RUN = subprocess.run


def no_wineserver(cmd, *args, **kw):
    """subprocess.run, but `wineserver -k` (after a hang) is not run: bti is."""
    return mock.Mock(returncode=0) if cmd[0] == "wineserver" else REAL_RUN(cmd, *args, **kw)


class CmdHostile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.work = self.dir.name
        self.exe = os.path.join(self.work, "bcw.exe")
        with open(self.exe, "wb") as f:
            f.write(b"MZ")
        writer = [r for r in FULL if "writer" in fakebti.ROWS[r][1]]
        fakebti.build(self.work, FULL, blocked=writer, manifests=False, image=image)
        self.rows = [r for r in FULL if r not in writer]
        self.results = os.path.join(self.work, "results.toml")
        self.calls = []

    def imgs(self, row):
        return [os.path.join(self.work, row, n) for n in fakebti.image_names(row, fakebti.ROWS[row][0])]

    def hostile(self, healthy=False, **kw):
        out = io.StringIO()
        with mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls, healthy)), \
                mock.patch.object(corpus.subprocess, "run", no_wineserver), contextlib.redirect_stdout(out):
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
        self.assertNotIn("compress-lz4", out)  # a writer row bti could not build is left out
        # the multi-device row: only the first member damaged, the second as built
        second = self.imgs("multi-2dev")[1]
        self.assertEqual({c[3] for c in self.calls}, {(), (second,)})
        # refused, crashed and hung: list alone; the 29 others: list, export and subvolumes
        self.assertEqual(sum(c[3] == (second,) for c in self.calls), 3 + 29 * 3)
        # a locked row's variants are read with its passphrase
        self.assertEqual({c[2] for c in self.calls}, {b"", corpus.PASSPHRASE})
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
        self.assertEqual(len(self.calls), 96)

    def test_a_new_exe_runs_every_shard_again(self):
        self.hostile(healthy=True)
        with open(self.exe, "ab") as f:
            f.write(b"!")
        self.calls.clear()
        self.assertEqual(self.hostile(healthy=True)[0], 0)
        self.assertEqual(len(self.calls), 96 * len(self.rows))

    def test_a_shard_cut_off_by_a_stop_runs_again(self):
        state = os.path.join(self.work, "s.jsonl")
        self.hostile(healthy=True, state=state)
        with open(state) as f:
            lines = f.readlines()
        with open(state, "w") as f:
            f.writelines(lines[:-1] + [lines[-1][:20]])
        self.calls.clear()
        self.hostile(healthy=True, state=state)
        self.assertEqual(len(self.calls), 96)
        self.assertEqual(corpus.load_shards(os.path.join(self.work, "none.jsonl")), {})

    def test_the_subset_runs_exactly_the_subset_rows(self):
        n = len(SUBSET)
        code, values, out = self.hostile(healthy=True, subset=True)
        self.assertEqual(code, 0)
        self.assertEqual(values, {"hostile_variants": 32 * n, "hostile_clean": 32 * n, "hostile_crash": 0,
                                  "hostile_hang": 0, "hostile_rows": n})
        with open(os.path.join(self.work, "hostile-state.jsonl")) as f:
            self.assertEqual([json.loads(line)["row"] for line in f], SUBSET)
        self.assertNotIn("v1.0-empty", out)
        self.assertEqual(len(self.calls), 96 * n)

    def test_the_subset_needs_only_its_own_images(self):
        for row in self.rows:
            if row not in SUBSET:
                for img in self.imgs(row):
                    os.remove(img)
        self.assertEqual(self.hostile(healthy=True, subset=True)[1]["hostile_rows"], len(SUBSET))
        code, out = self.missing()  # without --subset, unchanged: every row bti built is needed
        self.assertEqual(code, 1)
        self.assertIn("v1.0-empty.img missing: run check first", out)

    def test_a_missing_subset_image_stops_the_subset_before_anything_runs(self):
        os.remove(self.imgs("v1.37-empty")[0])
        code, out = self.missing(subset=True)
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
        os.remove(self.imgs("v1.40-plain")[0])
        code, out = self.missing()
        self.assertEqual(code, 1)
        self.assertIn("v1.40-plain.img missing: run check first", out)
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(self.results))

    def test_no_build_or_a_row_bti_did_not_build_stops_it(self):
        os.remove(os.path.join(self.work, corpus.INDEX))
        code, out = self.missing()
        self.assertEqual(code, 1)
        self.assertIn("hostile: no %s: run check first" % os.path.join(self.work, corpus.INDEX), out)
        fakebti.build(self.work, SUBSET, failed=("names",), manifests=False, image=image)
        code, out = self.missing(subset=True)
        self.assertEqual(code, 1)
        self.assertIn("hostile: names: bti build: failed: format exited 1: run check --subset first", out)
        self.assertEqual(self.calls, [])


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
             {"profile": corpus.SUBSET}),
            (["check", "W", "O", "N", "E", "R", "WR", "F"], "cmd_check", ("W", "O", "N", "E", "R", "WR", "F"), {}),
            (["check", "--subset", "W", "O", "N", "E", "R", "", "F"], "cmd_check", ("W", "O", "N", "E", "R", "", "F"),
             {"profile": corpus.SUBSET}),
            (["bundle", "W", "O", "N", "D", "F"], "cmd_bundle", ("W", "O", "N", "D", "F"), {}),
            (["check-bundle", "D", "E", "R"], "cmd_check_bundle", ("D", "E", "R"), {}),
            (["hostile", "W", "E", "R"], "cmd_hostile", ("W", "E", "R"), {"rerun": []}),
            (["hostile", "W", "--rerun", "names", "E", "R", "S", "--rerun", "unclean"], "cmd_hostile",
             ("W", "E", "R", "S"), {"rerun": ["names", "unclean"]}),
            (["hostile", "--subset", "W", "E", "R"], "cmd_hostile", ("W", "E", "R"),
             {"rerun": [], "subset": True}),
            (["hostile", "W", "E", "R", "S", "--rerun", "names", "--subset"], "cmd_hostile",
             ("W", "E", "R", "S"), {"rerun": ["names"], "subset": True}),
        ]
        for argv, name, args, kw in cases:
            with mock.patch.object(corpus, name, return_value=5) as cmd:
                self.assertEqual(self.main(argv), (5, ""), argv)
            cmd.assert_called_once_with(*args, **kw)

    def test_anything_else_is_the_usage(self):
        for argv in ([], ["check", "W"], ["hostile", "W", "E", "R", "--rerun", "no-such-row"], ["bundle"],
                     ["bundle", "W", "O", "N", "D"], ["gen", "names", "D"],
                     ["hostile", "--subset", "W", "E"]):
            code, out = self.main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("corpus.py check-bundle DIR EXE RESULTS", out)


if __name__ == "__main__":
    unittest.main()
