#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of corpus.py, realdev.py's arguments, prepare_nvme.py's refusals, console.py and
scripts/real/manifest.py: no device, no format, no Wine.

usage: python3 -I scripts/corpus/test_corpus.py
"""

import contextlib
import gzip
import io
import json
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
import prepare_nvme  # noqa: E402
import realdev  # noqa: E402

sys.path.insert(0, os.path.join(corpus.HERE, "..", "winvm"))
import console  # noqa: E402

sys.path.insert(0, os.path.join(corpus.HERE, "..", "real"))
import manifest  # noqa: E402
import trees  # noqa: E402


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


class WineHeap(unittest.TestCase):
    """A run Wine warns of a damaged heap in ends as on Windows: STATUS_HEAP_CORRUPTION."""
    def answer(self, stderr, code):
        wine = corpus.Wine("bcw.exe")
        wine.cmd = [sys.executable, "-I", "-c", "import sys; sys.stderr.write(%r); sys.exit(%d)" % (stderr, code)]
        return wine(["list", corpus.IMGS], ["a.img"])

    def test_a_heap_warning_is_heap_corruption(self):
        warning = "010c:warn:heap:unsafe_block_from_ptr heap 00007FFFFE320000, block 00007FFFFF3E7FF8: invalid block type"
        self.assertEqual(self.answer(warning, 0).returncode, corpus.HEAP_CORRUPTION)

    def test_without_one_the_exit_code_is_bcw_s(self):
        self.assertEqual(self.answer("incorrect passphrase", 4).returncode, 4)

    def test_wine_is_told_to_warn(self):
        self.assertIn("WINEDEBUG=-all,warn+heap", corpus.windows("bcw.exe").cmd)


class Manifest(unittest.TestCase):
    def test_it_is_read_as_it_was_generated(self):
        for kind in ("plain", "names", "empty"):
            with tempfile.TemporaryDirectory() as d:
                _, m = corpus.trees.gen(kind, kind, d)
                self.assertEqual(corpus.trees.read_manifest(os.path.join(d, "manifest.tsv")), m)


def f(data, mtime="1.000000000"):
    """A file entry of a generated manifest."""
    return {"kind": "f", "perm": 0o644, "size": len(data), "mtime": mtime,
            "sha256": corpus.trees.hashlib.sha256(data).hexdigest(), "target": None}


class Model(unittest.TestCase):
    """trees.model: what a reader sees after the fixture ops (plan w6-snapshots section 1.3)."""
    TREE = {b"a": f(b"A"), b"b": f(b"B"), b"d": corpus.trees.dir_entry(0o755, "2.000000000"),
            b"d/new": f(b"N", "3.000000000")}

    def model(self, *ops):
        return corpus.trees.model(dict(self.TREE), [tuple(w.encode() for w in op.split()) for op in ops])

    def test_a_snapshot_copies_its_source_as_it_was(self):
        m = self.model("mkdir /snaps", "snapshot / /snaps/s ro", "rename /d/new /a", "unlink /b")
        self.assertEqual((m[b"a"], m[b"snaps/s/a"], m[b"snaps/s/b"]), (self.TREE[b"d/new"], f(b"A"), f(b"B")))
        self.assertNotIn(b"b", m)  # deleted in live, still in the snapshot
        self.assertEqual(m[b"snaps/s/lost+found"]["perm"], 0o700)
        self.assertNotIn(b"lost+found", m)

    def test_a_change_in_a_writable_snapshot_stays_there(self):
        m = self.model("mkdir /snaps", "snapshot / /snaps/s", "unlink /snaps/s/b", "rename /snaps/s/d/new /snaps/s/a")
        self.assertNotIn(b"snaps/s/b", m)  # deleted in the snapshot only
        self.assertEqual((m[b"b"], m[b"a"], m[b"snaps/s/a"]), (f(b"B"), f(b"A"), self.TREE[b"d/new"]))

    def test_a_ro_snapshot_refuses_writes(self):
        for op in ("unlink /s/a", "mkdir /s/x", "touch /s/x 644 1", "rename /s/a /s/b", "snapshot / /s/t"):
            with self.subTest(op=op), self.assertRaisesRegex(corpus.trees.ModelError, "read-only snapshot"):
                self.model("snapshot / /s ro", op)

    def test_a_snapshot_hides_the_subvolumes_nested_in_its_source(self):
        m = self.model("subvol /vol", "touch /vol/e 640 1500000000", "snapshot /vol /vol/snap ro",
                       "mkdir /snaps", "snapshot / /snaps/s")
        self.assertEqual(m[b"vol/e"]["mtime"], "1.500000000")
        self.assertEqual(m[b"vol/snap/e"], m[b"vol/e"])
        self.assertEqual((m[b"vol"]["kind"], m[b"vol/snap"]["perm"]), ("d", 0o755))
        self.assertIn(b"snaps/s/d/new", m)
        self.assertFalse([p for p in m if p.startswith(b"snaps/s/vol")], "vol is hidden in s")
        with self.assertRaisesRegex(corpus.trees.ModelError, "no such file"):
            self.model("subvol /vol", "snapshot / /s", "mkdir /s/vol/x")

    def test_what_the_fixture_refuses_the_model_refuses(self):
        for ops, why in ((("unlink /d",), "not a file or an empty directory"),
                         (("subvol /v", "unlink /v"), "not a file or an empty directory"),
                         (("mkdir /a",), "exists"),
                         (("rename /a /d",), "not a file over a file"),
                         (("subvol /v", "touch /v/f 644 1", "rename /a /v/f"), "not a file over a file"),
                         (("snapshot /d /s",), "not a subvolume's root"),
                         (("mkdir /a/x",), "not a directory"),
                         (("frob /a",), "an unknown op")):
            with self.subTest(ops=ops), self.assertRaisesRegex(corpus.trees.ModelError, why):
                self.model(*ops)

    def test_the_rows_hold_what_their_ops_promise(self):
        with tempfile.TemporaryDirectory() as d:
            _, m = corpus.generate("snapshots", d)
        self.assertEqual([p for p in m if p.endswith(b"/b") or p.startswith(b".stage")], [b"snaps/s1/base/b"])
        self.assertNotIn(b"snaps/s2/snaps/s1", m)
        self.assertNotIn(b"snaps/s3/vol", m)
        self.assertIn(b"vol/x/nested-snap/x/empty", m)
        self.assertNotIn(b"vol/x/nested-snap/x/nested-snap", m)
        self.assertNotEqual(m[b"base/sub/d"], m[b"snaps/s2/base/sub/d"])


# A reader of any image: cat prints the image, export writes it to a file.
READER = """
import os, shutil, sys
cmd, img, *rest = sys.argv[1:]
if cmd == "export":
    os.makedirs(os.path.join(rest[0], "d"))
    shutil.copy(img, os.path.join(rest[0], "d", "f"))
