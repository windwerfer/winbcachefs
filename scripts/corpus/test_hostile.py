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
import damage  # noqa: E402
import fakebti  # noqa: E402
from test_damage import LRU, journal_image  # noqa: E402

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
    hang; else read, but of a size in @wrong without the last file, with the exit code @code. @calls: (command, size, key, the other
    members)."""
    def __init__(self, calls, healthy=False, wrong=(), code=0):
        self.calls, self.healthy, self.wrong, self.code = calls, healthy, wrong, code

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
        files = [] if code else [b"a"] if size in self.wrong else [b"a", b"b"]
        code = code or (self.code if size in self.wrong else 0)
        if args[0] == "export":
            return corpus.Answer(code, b"", err, corpus.sha(b""), {f: corpus.sha(f) for f in files})
        text = b"".join(b"f 0644 1 1.5 %s\n" % f for f in files if args[0] == "list")
        return corpus.Answer(code, text, err, corpus.sha(text), {})


KEEP_SHA = "50c6dc519122ee28540c3fa12b7203aa7546108e9ce254fed5611b9a4a871f46"
MANIFEST = {p: {"kind": "f", "perm": 0o644, "size": 2, "mtime": "1.5", "target": None, "sha256": KEEP_SHA}
            for p in (b"keep/k", b"snaps/s1/keep/k", b"vol/x/k")}


def listing(m, now="2.5"):
    """bcw list -R of the manifest @m; @now: lost+found's time, made at open on an empty image."""
    lines = ["d 700 0 %s lost+found" % now]
    for p in sorted(m):
        e = m[p]
        line = "%s %o %d %s %s" % (e["kind"], e["perm"], e["size"], e["mtime"], corpus.esc(p))
        lines.append(line + (" -> " + corpus.esc(e["target"]) if e["kind"] == "l" else ""))
    return ("\n".join(lines) + "\n").encode()