else:
    sys.stdout.buffer.write(open(img, "rb").read())
sys.stderr.write("read")
sys.exit(int(sys.stdin.read() or 0))
"""


class BundleFormat(unittest.TestCase):
    ROW = "v1.40-plain"
    ASKED = ((["cat", corpus.IMGS, "x"], b""), (["list", corpus.IMGS], b"4"), (["export", corpus.IMGS, corpus.OUT], b""))

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        for name, value in (("BUNDLE_ROWS", (self.ROW,)), ("REFUSALS", {"future-major": corpus.REFUSALS["future-major"]})):
            patch = mock.patch.object(corpus, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.made, self.unpacked, self.path = (os.path.join(d.name, n) for n in ("made", "unpacked", "bundle"))
        self.row = os.path.join(self.made, self.ROW)
        _, self.manifest = corpus.generate(self.ROW, self.row)
        for name in (self.ROW, "future-major"):
            with open(os.path.join(self.row, name + ".img"), "wb") as f:
                f.write(b"image \xff " + name.encode())
        self.program, answers = corpus.Program([sys.executable, "-I", "-c", READER], ":"), {}
        recorder = corpus.Recorder("native", self.program, answers)
        self.live = [self.ask(recorder, self.made, *q) for q in self.ASKED]
        corpus.write_bundle(self.path, self.made, answers)

    def ask(self, program, work, args, key):
        return program(args, corpus.images_of(self.ROW, os.path.join(work, self.ROW)), key, out=os.path.join(work, "out"))

    def bundle(self):
        return corpus.Bundle(self.path, self.unpacked)

    def test_round_trip(self):
        bundle = self.bundle()
        imgs, m = bundle.row(self.ROW)
        self.assertEqual(m, self.manifest)
        self.assertTrue(corpus.manifest_matches(self.ROW, os.path.join(self.unpacked, self.ROW)))
        for img in (*imgs, bundle.refusal("future-major")):
            self.assertEqual(corpus.file_sha(img), corpus.file_sha(os.path.join(self.row, os.path.basename(img))))

    def test_the_answers_are_the_program_s(self):
        recorded = corpus.Recorded("native", self.bundle().answers)
        cat, listing, export = (self.ask(recorded, self.unpacked, *q) for q in self.ASKED)
        self.assertEqual([listing, export], self.live[1:])
        self.assertEqual((listing.returncode, list(export.files)), (4, [b"d/f"]))
        self.assertEqual((cat.sha, cat.stdout), (self.live[0].sha, None))

    def test_a_question_that_was_not_recorded_is_an_error(self):
        for name, args, key in (("oracle", *self.ASKED[0]), ("native", ["list", "-R", corpus.IMGS], b""),
                                ("native", self.ASKED[0][0], b"key")):
            with self.assertRaisesRegex(RuntimeError, "no recorded answer"):
                self.ask(corpus.Recorded(name, self.bundle().answers), self.unpacked, args, key)

    def test_a_changed_manifest_byte_is_no_match(self):
        tsv = os.path.join(self.path, self.ROW + ".tsv")
        with open(tsv, "rb") as f:
            text = f.read()
        with open(tsv, "wb") as f:
            f.write(text.replace(b"0644", b"0645", 1))
        _, m = self.bundle().row(self.ROW)
        self.assertNotEqual(m, self.manifest)
        self.assertFalse(corpus.manifest_matches(self.ROW, os.path.join(self.unpacked, self.ROW)))

    def test_a_changed_or_cut_image_is_refused(self):
        img = os.path.join(self.path, "future-major.img.gz")
        with open(img, "rb") as f:
            packed = f.read()
        for bad in (gzip.compress(b"another image"), packed[:-9], b"no gzip"):
            with open(img, "wb") as f:
                f.write(bad)
            os.makedirs(os.path.join(self.unpacked, self.ROW), exist_ok=True)
            with self.assertRaises(corpus.STOPS):
                self.bundle().refusal("future-major")

    def check(self):
        """corpus.py check-bundle's exit code and what it printed, with the stand-in for bcw.exe."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(corpus, "windows", lambda exe: self.program):
            code = corpus.cmd_check_bundle(self.path, "bcw.exe", os.path.join(self.dir, "results.toml"))
        return code, out.getvalue()

    def test_a_missing_file_fails_the_check(self):
        for name in (self.ROW + ".img.gz", self.ROW + ".tsv"):
            os.rename(os.path.join(self.path, name), os.path.join(self.dir, name))
            code, out = self.check()
            os.rename(os.path.join(self.dir, name), os.path.join(self.path, name))
            self.assertEqual(code, 1)
            self.assertRegex(out, "FAIL: %s: FileNotFoundError.*%s" % (re.escape(self.ROW), re.escape(name)))