def damaged_reply(name, args, m=None):
    """What bcw answers to @args on the DAMAGED row @name's image, whose manifest is @m: stderr as the fs/ log and
    bcw's line, and all but what is below the unreadable directory."""
    m = {p: e for p, e in (m or MANIFEST).items() if not p.startswith(corpus.UNREAD[name] + b"/")}
    for want_args, code, want in corpus.DAMAGED[name]:
        if want_args == args:
            break
    else:
        raise AssertionError("%s: %r is not asked" % (name, args))
    if code:
        line = re.sub(rb"\(\?m\)\^|\\|\(not read: \)\?", b"", want)
        out = listing(m) if args == corpus.LIST else b""
        files = {p: e["sha256"] for p, e in m.items() if e["kind"] == "f"} if args == corpus.EXPORT else {}
        a = corpus.Answer(code, out, b"missing subvolume 999\n" + line + b"ENOENT\n", corpus.sha(out), files)
        if args == corpus.EXPORT:
            files[corpus.SKIPPED] = corpus.list_of(a)
        return a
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
            return dataclasses.replace(a, stderr=a.stderr.replace(b"/keep: ", b"")) if a.returncode else a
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
            return dataclasses.replace(a, stdout=b"", sha=corpus.sha(b"")) if args[1:] == [corpus.IMGS, "/vol/x"] else a
        good, t, _ = self.check("subvol-loop", empty)
        self.assertFalse(good)
        self.assertEqual(len(t.failures), 1, t.failures)

    def test_what_can_be_read_must_be_given_and_right(self):
        def changed(what, change):
            def flaw(args, a):
                if args != what:
                    return a
                out, files = change(a.stdout, dict(a.files))
                return dataclasses.replace(a, stdout=out, sha=corpus.sha(out), files=files)
            return flaw
        k = b"f 644 2 1.5 vol/x/k\n"
        for what, change in (
                (corpus.LIST, lambda out, files: (b"", files)),  # bcw before the fix
                (corpus.LIST, lambda out, files: (out.replace(k, b""), files)),
                (corpus.LIST, lambda out, files: (out.replace(k, k.replace(b"2", b"3")), files)),
                (corpus.LIST, lambda out, files: (out + k.replace(b"x/k", b"x/new"), files)),
                (corpus.EXPORT, lambda out, files: (out, {})),
                (corpus.EXPORT, lambda out, files: (out, {**files, corpus.SKIPPED: corpus.sha(b"")})),
                (corpus.EXPORT, lambda out, files: (out, {**files, b"vol/x/k": corpus.sha(b"other")})),
                (corpus.EXPORT, lambda out, files: (out, {**files, b"vol/x/new": KEEP_SHA}))):
            flaw = changed(what, change)
            with mock.patch.object(FakeReader, "__call__", lambda self, args, imgs, *a, **kw: flaw(
                    args, damaged_reply("dangling-subvol", args))):  # both readers alike
                good, t, _ = self.check("dangling-subvol")
            self.assertFalse(good)
            self.assertEqual(len(t.failures), 1, t.failures)

    def test_what_is_below_the_unreadable_directory_may_be_given(self):
        a = damaged_reply("dangling-subvol", corpus.LIST)
        self.assertNotIn(b"keep/k", a.stdout.replace(b"snaps/s1/keep/k", b""))
        for out in (a.stdout, listing(MANIFEST), listing(MANIFEST) + b"d 755 0 1.5 keep\n"):
            a = dataclasses.replace(a, stdout=out)
            self.assertTrue(corpus.rest_given(corpus.LIST, a, b"keep", MANIFEST))

    def test_another_command_that_failed_must_write_nothing(self):
        def writes(args, a):
            if args[:1] == ["list"] and args != corpus.LIST:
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
        self.wrong, self.code = [], 0
        patch = mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls, wrong=self.wrong, code=self.code))
        patch.start()
        self.addCleanup(patch.stop)

    def image(self, size):
        img = os.path.join(self.dir.name, "v.img")
        with open(img, "wb") as f:
            f.truncate(size)
        return img

    def base(self, size=SIZE):
        return corpus.hostile_base("bcw.exe", [self.image(size)], self.dir.name, 7, b"key\n")

    def one(self, size):
        base, failure = self.base()
        self.assertIsNone(failure)
        self.calls.clear()
        return corpus.hostile_one("bcw.exe", [self.image(size)], self.dir.name, 7, b"key\n", base)

    def test_read_and_exported_is_clean(self):
        self.assertEqual(self.one(4096), ("clean", None))
        self.assertEqual(self.calls, [("list", 4096, b"key\n", ()), ("export", 4096, b"key\n", ()),
                                      ("export", 4096, b"key\n", ()), ("subvolumes", 4096, b"key\n", ())])

    def test_exit_0_with_another_answer_is_a_wrong_answer(self):
        self.wrong.append(4096)
        self.assertEqual(self.one(4096), ("wrong", "wrong answer: list -R: 1 lines missing, first b'f 0644 1 1.5 b' | "
                                                   "export: 1 files missing, first b'b' | "
                                                   "export --rescue --all: 1 files missing, first b'b'"))
        self.assertEqual([c[0] for c in self.calls], ["list", "export", "export", "subvolumes"])

    def test_less_read_with_an_error_is_clean(self):
        self.wrong.append(4096)
        self.code = corpus.Exit.TOO_BIG
        self.assertEqual(self.one(4096), ("clean", None))
        self.assertEqual([c[0] for c in self.calls], ["list", "export", "export", "subvolumes"])

    def test_a_file_missing_with_exit_6_must_be_named(self):
        self.wrong.append(4096)
        self.code = corpus.Exit.READ
        said = "exit 6: 1 files wrong or missing without a word, first b'b'"
        self.assertEqual(self.one(4096), ("wrong", "wrong answer: export: %s | export --rescue --all: %s" % (said, said)))
        with mock.patch.object(corpus, "unread_paths", lambda *a: {b"b"}):
            self.assertEqual(self.one(4096), ("clean", None))

    def test_an_undamaged_image_that_does_not_end_with_exit_0_gives_no_base(self):
        def base(code, exports=True, command=None):
            def reader(args, imgs, key=b"", timeout=600, **places):
                return corpus.Answer(code if command in (None, args[0]) else 0, b"", b"bcw: x", "", {})
            with mock.patch.object(corpus, "windows", lambda exe: reader):
                return corpus.hostile_base("bcw.exe", ["v.img"], self.dir.name, 7, b"", exports)
        for code in corpus.Exit:
            self.assertEqual(base(code), (None, ("wrong", "list -R: exit %d, want 0: bcw: x" % code)))
        self.assertIsNone(base(0)[1])
        # names Windows cannot hold: export refuses, and must
        self.assertIsNone(base(corpus.Exit.NAME, False, "export")[1])
        self.assertEqual(base(corpus.Exit.NAME, True, "export")[1], ("wrong", "export: exit 7, want 0: bcw: x"))
        self.assertEqual(base(0, False)[1], ("wrong", "export: exit 0, want 7: bcw: x"))

    def test_a_crash_after_a_wrong_answer_is_a_crash(self):
        answers = [corpus.Answer(0, b"", b"", "", {}), corpus.Answer(139, b"", b"boom", "", {})]
        base, _ = self.base()
        with mock.patch.object(corpus, "windows", lambda exe: lambda *a, **kw: answers.pop(0)):
            got = corpus.hostile_one("bcw.exe", ["v.img"], self.dir.name, 7, b"", base)
        self.assertEqual(got, ("crash", "export: exit 139: boom"))

    def test_an_undamaged_image_that_crashes_gives_no_base(self):
        self.assertEqual(self.base(511), (None, ("crash", "list -R: exit 3221225477: access violation")))

    def test_refused_at_open_is_clean_without_an_export(self):
        self.assertEqual(self.one(0), ("clean", None))
        self.assertEqual([c[0] for c in self.calls], ["list"])

    def test_a_crash_says_its_exit_code(self):
        self.assertEqual(self.one(511), ("crash", "list -R: exit 3221225477: access violation"))

    def test_a_hang_kills_wine_and_shows_the_last_lines(self):
        with mock.patch.object(corpus.subprocess, "run") as run:
            worst, what = self.one(8191)
        run.assert_called_once_with(["wineserver", "-k"], capture_output=True)
        self.assertEqual(worst, "hang")
        self.assertEqual(what, "list -R: no exit within 7s; last output: " + " | ".join("step %d" % i for i in range(2, 10)))


NOTE = b"bcw: note: the last changes before a crash or power cut were incomplete and are left out\n"


class TornWrite(unittest.TestCase):
    """The unclean row, whose newest flushed journal entry, 3, may be damaged: @self.torn is what the reader answers
    then, by default as bcw does; the undamaged image has the files a and b, the state before entry 3 only a."""
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.img = os.path.join(self.dir.name, "unclean.img")
        self.whole = journal_image([(seq, True, 1, LRU) for seq in (1, 2, 3)])
        with open(self.img, "wb") as f:
            f.write(self.whole)
        self.reference = self.variant = dict(files=(b"a",), err=NOTE)
        for patch in (mock.patch.object(corpus, "windows", lambda exe: self.read),
                      mock.patch.object(corpus, "variants", lambda img, row: [("flip-01", ("flip", [8 * self.body()]))]),
                      mock.patch.dict(corpus.SPECS, {"unclean": corpus.spec(unclean=True), "v1.40-plain": corpus.spec()})):
            patch.start()
            self.addCleanup(patch.stop)

    def body(self):
        """Where the last byte of the newest entry is."""
        return damage.entries(self.whole)[-1].end - 1

    @staticmethod
    def answer(args, files=(b"a", b"b"), err=b"", code=0, date=b"1.5", data=b""):
        if args[0] == "export":
            return corpus.Answer(code, b"", err, "", {f: corpus.sha(f + data) for f in files})
        text = b"".join(b"f 0644 1 %s %s\n" % (date, f) for f in files) if args[0] == "list" else b""
        return corpus.Answer(code, text, err, corpus.sha(text), {})

    def read(self, args, imgs, key=b"", timeout=600, **places):
        with open(imgs[0], "rb") as f:
            whole = f.read() == self.whole
        return self.answer(args, **({} if whole else self.reference if imgs[0].endswith("torn.img") else self.variant))

    def shard(self, row="unclean"):
        """How the one variant ends, and what is wrong."""
        with contextlib.redirect_stdout(io.StringIO()) as out:
            s = corpus.hostile_shard(row, [self.img], "bcw.exe", self.dir.name, 7)
        self.assertEqual((s["variants"], s["clean"] + s["wrong"]), (1, 1), s)
        self.assertEqual("flip-01                clean (torn write)\n" in out.getvalue(), s.get("torn") == 1)
        return "torn" if s.get("torn") else "clean" if s["clean"] else "wrong", " ".join(s["bad"])

    def test_the_state_before_with_the_note_is_clean(self):
        self.assertEqual(self.shard(), ("torn", ""))

    def test_the_undamaged_answer_is_plainly_clean(self):
        for err in (b"", NOTE):
            self.variant = dict(err=err)
            self.assertEqual(self.shard(), ("clean", ""))

    def test_the_state_before_without_the_note_is_wrong(self):
        self.variant = dict(files=(b"a",))
        worst, bad = self.shard()
        self.assertEqual(worst, "wrong")
        self.assertIn("unclean/flip-01 wrong answer: list -R: 1 lines missing", bad)

    def test_the_note_with_any_other_answer_is_wrong(self):
        for other in (dict(files=()), dict(files=(b"b",)), dict(files=(b"a", b"b", b"c")), dict(files=(b"a",), date=b"1.6"),
                      dict(files=(b"a",), data=b"x")):
            self.variant = dict(other, err=NOTE)
            self.assertEqual(self.shard()[0], "wrong", other)

    def test_one_command_with_another_answer_is_enough(self):
        def read(args, imgs, *a, **kw):
            self.variant = dict(files=() if args == corpus.RESCUE else (b"a",), err=NOTE)
            return self.read(args, imgs)
        with mock.patch.object(corpus, "windows", lambda exe: read):
            worst, bad = self.shard()
        self.assertEqual(worst, "wrong")
        self.assertIn("wrong answer: export --rescue --all: 2 files missing", bad)
        self.assertNotIn("list -R", bad)

    def test_a_row_without_a_journal_to_replay_has_no_state_before(self):
        self.assertEqual(self.shard("v1.40-plain")[0], "wrong")

    def test_exit_6_is_compared_with_the_undamaged_image_alone(self):
        self.variant = dict(files=(b"a",), err=NOTE, code=corpus.Exit.READ)
        worst, bad = self.shard()
        self.assertEqual(worst, "wrong")
        self.assertIn("export: exit 6: 1 files wrong or missing without a word, first b'b'", bad)

    def test_no_reference_without_exit_0_and_the_note(self):
        for change in (dict(code=corpus.Exit.READ), dict(err=b"")):
            self.reference = dict(files=(b"a",), err=NOTE) | change
            self.assertEqual(self.shard()[0], "wrong", change)

    def test_no_reference_from_a_journal_with_one_flushed_entry(self):
        self.whole = journal_image([(1, False, 0, LRU), (2, False, 0, LRU), (3, True, 1, LRU)])
        with open(self.img, "wb") as f:
            f.write(self.whole)
        self.assertEqual(self.shard()[0], "wrong")

    def test_a_crash_on_the_torn_copy_is_a_finding(self):
        self.reference = dict(code=139)
        with contextlib.redirect_stdout(io.StringIO()):
            s = corpus.hostile_shard("unclean", [self.img], "bcw.exe", self.dir.name, 7)
        self.assertEqual((s["crash"], s["wrong"], s["torn"]), (1, 1, 0))
        self.assertTrue(s["bad"][0].startswith("unclean/torn list -R: exit 139"), s["bad"])

    def test_only_results_of_the_unclean_row_are_judged_again(self):
        old = " answers rescue strict all listed"
        self.assertTrue(corpus.shard_key("v1.40-plain", [self.img], self.img).endswith(old))
        self.assertTrue(corpus.shard_key("unclean", [self.img], self.img).endswith(old + " torn"))