class BundleDamaged(unittest.TestCase):
    """The snapshots row takes its damaged copies into the bundle, and check-bundle finds them there."""

    def test_the_damaged_images_round_trip(self):
        self.assertIn("snapshots", corpus.BUNDLE_ROWS)
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(corpus, "BUNDLE_ROWS", ("snapshots",)), mock.patch.object(corpus, "REFUSALS", {}):
            made, path = os.path.join(d, "made"), os.path.join(d, "bundle")
            corpus.generate("snapshots", os.path.join(made, "snapshots"))
            for img in corpus.images_of("snapshots", os.path.join(made, "snapshots")) + \
                    [corpus.damaged_image(name, made) for name in corpus.DAMAGED]:
                with open(img, "wb") as f:
                    f.write(b"image " + os.path.basename(img).encode())
            corpus.write_bundle(path, made, {})
            bundle = corpus.Bundle(path, os.path.join(d, "unpacked"))
            bundle.row("snapshots")
            for name in corpus.DAMAGED:
                img = bundle.damaged(name)
                self.assertEqual(corpus.file_sha(img), corpus.file_sha(corpus.damaged_image(name, made)))


WITHOUT_UNIX = """
import sys
sys.modules.update(dict.fromkeys(("fcntl", "grp", "pty", "pwd", "resource", "termios", "tty")))
sys.path.insert(0, sys.argv[1])
import corpus
"""