class Difference(unittest.TestCase):
    """What of exit 0 counts as the undamaged image's answer."""
    LINES = b"d 0700 0 12.5 lost+found\nf 0644 1 1.5 a\n"

    def differs(self, text=LINES, files=None, base_code=0):
        base = corpus.Answer(base_code, self.LINES, b"", "", {b"a": "1", b"b": "2"})
        got = corpus.Answer(0, text, b"a log line of this run", "", {b"a": "1", b"b": "2"} if files is None else files)
        return corpus.difference(got, base)

    def test_the_same_answer(self):
        self.assertIsNone(self.differs())
        # made in memory at each open: its time is the run's
        self.assertIsNone(self.differs(self.LINES.replace(b"12.5", b"99.7")))

    def test_what_differs_is_said(self):
        for text, want in ((b"f 0644 1 1.5 a\n", "1 lines missing, first b'd 0700 0 - lost+found'"),
                           (self.LINES + b"f 0644 1 1.5 c\n", "1 lines added, first b'f 0644 1 1.5 c'"),
                           (self.LINES.replace(b"1.5", b"1.6"), "1 lines missing, first b'f 0644 1 1.5 a'; "
                                                                "1 lines added, first b'f 0644 1 1.6 a'"),
                           (self.LINES * 2, "the same lines in another order or number")):
            self.assertEqual(self.differs(text), want)
        for files, want in (({b"a": "1"}, "1 files missing, first b'b'"),
                            ({b"a": "1", b"b": "2", b"c": "3"}, "1 files added, first b'c'"),
                            ({b"a": "0", b"b": "2"}, "1 files with other data, first b'a'")):
            self.assertEqual(self.differs(files=files), want)

    def test_success_where_the_undamaged_image_is_refused(self):
        self.assertEqual(self.differs(base_code=7), "exit 0, but 7 on the undamaged image")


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

    def hostile(self, healthy=False, wrong=(), reader=None, **kw):
        """@reader: what corpus.READER says of the rows; none by default, as FakeBcw exports the row `names` too."""
        out = io.StringIO()
        with mock.patch.object(corpus, "READER", reader or {}), mock.patch.object(corpus, "windows", lambda exe: FakeBcw(self.calls, healthy, wrong)), \
                mock.patch.object(corpus.subprocess, "run", no_wineserver), contextlib.redirect_stdout(out):
            code = corpus.cmd_hostile(self.work, self.exe, self.results, **kw)
        with open(self.results) as f:
            values = dict(line.split(" = ") for line in f.read().splitlines() if not line.startswith("#"))
        return code, {k: int(v) for k, v in values.items()}, out.getvalue()

    def test_every_row_its_variants_and_a_resumed_run(self):
        n = len(self.rows)
        code, values, out = self.hostile()
        self.assertEqual(code, 1)
        self.assertEqual(values, {"hostile_variants": 32 * n, "hostile_clean": 30 * n, "hostile_wrong": 0,
                                  "hostile_crash": n, "hostile_hang": n, "hostile_rows": n})
        self.assertEqual(out.count("BAD: "), 2 * n)
        self.assertIn("BAD: names/truncate-511 list -R: exit 3221225477: access violation\n", out)
        self.assertNotIn("compress-lz4", out)  # a writer row bti could not build is left out
        # the multi-device row: only the first member damaged, the second as built
        second = self.imgs("multi-2dev")[1]
        self.assertEqual({c[3] for c in self.calls}, {(), (second,)})
        # refused, crashed and hung: list alone; the 29 others and the undamaged one: list, both exports and subvolumes
        self.assertEqual(sum(c[3] == (second,) for c in self.calls), 3 + 30 * 4)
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
        self.assertEqual(len(self.calls), 132)

    def test_a_wrong_answer_is_counted_apart_and_fails_the_run(self):
        n = len(SUBSET)
        code, values, out = self.hostile(healthy=True, wrong=(BLOCK,), subset=True)
        self.assertEqual(code, 1)
        self.assertEqual((values["hostile_clean"], values["hostile_wrong"], values["hostile_crash"]), (31 * n, n, 0))
        self.assertIn("BAD: names/truncate-4096 wrong answer: list -R: 1 lines missing", out)
        self.assertIn(" %d clean, %d wrong, 0 crash, 0 hang\n" % (31 * n, n), out)

    def test_an_undamaged_image_that_cannot_be_read_fails_its_row(self):
        with mock.patch.object(corpus, "hostile_base", return_value=(None, ("crash", "list -R: exit 139: "))):
            code, values, out = self.hostile(subset=True)
        self.assertEqual(code, 1)
        self.assertEqual((values["hostile_variants"], values["hostile_crash"]), (0, len(SUBSET)))
        self.assertIn("BAD: names/undamaged list -R: exit 139: ", out)

    def test_the_export_of_names_windows_cannot_hold_must_be_refused(self):
        code, values, out = self.hostile(healthy=True, reader=corpus.READER, subset=True)
        self.assertEqual((code, values["hostile_wrong"], values["hostile_variants"]), (1, 1, 32 * (len(SUBSET) - 1)))
        self.assertIn("BAD: names/undamaged export: exit 0, want 7: ", out)

    def test_shards_judged_before_answers_were_compared_run_again(self):
        self.hostile(healthy=True, subset=True)
        state = os.path.join(self.work, "hostile-state.jsonl")
        with open(state) as f:
            old = f.read().replace(' answers rescue strict all listed"', '"')
        with open(state, "w") as f:
            f.write(old)
        self.calls.clear()
        self.hostile(healthy=True, subset=True)
        self.assertEqual(len(self.calls), 132 * len(SUBSET))

    def test_a_new_exe_runs_every_shard_again(self):
        self.hostile(healthy=True)
        with open(self.exe, "ab") as f:
            f.write(b"!")
        self.calls.clear()
        self.assertEqual(self.hostile(healthy=True)[0], 0)
        self.assertEqual(len(self.calls), 132 * len(self.rows))

    def test_a_shard_cut_off_by_a_stop_runs_again(self):
        state = os.path.join(self.work, "s.jsonl")
        self.hostile(healthy=True, state=state)
        with open(state) as f:
            lines = f.readlines()
        with open(state, "w") as f:
            f.writelines(lines[:-1] + [lines[-1][:20]])
        self.calls.clear()
        self.hostile(healthy=True, state=state)
        self.assertEqual(len(self.calls), 132)
        self.assertEqual(corpus.load_shards(os.path.join(self.work, "none.jsonl")), {})

    def test_the_subset_runs_exactly_the_subset_rows(self):
        n = len(SUBSET)
        code, values, out = self.hostile(healthy=True, subset=True)
        self.assertEqual(code, 0)
        self.assertEqual(values, {"hostile_variants": 32 * n, "hostile_clean": 32 * n, "hostile_wrong": 0,
                                  "hostile_crash": 0, "hostile_hang": 0, "hostile_rows": n})
        with open(os.path.join(self.work, "hostile-state.jsonl")) as f:
            self.assertEqual([json.loads(line)["row"] for line in f], SUBSET)
        self.assertNotIn("v1.0-empty", out)
        self.assertEqual(len(self.calls), 132 * n)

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