class OnWindows(unittest.TestCase):
    def test_corpus_starts_without_the_unix_modules(self):
        subprocess.run([sys.executable, "-I", "-c", WITHOUT_UNIX, corpus.HERE], check=True)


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


class Part:
    """A partition as prepare_nvme sees one: a path, its sysfs directory, its size."""
    def __init__(self, path, sysdir, size):
        self.path, self.sys, self.size = path, sysdir, size


class PrepareNvme(unittest.TestCase):
    """What prepare_nvme.py refuses, on a made-up sysfs: it never formats here."""
    GIB = prepare_nvme.GIB

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.disk = self.make_disk("usb2/2-1/2-1:1.0/host4/target4:0:0/4:0:0:0/block/sdb", 16)
        self.parts = [self.part(self.disk, "sdb", n) for n in (1, 2, 3, 4)]

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text + "\n")

    def make_disk(self, where, major, model=prepare_nvme.MODEL + "    ", sectors=prepare_nvme.DISK_SECTORS,
                  physical=4096):
        disk = os.path.join(self.root, "sys/devices/pci0000:00", where)
        for name, text in (("device/model", model), ("size", str(sectors)),
                           ("queue/physical_block_size", str(physical)), ("queue/logical_block_size", "512")):
            self.write(os.path.join(disk, name), text)
        self.major = major
        return disk

    def part(self, disk, name, n, size=50 << 30):
        sysdir = os.path.join(disk, "%s%d" % (name, n))
        self.write(os.path.join(sysdir, "partition"), str(n))
        self.write(os.path.join(sysdir, "dev"), "%d:%d" % (self.major, n))
        os.makedirs(os.path.join(sysdir, "holders"))
        return Part("/dev/bcw-hot/nvme%d" % n, sysdir, size)

    def refused(self, parts, mounts=(), why=""):
        with self.assertRaisesRegex(prepare_nvme.Refused, why):
            prepare_nvme.check_drive(parts, set(mounts))

    def test_the_drive_is_taken(self):
        facts = prepare_nvme.check_drive(self.parts, {"8:1", "253:0"})
        self.assertEqual(facts, {"disk": "sdb", "model": prepare_nvme.MODEL, "bytes": prepare_nvme.DISK_SECTORS * 512,
                                 "physical_block": 4096, "logical_block": 512})

    def test_another_model_is_refused(self):
        sd = self.make_disk("usb2/2-3/2-3:1.0/host3/target3:0:0/3:0:0:0/block/sdc", 8, model="SD/MMC")
        self.refused([self.part(sd, "sdc", 2)], why="'SD/MMC', not the NVMe test drive")

    def test_off_usb_wrong_size_or_512_byte_blocks_are_refused(self):
        for where, kw, why in (("ata1/host0/target0:0:0/0:0:0:0/block/sda", {}, "not on USB"),
                               ("usb2/2-2/2-2:1.0/host5/t/5:0:0:0/block/sdd", {"sectors": 1000215216}, "sectors"),
                               ("usb2/2-4/2-4:1.0/host6/t/6:0:0:0/block/sde", {"physical": 512}, "no 4K test")):
            disk = self.make_disk(where, 9, **kw)
            self.refused([self.part(disk, os.path.basename(disk), 1)], why=why)

    def test_a_mounted_or_held_partition_refuses_the_disk(self):
        self.refused(self.parts[:1], mounts=["16:3"], why="sdb3 is mounted")
        os.makedirs(os.path.join(self.parts[3].sys, "holders", "dm-0"))
        self.refused(self.parts[:1], why="sdb4 is held")

    def test_two_disks_or_a_small_partition_are_refused(self):
        other = self.make_disk("usb2/2-5/2-5:1.0/host7/t/7:0:0:0/block/sdf", 17)
        self.refused(self.parts[:1] + [self.part(other, "sdf", 1)], why="on 2 disks")
        self.parts[0].size = self.GIB
        self.refused(self.parts, why="less than the 2 GiB")

    def main(self, *flags, typed="", partitions=None):
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return typed
        out = os.path.join(self.root, "out")
        it = iter([self.parts[:1], self.parts[1:3], self.parts[3:]])
        with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
            code = prepare_nvme.main([self.root, "/no/oracle", "/no/bcw", out, *flags], ask=ask,
                                     partitions=partitions or (lambda n, names: next(it)), mounts=set)
        self.assertFalse(os.path.exists(out))
        return code, o.getvalue() + e.getvalue(), asked

    def test_a_dry_run_shows_the_plan_and_asks_nothing(self):
        code, text, asked = self.main("--dry-run")
        self.assertEqual((code, asked), (0, []))
        for line in ("/dev/bcw-hot/nvme1   sdb1     50.0 GiB  -> dev-plain",
                     "/dev/bcw-hot/nvme3   sdb3     50.0 GiB  -> dev-replicas",
                     "/dev/bcw-hot/nvme4   sdb4     50.0 GiB  -> encrypted-zstd", "dry run: nothing written"):
            self.assertIn(line, text)

    def test_only_the_exact_words_go_on(self):
        self.assertEqual(prepare_nvme.CONFIRM, "ERASE nvme1 nvme2 nvme3 nvme4")
        for typed in ("", "yes", "ERASE nvme1", "erase nvme1 nvme2 nvme3 nvme4"):
            code, text, asked = self.main(typed=typed)
            self.assertEqual((code, len(asked)), (1, 1), typed)
            self.assertIn("not confirmed; nothing written", text)

    def test_a_partition_realdev_refuses_stops_it(self):
        def refuse(n, names):
            raise RuntimeError("realdev: no test partition nvme1")
        code, text, asked = self.main(typed=prepare_nvme.CONFIRM, partitions=refuse)
        self.assertEqual((code, asked), (1, []))
        self.assertIn("refused: realdev: no test partition nvme1", text)

    def test_wrong_arguments(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in ([], ["w", "o", "n"], ["w", "o", "n", "out", "x"], ["--dry-run", "--dry-run", "w", "o", "n", "out"]):
                self.assertEqual(prepare_nvme.main(args, partitions=None), 2, args)

    def test_block_size_from_show_super(self):
        with tempfile.TemporaryDirectory() as d:
            bcw = os.path.join(d, "bcw")
            for printed, size in (("4.00k", 4096), ("512", 512)):
                with open(bcw, "w") as f:
                    f.write("#!/bin/sh\nprintf 'Options:\\n  block_size:          %s\\n'\n" % printed)
                os.chmod(bcw, 0o755)
                self.assertEqual(prepare_nvme.block_size(bcw, ["a"], b""), size)


# bcw's prompt at a terminal, in brief: asked until the passphrase, refused at the end of input
FAKE_PROMPT = r"""
import sys
for line in sys.stdin:
    if line.strip() == "right":
        print("listed")
        sys.exit(0)
    print("incorrect passphrase", file=sys.stderr)
    print("Enter passphrase: ", end="", file=sys.stderr, flush=True)
sys.exit(4)
"""


class Console(unittest.TestCase):
    """scripts/winvm/console.py: the console's screen as lines, and the keys typed at its prompts."""

    def test_plain_undoes_conpty_drawing(self):
        shown = b"\x1b[?25l\x1b[2J\x1b[mf 644\x1b[3C1 x\x1b[K\r\n\x1b]0;title\x07d 755 y\r\r\n"
        self.assertEqual(console.plain(shown), [b"f 644   1 x", b"d 755 y", b""])

    def test_exit_code_is_cmd_s_last_line(self):
        self.assertEqual(console.exit_code([b"x", b"bcw-exit=4", b"Connection closed."]), 4)
        self.assertEqual(console.exit_code([b"\x1b]0;t bcw-exit=0"]), 0)
        self.assertIsNone(console.exit_code([b"bcw-exit="]))

    def test_in_order(self):
        self.assertTrue(console.in_order([b"a", b"c"], [b"x", b"a", b"b", b"c"]))
        self.assertFalse(console.in_order([b"c", b"a"], [b"a", b"b", b"c"]))
        self.assertFalse(console.in_order([b"a"], []))

    def drive(self, keys):
        cmd = [sys.executable, "-I", "-c", "print('Enter passphrase: ', end='', flush=True)\n" + FAKE_PROMPT]
        return console.drive(cmd, keys)

    def test_a_key_per_prompt(self):
        code, shown = self.drive([b"wrong\n", b"right\n"])
        self.assertEqual(code, 0)
        self.assertEqual((shown.count(console.PROMPT), shown.count(b"incorrect")), (2, 1))
        self.assertIn(b"listed", shown)

    def test_the_end_of_input(self):
        code, _ = self.drive([b"wrong\n", b"\x04"])
        self.assertEqual(code, 4)

    def test_keys_wait_for_their_text(self):
        """A (text, keys) step is typed once that text shows, not at the next passphrase prompt."""
        cmd = [sys.executable, "-I", "-c", "import sys\nprint('Echo back: ', end='', flush=True)\n"
               "print('got', sys.stdin.readline().strip())"]
        code, shown = console.drive(cmd, [(console.ECHO_BACK, b"shown\n")])
        self.assertEqual(code, 0)
        self.assertIn(b"got shown", shown)


# A bcw for manifest.py's --bcw: lists one file, one symlink and lost+found, and cats the file.
FAKE_BCW = r"""
import sys
args = [a for a in sys.argv[1:] if a not in ("--no-limit", "-R")]
if args[0] == "list":
    print("d 0755 0 1.000000000 d\\x01 x")
    print("f 0644 5 2.500000000 d\\x01 x/f\\\\g")
    print("l 0777 1 3.000000000 d\\x01 x/l -> f\\\\g")
    print("d 0700 0 4.000000000 lost+found")
elif args[0] == "cat" and args[-1] == "d\\x01\\x20x/f\\x5cg":
    sys.stdout.write("hello")
else:
    sys.exit(5)
"""


class RealManifest(unittest.TestCase):
    """scripts/real/manifest.py: the native manifest for the test on a real Windows PC."""

    def test_a_tree_s_manifest_is_the_generator_s(self):
        with tempfile.TemporaryDirectory() as d:
            tree, m = trees.gen("v1.40-plain", "plain", d)
            os.mkdir(os.path.join(tree, "lost+found"))
            got = manifest.of_tree(tree)
            self.assertEqual(got.keys(), m.keys())
            self.assertEqual(manifest.differences(m, got), [])

    def test_a_read_write_mount_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(manifest.main([d, os.path.join(d, "out.tsv")]), 2)
            self.assertIn("read-only mount", err.getvalue())
            self.assertFalse(os.path.exists(os.path.join(d, "out.tsv")))

    def test_mount_options_of_the_root(self):
        self.assertTrue({"ro", "rw"} & set(manifest.mount_options("/")))

    def test_bcw_mode_lists_hashes_and_escapes(self):
        with tempfile.TemporaryDirectory() as d:
            bcw = os.path.join(d, "bcw")
            with open(bcw, "w") as f:
                f.write("#!%s\n%s" % (sys.executable, FAKE_BCW))
            os.chmod(bcw, 0o755)
            out = os.path.join(d, "m.tsv")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(manifest.main(["--bcw", bcw, "img", out]), 0)
            m = trees.read_manifest(out)
        self.assertEqual(sorted(m), [b"d\x01 x", b"d\x01 x/f\\g", b"d\x01 x/l"])
        self.assertEqual(m[b"d\x01 x/f\\g"]["sha256"], corpus.sha(b"hello"))
        self.assertEqual((m[b"d\x01 x/l"]["target"], m[b"d\x01 x/l"]["size"]), (b"f\\g", 1))
        self.assertEqual(m[b"d\x01 x"]["size"], 0)

    def bundle(self, d, exported):
        """A bundle in @d with bcw on Linux's answers for row r's two members; @exported: what export wrote."""
        def q(args, imgs=("r-0.img", "r-1.img"), key=""):
            return json.dumps(["native", args, list(imgs), key])
        listing = "d 0755 0 1.0 d\\x01\nf 0644 5 2.5 d\\x01/\\xff\nd 0700 0 4.0 lost+found\n"
        answers = {q(["list", "-R", "{imgs}"]): {"returncode": 0, "stdout": listing, "files": {}},
                   q(["export", "{imgs}", "{out}"]): {"returncode": 0, "stdout": "", "files": exported},
                   q(["list", "-R", "{imgs}"], ("other.img",)): {"returncode": 0, "stdout": "f 0644 1 1.0 x\n"},
                   q(["list", "-R", "{imgs}"], key="pass"): {"returncode": 0, "stdout": "f 0644 1 1.0 y\n"}}
        with open(os.path.join(d, "bundle.json"), "w") as f:
            json.dump({"images": {}, "answers": answers}, f)
        return d

    def test_bundle_mode_is_bcw_on_linux_s_recorded_answers(self):
        with tempfile.TemporaryDirectory() as d:
            m = manifest.of_answers(self.bundle(d, {"d\\x01/\\xff": "aa"}), "r")
        self.assertEqual(sorted(m), [b"d\x01", b"d\x01/\xff"])
        self.assertEqual((m[b"d\x01/\xff"]["sha256"], m[b"d\x01/\xff"]["size"]), ("aa", 5))

    def test_bundle_mode_refuses_a_file_not_exported_or_a_row_not_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            self.bundle(d, {})
            with self.assertRaisesRegex(RuntimeError, "listed but not exported"):
                manifest.of_answers(d, "r")
            with self.assertRaisesRegex(RuntimeError, "no answers of bcw on Linux"):
                manifest.of_answers(d, "other")

    def test_differences(self):
        f = manifest.entry("f", 0o644, 5, "1.0", "aa")
        d = manifest.entry("d", 0o755, 4096, "1.0")
        want = {b"a": f, b"d": d, b"gone": f}
        got = {b"a": dict(f, sha256="bb"), b"d": dict(d, mtime="2.0"), b"new": f}
        diffs = manifest.differences(want, got)
        self.assertEqual(diffs, ["missing on Windows: gone", "only on Windows: new",
                                 "a: sha256 'aa', Windows 'bb'"])

    def test_compare_exits_1_on_a_difference(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.tsv"), os.path.join(d, "b.tsv")
            f = manifest.entry("f", 0o644, 5, "1.0", "aa")
            trees.write_manifest({b"x": f, b"lost+found": manifest.entry("d", 0o700, 0, "1.0")}, a)
            trees.write_manifest({b"x": f}, b)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(manifest.main(["compare", a, b]), 0)
                trees.write_manifest({b"x": dict(f, size=6)}, b)
                self.assertEqual(manifest.main(["compare", a, b]), 1)
            self.assertIn("1 differences", out.getvalue())


if __name__ == "__main__":
    unittest.main()
