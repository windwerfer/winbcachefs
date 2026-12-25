#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of corpus.py's checks (check_images and what it calls, the locked and console checks,
cmd_check): stand-in readers that answer from the generated trees' manifests as correct ones would,
and one flaw at a time that the checks must count and name. No Wine, no oracle, no format.

usage: python3 -I scripts/corpus/test_checks.py
"""

import contextlib
import io
import os
import re
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import corpus  # noqa: E402
import damage  # noqa: E402
import fakebti  # noqa: E402
from test_damage import btree_image  # noqa: E402
from test_hostile import damaged_reply, listing  # noqa: E402
from corpus import PASSPHRASE, SPECS, Answer, Exit, esc, unesc  # noqa: E402

ROWS = ("v1.40-plain", "compress-zstd", "names", "v1.37-empty", "casefold", "multi-2dev", "encrypted")
GOOD = {"images": 7, "list_match": 7, "hash_match": 7, "show_super_match": 7, "refused_correctly": 1,
        "compressed_rows_verified": 1, "blocked_rows": 0, "images_unchanged": 7, "old_version_rows": 1,
        "unclean_rows": 0, "casefold_rows": 1, "big_dir_rows": 0, "multi_device_rows": 1, "encrypted_rows": 1,
        "snapshot_rows": 0, "damaged_subvol": 0, "refused_future": 4, "future_compatible_read": 1,
        "refused_damaged": 2, "output_limited": 1}


def snapshot_failures(t):
    """@t's failures but the output limit's, whose row (v1.40-plain) the snapshot tests do not build."""
    return [f for f in t.failures if not f.startswith("output limit: ")]


def answer(code, out=b"", err=b"", files=None, sha=None):
    return Answer(code, out, err, sha or corpus.sha(out), files or {})


class World:
    """The images `bti build` left in @work (fakebti.build): each program answers as bcw or the oracle
    would; @flaw(who, args, imgs, answer) may change an answer."""
    def __init__(self, work):
        self.work, self.images, self.flaw = work, {}, None

    def build(self, rows, **kw):
        self.images = fakebti.build(self.work, rows, **kw)
        return corpus.Built(self.work, list(rows))

    def programs(self, console=False):
        return corpus.Programs(*(Prog(self, who) for who in ("oracle", "native", "windows")), console)

    def answer(self, who, args, imgs, key, places):
        a = self.reply(who, args, imgs, key, places)
        return self.flaw(who, args, imgs, a) if self.flaw else a

    def reply(self, who, args, imgs, key, places):
        what = self.images[imgs[0]]
        if what in corpus.REFUSALS:
            code, msg, _ = corpus.REFUSALS[what]
            return answer(code, b"" if code else b"read", msg.replace(b"\\", b""))
        if what in corpus.DAMAGED:
            base = os.path.join(self.work, corpus.DAMAGED_BASE, "manifest.tsv")
            return damaged_reply(what, args, corpus.read_manifest(base))
        row, m = what, corpus.read_manifest(os.path.join(self.work, what, "manifest.tsv"))
        if "--max-output" in args:
            return answer(Exit.TOO_BIG, err=b"over the output limit")
        if SPECS[row]["locked"]:
            refused = self.locked(args, key, places)
            if refused:
                return refused
        if args[0] == "subvolumes":
            return answer(0, corpus.subvolumes_golden(row))
        if args[0] == "show-super":
            return self.show_super(who, imgs)
        if who == "oracle":
            return answer(0)
        if args[:2] == ["list", "-R"]:
            return answer(0, listing(m, "1.5" if who == "windows" and SPECS[row]["empty"] else "2.5"))
        if args[0] == "export":
            if not SPECS[row]["export"]:
                return answer(Exit.NAME, err=b"a name Windows cannot hold")
            return answer(0, files={p: e["sha256"] for p, e in m.items() if e["kind"] == "f"})
        return self.cat(row, m, unesc(args[2]))

    @staticmethod
    def locked(args, key, places):
        if "--passphrase-file" in args:
            with open(places[args[args.index("--passphrase-file") + 1].strip("{}")], "rb") as f:
                return None if f.read() == PASSPHRASE else answer(Exit.OPEN, err=b"incorrect passphrase")
        if key == PASSPHRASE:
            return None
        return answer(Exit.OPEN, err=b"no_encryption_key" if not key else b"ENOKEY_passphrase_rejected")

    def show_super(self, who, imgs):
        lines = []
        for img in imgs:
            mine = ["Field %02d: %s" % (i, os.path.basename(img)) for i in range(corpus.MIN_SUPER_LINES)]
            lines += mine + (["Device 0:", "  Label: none"] if who == "oracle" else [])
        if who == "oracle":
            lines = ["WARNING: the host kernel has no CONFIG_RUST"] + lines
        return answer(0, ("\n".join(lines) + "\n").encode())

    @staticmethod
    def cat(row, m, path):
        if SPECS[row]["aliases"]:
            path = {p.decode().casefold(): p for p in m}.get(path.decode().casefold(), path)
        e = m.get(path)
        if not e or e["kind"] != "f":
            return answer(Exit.NOT_FOUND, err=b"no such file")
        return answer(0, b"<file>", sha=e["sha256"])


class Prog:
    def __init__(self, world, who):
        self.world, self.who = world, who

    def __call__(self, args, imgs, key=b"", timeout=600, **places):
        return self.world.answer(self.who, args, imgs, key, places)


class CheckImages(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.world = World(self.dir.name)

    def run_checks(self, rows=ROWS, blocked_ok=True, **kw):
        t = corpus.Tally()
        built = self.world.build(rows, **kw)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            counts = corpus.check_images(t, built, self.world.programs(), self.dir.name, blocked_ok)
        return t, counts, out.getvalue()

    def assert_counts(self, counts, **changed):
        want = dict(GOOD, **changed)
        self.assertEqual({k: v for k, v in counts.items() if k not in ("checks", "passes")}, want)

    def test_correct_readers_pass_every_check(self):
        t, counts, out = self.run_checks()
        self.assertEqual(t.failures, [])
        self.assert_counts(counts)
        self.assertEqual((counts["checks"], counts["passes"]), (t.checks, t.checks))
        self.assertIn("names          list ok  data ok  show-super ok  unchanged ok  export refused ok\n", out)
        self.assertIn("output-limit   ok\n", out)
        self.assertIn("scrypt-huge    refused ok\n", out)

    def test_bti_s_self_checks_are_checks(self):
        t, counts, _ = self.run_checks(rows=("compress-zstd",))
        bare, _, _ = self.run_checks(rows=("compress-zstd",), checks={"compress-zstd": {}})
        self.assertEqual(t.checks, bare.checks + 1)
        self.assertEqual(counts["compressed_rows_verified"], 1)

    def test_the_snapshot_rows_pass_with_their_self_checks(self):
        t, counts, out = self.run_checks(rows=("snapshots", "snapshots-deep"))
        self.assertEqual(snapshot_failures(t), [])
        self.assertEqual((counts["images"], counts["snapshot_rows"], counts["list_match"]), (2, 2, 2))
        self.assertIn("snapshots      list ok  data ok  show-super ok  unchanged ok\n", out)
        self.assertEqual(counts["damaged_subvol"], len(corpus.DAMAGED))
        self.assertIn("dangling-subvol damaged ok\n", out)

    def test_no_damaged_rows_without_the_snapshots_row(self):
        _, counts, out = self.run_checks(rows=("snapshots-deep",))
        self.assertEqual(counts["damaged_subvol"], 0)
        self.assertNotIn("damaged", out)

    def test_a_failed_self_check_fails_the_row(self):
        checks = dict(fakebti.ROWS["snapshots"][3], **{"fsck -n": False})
        t, counts, _ = self.run_checks(rows=("snapshots",), checks={"snapshots": checks})
        self.assertEqual(counts["snapshot_rows"], 0)
        self.assertEqual(snapshot_failures(t), ["snapshots: bti's self-check fsck -n: False"])

    def test_too_few_dirent_nodes_fail_the_big_dir_row(self):
        for got, rows in ((3, 1), (1, 0)):
            checks = {"big-dir": {"dirent btree nodes": {"min": 2, "got": got}}}
            t, counts, _ = self.run_checks(rows=("big-dir",), checks=checks)
            self.assertEqual(counts["big_dir_rows"], rows)
            self.assertEqual(snapshot_failures(t), [] if rows else [
                "big-dir: bti's self-check dirent btree nodes: {'got': 1, 'min': 2}"])

    def test_an_image_built_without_self_checks_fails(self):
        t, counts, _ = self.run_checks(rows=("v1.40-plain",), checks={"v1.40-plain": None})
        self.assertEqual(t.failures, ["v1.40-plain: no self-checks in index.json (built with --no-self-check)"])

    def test_a_snapshot_row_unlike_its_subvolumes_golden_fails(self):
        def flaw(who, args, imgs, a):
            return answer(0, a.stdout.replace(b"/snaps/s1", b"/snaps/s9")) if who == "windows" and \
                args[0] == "subvolumes" else a
        self.world.flaw = flaw
        t, counts, _ = self.run_checks(rows=("snapshots",))
        self.assertEqual(counts["snapshot_rows"], 0)
        self.assertEqual(len(snapshot_failures(t)), 1, t.failures)
        self.assertTrue(snapshot_failures(t)[0].startswith(
            "snapshots: bcw subvolumes: exit 0 (native 0), not expect/snapshots.subvolumes: "), t.failures)

    def flawed(self, flaw, **changed):
        self.world.flaw = flaw
        t, counts, _ = self.run_checks()
        self.assert_counts(counts, **changed)
        self.assertEqual(counts["passes"], t.checks - len(t.failures))
        return t.failures

    def test_a_wrongly_exported_file(self):
        def flaw(who, args, imgs, a):
            if who == "windows" and args[0] == "export" and a.files:
                a.files[b"files/size-1.bin"] = "0" * 64
            return a
        failures = self.flawed(flaw, hash_match=4, multi_device_rows=0, encrypted_rows=0)
        self.assertEqual(len(failures), 3)
        self.assertTrue(all(re.match(r"(v1\.40-plain|multi-2dev|encrypted): b'files/size-1.bin' exported 0+, "
                                     r"generator [0-9a-f]{64}$", f) for f in failures), failures)

    def test_a_listing_unlike_linux_s(self):
        def flaw(who, args, imgs, a):
            if who == "windows" and args[:2] == ["list", "-R"] and self.world.images[imgs[0]] == "casefold":
                a.stdout += b"f 644 1 1.0 extra\n"
            return a
        failures = self.flawed(flaw, list_match=6, casefold_rows=0)
        self.assertEqual(failures[:2], ["casefold: the listing differs from the native one",
                                        "casefold: paths differ from the generator: missing [], extra [b'extra']"])

    def test_a_read_that_writes_the_image(self):
        def flaw(who, args, imgs, a):
            if who == "native" and args[:2] == ["list", "-R"] and self.world.images[imgs[0]] == "compress-zstd":
                with open(imgs[0], "ab") as f:
                    f.write(b"!")
            return a
        failures = self.flawed(flaw, images_unchanged=6)
        self.assertEqual(failures, ["compress-zstd: the reads changed the image"])

    def test_a_refusal_that_reads(self):
        def flaw(who, args, imgs, a):
            if who == "windows" and os.path.basename(imgs[0]) == "future-major.img":
                return answer(0, b"read")
            return a
        failures = self.flawed(flaw, refused_future=3)
        self.assertEqual(len(failures), 3)
        self.assertTrue(failures[0].startswith("future-major: list: exit 0 (native 4), want 4"), failures[0])

    def test_a_list_unlike_the_native_one_is_named(self):
        def flaw(who, args, imgs, a):
            if who == "windows" and args == corpus.EXPORT and os.path.basename(imgs[0]) == "drop-subvol.img":
                a.files[corpus.SKIPPED] = "another"
            return a
        self.world.flaw = flaw
        t, counts, _ = self.run_checks(rows=("snapshots",))
        self.assertEqual(counts["damaged_subvol"], len(corpus.DAMAGED) - 1)
        failure, = (f for f in t.failures if f.startswith("drop-subvol"))
        self.assertIn("drop-subvol: export: exit 6 (native 6), want 6; files unlike native's: [b'bcw-skipped.txt']; ", failure)

    def test_the_passphrase_in_an_answer(self):
        def flaw(who, args, imgs, a):
            if who == "native" and a.returncode == Exit.OPEN:
                a.stderr += b" (you typed " + PASSPHRASE + b")"
            return a
        self.assertEqual(self.flawed(flaw, encrypted_rows=0), ["encrypted: the passphrase was printed"])

    def test_a_row_bti_could_not_build_fails_alone(self):
        t, counts, _ = self.run_checks(failed=("names",))
        self.assert_counts(counts, images=6, list_match=6, hash_match=6, show_super_match=6, images_unchanged=6,
                           refused_correctly=0)
        self.assertEqual(t.failures, ["names: RuntimeError: bti build: failed: format exited 1"])

    def test_a_blocked_row_is_counted_or_with_blocked_ok_false_fails(self):
        rows = ("v1.40-plain", "compress-lz4")
        t, counts, _ = self.run_checks(rows=rows, blocked=("compress-lz4",))
        self.assertEqual((counts["images"], counts["blocked_rows"], t.failures), (1, 1, []))
        t, counts, _ = self.run_checks(rows=rows, blocked=("compress-lz4",), blocked_ok=False)
        self.assertEqual(t.failures, ["compress-lz4: BLOCKED: needs writer (--writer-bin)"])

    def test_a_manifest_unlike_the_committed_one_fails(self):
        t, _, _ = self.run_checks(rows=("names",), manifests=False)
        self.assertIn("names: the manifest differs from bcachefs-test-images' manifests/names", t.failures)

    def test_no_output_limit_check_without_the_plain_row(self):
        t, counts, _ = self.run_checks(rows=("names",))
        self.assertEqual(counts["output_limited"], 0)
        self.assertIn("output limit: %s was not built" % os.path.join(self.dir.name, "v1.40-plain", "v1.40-plain.img"),
                      t.failures)

    def test_where_the_images_are(self):
        built = self.world.build(("v1.40-plain", "multi-2dev"))
        with self.assertRaisesRegex(RuntimeError, "not in index.json"):
            built.entry("names")
        self.assertEqual(built.changed("future-major"), os.path.join(self.dir.name, "future-major", "future-major.img"))
        self.assertEqual(built.row("multi-2dev")[0], [os.path.join(self.dir.name, "multi-2dev", "multi-2dev-%d.img" % i)
                                                      for i in (0, 1)])
        self.assertEqual(built.rows, ["v1.40-plain", "multi-2dev"])

    def test_report_prints_the_first_failures(self):
        t = corpus.Tally()
        t.check(True, "fine")
        t.check(False, "broken")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(corpus.report(t, {"images": 3}), 1)
        self.assertEqual(out.getvalue(), "images 3, checks 2, passes 1\nFAIL: broken\n")


class CmdCheck(unittest.TestCase):
    def test_bti_builds_the_profile_and_a_blocked_row_is_reported(self):
        rows, calls = ("v1.40-plain", "compress-lz4"), []
        with tempfile.TemporaryDirectory() as work:
            world = World(work)
            results = os.path.join(work, "results.toml")

            def build_images(*args, **kw):
                calls.append((args, kw))
                world.images = fakebti.build(work, rows, blocked=("compress-lz4",))
            with mock.patch.object(corpus, "build_images", build_images), \
                    mock.patch.object(corpus, "profile_rows", lambda p: [(r, "image") for r in rows]), \
                    mock.patch.object(corpus, "programs", lambda *a: world.programs()), \
                    mock.patch.object(corpus, "check_parts", lambda *a, **kw: True), \
                    mock.patch.object(corpus, "check_counts", lambda *a, **kw: True), \
                    mock.patch.object(corpus, "check_repaired", lambda *a, **kw: True), \
                    mock.patch.object(corpus, "check_unchecked", lambda *a: True), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code = corpus.cmd_check(work, "oracle", "native", "bcw.exe", results, "", "fixture",
                                        profile=corpus.SUBSET)
            with open(results) as f:
                text = f.read()
        self.assertEqual(code, 0)
        self.assertEqual(calls, [((work, corpus.SUBSET, "oracle", "", "fixture"), {"rows": list(corpus.DAMAGED)})])
        self.assertIn("compress-lz4   BLOCKED: needs writer (--writer-bin)", out.getvalue())
        self.assertIn("\nblocked_rows = 1\n", text)
        self.assertIn("\nimages = 1\n", text)
        self.assertTrue(text.startswith("# Written by scripts/corpus/corpus.py; do not edit."))


def damaged_line(what):
    return (b"bcw: the image is damaged: files may be missing or wrong. What was read is still there.\n"
            b"bcw: Keep the original image unchanged; to repair it, run it. (Damaged: " + what + b")\n")


class Lost(unittest.TestCase):
    """The copies of an image with one btree damaged (corpus.LOST)."""
    WHOLE = b"f 0644 1 1.5 a\nf 0644 1 1.5 b\n"
    PART = WHOLE.splitlines(True)[0]

    def wanted(self, what, code, text, said=True, want=Exit.READ):
        line = damaged_line(b"btrees: dirents") if said else b""
        return corpus.lost_wanted(answer(code, text, err=b"log\n" + line), answer(0, self.WHOLE), "dirents", what, want,
                                  [b"s2", b"s2/d/s3"])

    def test_the_answer_wanted(self):
        self.assertTrue(self.wanted(corpus.CHECKSUM, 6, self.WHOLE))
        self.assertFalse(self.wanted(corpus.CHECKSUM, 6, self.PART), "nothing was lost")
        self.assertTrue(self.wanted(corpus.KEY, 6, self.PART))
        self.assertFalse(self.wanted(corpus.KEY, 6, b""), "what could be read is not given")
        self.assertFalse(self.wanted(corpus.KEY, 6, b"f 0644 1 1.5 c\n"), "made up")
        self.assertFalse(self.wanted(corpus.KEY, 6, self.WHOLE), "nothing was lost")
        unread = answer(6, self.WHOLE, err=not_read(b"c") + damaged_line(b"btrees: dirents"))
        self.assertTrue(corpus.lost_wanted(unread, answer(0, self.WHOLE), "dirents", corpus.KEY, 6))
        self.assertTrue(self.wanted(corpus.KEY, 6, b"f 0644 1 1.5 s2/a\n"), "deleted in the snapshot s2")
        self.assertTrue(self.wanted(corpus.KEY, 6, b"f 0644 1 1.5 s2/d/s3/a\n"), "in one inside another")
        self.assertFalse(self.wanted(corpus.KEY, 6, b"f 0644 2 1.5 s2/a\n"), "another file")
        for moved in (b"x/a", b"s2/x/a", b"s2/d/a", b"s2x/a"):
            self.assertFalse(self.wanted(corpus.KEY, 6, b"f 0644 1 1.5 %s\n" % moved), "in a wrong directory")
        self.assertFalse(self.wanted(corpus.KEY, 0, self.PART, said=False), "bcw before the fix")
        self.assertFalse(self.wanted(corpus.KEY, 6, self.PART, said=False), "the damage not said")
        self.assertTrue(self.wanted(corpus.CHECKSUM, 0, self.WHOLE, said=False, want=0))
        self.assertFalse(self.wanted(corpus.CHECKSUM, 6, self.WHOLE, want=0))
        self.assertTrue(self.wanted(corpus.ROOT, 6, b""))
        self.assertFalse(self.wanted(corpus.ROOT, 6, self.WHOLE), "the root was not lost")

    def test_a_subvolume_whose_parent_is_in_an_older_state(self):
        whole = b"1 - 0 0 /\n4 - 0 1 /vol\n5 ro,snapshot 4 4 /vol/x/nested-snap\n"
        note = b"(ENOENT_bkey_type_mismatch at btree/iter.rs:329: disconnected at 2147483662.4294967290)"
        rest = whole[:whole.index(b"5 ")]

        def wanted(text, btree="subvolumes", code=6, said=True):
            err = damaged_line(b"btrees: " + btree.encode()) if said else b""
            return corpus.lost_wanted(answer(code, text, err=err), answer(0, whole), btree, corpus.KEY, 6, [b"vol"])
        # `bcw`'s answer for 2 of 128 builds: the node's last set held the newest keys of subvolumes 1 and 4 alone
        self.assertTrue(wanted(rest + b"5 ro,snapshot 4 4 " + note + b"\n"))
        self.assertTrue(wanted(rest + b"5 ro,snapshot 4 4 " + note + b"/x/nested-snap\n"), "the names below")
        for line in (b"5 ro,snapshot 4 4 " + note + b"/y/nested-snap", b"5 ro,snapshot 4 4 " + note + b"/snap",
                     b"5 ro,snapshot 4 4 " + note + b"nested-snap", b"5 snapshot 4 4 " + note, b"5 ro,snapshot 1 4 " + note,
                     b"7 ro,snapshot 4 4 " + note, b"5 ro,snapshot 4 4 ", b"5 ro,snapshot 4 4 /vol/x",
                     b"5 ro,snapshot 4 4 (loop at 1:2)", b"5 ro,snapshot 4 4 " + note + b" /vol/x/nested-snap"):
            self.assertFalse(wanted(rest + line + b"\n"), line)
        cut = rest + b"5 ro,snapshot 4 4 " + note + b"\n"
        self.assertFalse(wanted(cut, code=0, said=False), "a silent loss")
        self.assertFalse(wanted(cut, said=False), "the damage not said")
        self.assertFalse(wanted(cut, btree="dirents"), "only the subvolumes have such a line")
        self.assertFalse(wanted(cut[len(rest):]), "what could be read is not given")

    def test_a_file_exported_to_a_wrong_directory(self):
        whole = answer(0, files={b"d/a": "1", b"b": "2"})
        for files, named, right in (({b"d/a": "1"}, (b"b",), True), ({b"d/a": "1"}, (), False),
                                    ({b"s2/d/a": "1"}, (b"d", b"b"), False), ({b"a": "1"}, (b"d", b"b"), False),
                                    ({b"d/a": "2"}, (b"b",), False), ({b"d/a": "1", b"b": "2"}, (), False)):
            got = answer(6, err=not_read(*named) + damaged_line(b"btrees: dirents"), files=files)
            self.assertEqual(corpus.lost_wanted(got, whole, "dirents", corpus.KEY, 6, [b"s2"]), right, files)

    def test_a_file_with_a_lost_extent_is_none_under_its_own_name(self):
        whole = answer(0, files={b"a": "1", b"b": "2"})
        line = damaged_line(b"btrees: extents")
        for files, right in (({b"b": "2"}, True), ({b"b": "2", b"a.incomplete": "9"}, True),
                             ({b"b": "2", b"a": "9"}, False), ({b"a": "1", b"b.incomplete": "9"}, False)):
            got = answer(6, files=files, err=not_read(b"a") + line)
            self.assertEqual(corpus.lost_wanted(got, whole, "extents", corpus.KEY, 6), right, files)

    def test_an_export_that_found_no_file_must_say_so(self):
        whole = answer(0, files={b"a": "1", b"b": "2"})
        line = damaged_line(b"btrees: dirents")
        for err, right in ((not_read(b"a", b"b") + line, True), (b"bcw: not read: /: EIO\n" + line, True),
                           (line + b"bcw: Export finished, but the image is damaged.\n", False), (not_read(b"a") + line + b"bcw: Export finished.\n", False),
                           (line + b"bcw: /: EIO\n", True)):
            self.assertEqual(corpus.lost_wanted(answer(6, err=err), whole, "dirents", corpus.ROOT, 6), right, err)

    def test_no_file_is_trusted_whose_node_has_a_wrong_checksum(self):
        whole = answer(0, files={b"a": "1", b"b": "2"})
        for files, right in (({corpus.SKIPPED: "9"}, True), ({b"b": "2", corpus.SKIPPED: "9"}, False)):
            err = not_read(b"a", b"b") + b"  (list: bcw-skipped.txt)\n" + damaged_line(b"btrees: inodes")
            got = answer(6, files=files, err=err)
            self.assertEqual(corpus.lost_wanted(got, whole, "inodes", corpus.CHECKSUM, 6), right, files)

    def test_where_the_snapshots_are(self):
        self.assertEqual(corpus.subvolume_roots("snapshots"),
                         [b"snaps/s1", b"snaps/s2", b"vol", b"vol/x/nested-snap", b"snaps/s3"])

    def test_an_image_marked_earlier_is_said_to_be_that(self):
        def wanted(line):
            return corpus.lost_wanted(answer(6, self.WHOLE, err=line), answer(0, self.WHOLE), "dirents", corpus.MARK, 6)
        now = damaged_line(b"btrees: dirents")
        self.assertFalse(wanted(now))
        self.assertTrue(wanted(now.replace(b"damaged: files", b"marked as having lost data earlier: files").replace(
            b"still there.", b"still there. The mark stays until a repair.")))

    def fixed(self, args, imgs, key=b"", timeout=600, **places):
        if imgs[0].endswith("a.img"):
            return answer(0, self.WHOLE)
        return answer(6, self.PART, err=damaged_line(b"btrees: dirents").replace(b"\n", b"\r\n"))

    def unfixed(self, args, imgs, key=b"", timeout=600, **places):
        return answer(0, self.WHOLE)

    def check(self, windows, native, number=2):
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "a.img")
            with open(img, "wb") as f:
                f.write(btree_image())
            t = corpus.Tally()
            with mock.patch.object(corpus, "LOST", [("dirents", number, corpus.KEY, corpus.LIST, Exit.READ)]), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                good = corpus.check_lost(t, img, corpus.Programs(None, native, windows, False), d)
        return good, t, out.getvalue()

    def test_both_readers_must_notice(self):
        good, t, out = self.check(self.fixed, self.fixed)
        self.assertTrue(good, t.failures)
        self.assertEqual(out, "lost-data      ok\n")
        for windows, native, codes in ((self.unfixed, self.fixed, "exit 0 (native 6)"),
                                       (self.fixed, lambda args, imgs, *a, **kw: self.fixed(args, imgs)
                                        if imgs[0].endswith("a.img") else answer(0, self.PART), "exit 6 (native 0)")):
            good, t, _ = self.check(windows, native)
            self.assertFalse(good)
            self.assertIn("lost data: dirents's key: list -R: %s, want 6; 1 places changed" % codes, t.failures[0])

    def test_a_lost_key_that_changes_nothing_is_followed_by_another(self):
        def reader(harmless):
            def read(args, imgs, key=b"", timeout=600, **places):
                if imgs[0].endswith("a.img"):
                    return answer(0, self.WHOLE)
                with open(imgs[0], "rb") as f:
                    image = f.read()
                back = next(b for b in range(3) if image == self.broken(b))
                asked.append(back)
                return answer(6, self.WHOLE if back in harmless else self.PART, err=damaged_line(b"btrees: dirents"))
            return read
        for harmless, tried, passes in (((), [0], True), ((0,), [0, 1], True), ((0, 1), [0, 1, 2], True),
                                        ((0, 1, 2), [0, 1, 2], False)):
            asked = []
            good, t, _ = self.check(reader(harmless), reader(harmless))
            self.assertEqual((good, asked[::2]), (passes, tried), t.failures)
        # one that is not noticed ends it, whatever another set would give
        asked = []
        good, t, _ = self.check(self.unfixed, reader(()))
        self.assertEqual((good, asked), (False, [0]))
        # also if the other reader notices it, and it changes nothing
        asked = []
        good, t, _ = self.check(self.unfixed, reader((0,)))
        self.assertEqual((good, asked), (False, [0]))

    @staticmethod
    def broken(back):
        image = btree_image()
        damage.break_keys(image, 2, back)
        return image

    def test_a_copy_in_which_nothing_was_damaged_proves_nothing(self):
        good, t, _ = self.check(self.fixed, self.fixed, number=3)
        self.assertFalse(good)
        self.assertIn("0 places changed", t.failures[0])


def not_read(*paths):
    return b"log\n" + b"".join(b"bcw: not read: /%s: EIO; nothing of it was exported\n" % p for p in paths)


LIST = corpus.SKIPPED


def ended(err, copied, damaged, rescue=False, left_out=0):
    """What an export says that named the lines @err as it went."""
    return err.rstrip(b"\n") + corpus.ending(copied, damaged, rescue, left_out)


class Unexplained(unittest.TestCase):
    """What an export of a damaged image must say of each file that is not the undamaged image's."""
    BASE = {b"a": "1", b"d/b": "2", b"d/c": "3"}

    def of(self, files, err=b"", code=6, rescue=False):
        return corpus.unexplained(answer(code, err=err, files=files), answer(0, files=self.BASE), rescue)

    def test_all_that_is_not_named_must_be_there_and_right(self):
        rest = {b"a": "1", b"d/c": "3"}
        self.assertEqual(self.of(self.BASE, code=0), [])
        self.assertEqual(self.of(rest, not_read(b"d/b"), code=0), ["exit 0, but not the undamaged image's files"])
        self.assertEqual(self.of(rest, not_read(b"d/b")), [])
        self.assertEqual(self.of({b"a": "1"}, not_read(b"d")), [])
        self.assertEqual(self.of({}, b"bcw: not read: /: EIO\n"), [])
        self.assertEqual(self.of(rest), ["b'd/b' missing, and not named"])
        self.assertEqual(self.of(rest, not_read(b"d/bb")), ["b'd/b' missing, and not named"])
        self.assertEqual(self.of({**rest, b"d/b": "9"}), ["b'd/b' with other data"])
        self.assertEqual(self.of({**self.BASE, b"new": "9"}), ["b'new' with other data"])

    def test_a_file_that_cannot_be_verified_is_named_too(self):
        said = not_read(b"d/b").replace(b"not read", b"not verified")
        rest = {b"a": "1", b"d/c": "3"}
        self.assertEqual(self.of(rest, said), [])
        self.assertEqual(self.of({**rest, b"d/b.unverified": "2"}, said, rescue=True), [])
        self.assertEqual(self.of({**rest, b"d/b.unverified": "2"}, said),
                         ["b'd/b.unverified' is a part, which nobody asked for"])
        both = answer(6, err=said + not_read(b"a"))
        self.assertEqual(corpus.list_of(both), corpus.sha(
            b"not read: /a: EIO; nothing of it was exported\nnot verified: /d/b: EIO; nothing of it was exported\n"))

    def test_a_file_past_the_output_limit_is_named_too(self):
        said = b"bcw: not supported: /l: a symlink\n" + not_read(b"d/b").replace(b"not read", b"too large")
        self.assertEqual(self.of({b"a": "1", b"d/c": "3"}, said), [])
        self.assertEqual(corpus.list_of(answer(6, err=said)), corpus.sha(
            b"too large: /d/b: EIO; nothing of it was exported\nnot supported: /l: a symlink\n"))

    def test_what_a_rescued_file_was(self):
        for saved, was in ((b"d/a.x.incomplete", b"d/a.x"), (b"a.incomplete-2", b"a"), (b"a.unverified.x", b"a.x"),
                           (b"a.b.unverified-2.x", b"a.b.x"), (b".a.unverified", b".a"), (b"d.unverified/a", b"d.unverified/a"),
                           (b"a.x", b"a.x")):
            self.assertEqual(corpus.saved_from(saved), was)

    def test_a_file_named_as_unread_must_not_be_there(self):
        for err in (not_read(b"d/b"), not_read(b"d/b") + damaged_line(b"btrees: extents")):
            self.assertEqual(self.of({**self.BASE, b"d/b": "9"}, err), ["b'd/b' named as unread, but there"])

    def test_a_part_is_known_by_its_name(self):
        rest = {b"a": "1", b"d/c": "3"}
        for part in (b"d/b.incomplete", b"d/b.incomplete-2"):
            self.assertEqual(self.of({**rest, part: "9"}, not_read(b"d/b"), rescue=True), [])
            self.assertEqual(self.of({**self.BASE, part: "9"}, rescue=True), ["%r with other data" % part])
            self.assertEqual(self.of({**rest, part: "9"}, not_read(b"d/b")),
                             ["%r is a part, which nobody asked for" % part])

    def test_the_list_of_what_was_not_copied_is_no_file_of_the_image(self):
        for name in (b"bcw-skipped.txt", b"bcw-skipped-2.txt"):
            files = {b"a": "1", b"d/c": "3", name: "9"}
            said = not_read(b"d/b") + b"bcw: x\n  1 damaged file skipped\n  (list: %s)\n" % name
            self.assertEqual(self.of(files, said), [])
            self.assertEqual(self.of(files, not_read(b"d/b")), ["%r with other data" % name])

    def test_how_an_export_ends(self):
        self.assertEqual(corpus.ending(1, 2), b"\nbcw: Export finished with errors.\n  1 file copied\n"
                         b"  2 damaged files skipped\n  (list: bcw-skipped.txt)\n"
                         b"To save what can be read of the skipped files, run it again with --rescue.\n")
        self.assertEqual(corpus.ending(2, 1, others=1), b"\nbcw: Export finished with errors.\n  2 files copied\n"
                         b"  1 damaged file skipped\n  1 symlink or special file left out: not supported yet\n  (list: bcw-skipped.txt)\n"
                         b"To save what can be read of the skipped file, run it again with --rescue.\n")
        self.assertEqual(corpus.ending(0, 1, True), b"\nbcw: Export finished with errors.\n"
                         b"  1 damaged file saved as NAME.incomplete, as far as it can be read\n"
                         b"  (list: bcw-skipped.txt)\n")

    def test_the_list_has_symlinks_and_special_files_last(self):
        a = answer(6, err=b"bcw: not supported: /l: a symlink\r\n" + not_read(b"a"))
        self.assertEqual(corpus.unsupported(a), 1)
        self.assertEqual(corpus.list_of(a), corpus.sha(
            b"not read: /a: EIO; nothing of it was exported\nnot supported: /l: a symlink\n"))

    def test_an_image_said_to_be_damaged_excuses_nothing(self):
        said = damaged_line(b"btrees: extents")
        self.assertEqual(self.of({b"a": "9"}, said), [
            "b'a' with other data", "b'd/b' missing, and not named", "b'd/c' missing, and not named"])
        a = answer(6, err=not_read(b"d/b") + said, files={b"a": "9", b"d/b.incomplete": "1", b"x.incomplete": "1"})
        self.assertEqual(corpus.untrue(a, answer(0, files=self.BASE)), [b"a", b"x.incomplete", b"d/c"])

    def test_what_is_missing_after_the_first_hundred_must_be_in_the_list(self):
        whole = answer(0, files={**self.BASE, b"e/\xff f": "4"})
        a = answer(6, files={b"a": "1", b"d/b.incomplete": "9"},
                   err=not_read(b"x") + b"bcw: not read: more, only counted from here on\n")
        for listed, silent in ((b"", [b"d/b.incomplete", b"d/b", b"d/c", b"e/\xff f"]),
                               (b"not read: /d/b: EIO\n", [b"d/c", b"e/\xff f"]),
                               (b"not supported: /d/c: a symlink\nnot read: /d/b: x: /d/c: y\n", [b"d/c", b"e/\xff f"]),
                               (b"not read: /d: EIO\nnot verified: /e/\\xff f: x\nnot read: /d/b: EIO\n", []),
                               (b"not read: /: EIO\nnot read: /d/b: EIO\n", [])):
            a.listed = listed
            self.assertEqual(corpus.untrue(a, whole), silent, listed)
        # the list counts only for what stderr has no room for
        a.stderr = not_read(b"d/b")
        self.assertEqual(corpus.untrue(a, whole), [b"d/c", b"e/\xff f"])

    def test_names_are_read_as_bcw_writes_them(self):
        name = "d e/Stra\u00dfe \U0001f600.txt".encode() + b"\xff\\\x01"
        shown = "d e/Stra\u00dfe \U0001f600.txt".encode() + rb"\xff\\\x01"
        for kind in (b"not read", b"not verified", b"too large"):
            line = kind + b": /" + shown + b": why: that\n"
            self.assertEqual(corpus.untrue(answer(6, err=b"bcw: " + line), answer(0, files={name: "1"})), [])
            a = answer(6, err=b"bcw: %s: more, only counted from here on\n" % kind)
            a.listed = line
            self.assertEqual(corpus.untrue(a, answer(0, files={name: "1"})), [])
        self.assertFalse(corpus.named(answer(6, err=b"bcw: not read: /" + shown + b": x\n"), b"d e"))

    def test_the_text_of_the_list_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            code = ("import os, sys; os.mkdir(sys.argv[1]); open(sys.argv[1] + '/bcw-skipped-2.txt', 'w').write('not read: /a: x');"
                    "open(sys.argv[1] + '/bcw-skipped.txt', 'w').write('mine'); sys.stderr.write('  (list: bcw-skipped-2.txt)\\n')")
            a = corpus.Program([sys.executable, "-c", code])([corpus.OUT], [], out=os.path.join(d, "out"))
        self.assertEqual(a.listed, b"not read: /a: x")
        self.assertEqual(corpus.listed_paths(a), {b"a"})

    def test_an_exit_code_that_is_none_of_bcw_s_or_files_after_a_refusal(self):
        self.assertEqual(self.of({}, code=134), ["exit 134"])
        self.assertEqual(self.of({}, code=Exit.OPEN), [])
        self.assertEqual(self.of({}, b"bcw: x\nbcw: /: EIO\n"), [])
        self.assertEqual(len(self.of({}, b"bcw: x\nbcw: Export finished.\n")), 3)
        self.assertEqual(len(self.of({}, b"bcw: /: EIO\n", code=0)), 4)
        self.assertEqual(self.of({b"a": "1"}, code=Exit.OPEN), ["exit 4, but files written"])


class Rescue(unittest.TestCase):
    """The copies with damaged files, the image one that holds their data at 16 KiB and a dirent."""
    KEEP, OTHER = b"k" * 600, b"o" * 600
    FILES = {b"keep/k": KEEP, b"snaps/s1/keep/k": KEEP, b"snaps/s1/.stage/d.v2": OTHER}

    def image(self, path, data, at=16 << 10):
        image = btree_image()
        image[8192 + 600:8192 + 607] = b"\x01\x08d.v2\0"
        image[at:at + len(data)] = data
        with open(path, "wb") as f:
            f.write(image)

    def reader(self, before=False, silent=False, code=6, end=True, going=True, listed=True):
        """bcw, or as it was @before: an unreadable file ends the export, under its own name; @silent: names none;
        @code: how it ends when something is unread; without @end: it says nothing at its end; not @going: it names
        nothing as it goes; not @listed: its list is another."""
        def read(args, imgs, key=b"", timeout=600, **places):
            with open(imgs[0], "rb") as f:
                image = f.read()
            if args[0] == "cat":
                return answer(0, self.FILES[args[2].encode()])
            gone = [p for p in self.FILES if self.FILES[p] == self.KEEP and self.KEEP not in image]
            gone += [b"snaps/s1/.stage/d.v2"] if image[8192 + 600 - 2] else []
            gone = [] if args == corpus.LIST and self.KEEP not in image else gone
            rest = {p: corpus.sha(d) for p, d in self.FILES.items() if p not in gone}
            if before and gone:
                rest = {gone[0]: corpus.sha(b"")}
            err = b"" if silent else not_read(*gone)
            if args == corpus.LIST:
                return answer(code if gone else 0, b"".join(b"f 644 1 1.5 %s\n" % p for p in rest), err)
            if not gone:
                return answer(0, files=rest)
            said = ended(err if going else b"log\n", len(rest), len(gone)) if end else err
            return answer(code, err=said, files={**rest, LIST: corpus.list_of(answer(0, err=err)) if listed else "9"})
        return read

    def check(self, windows, native):
        t = corpus.Tally()
        flips = [("truncate-0", ("truncate", 0)), ("flip-00", ("flip", [(16 << 10) * 8]))]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(corpus, "variants", lambda *a: flips), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            img = os.path.join(d, "a.img")
            self.image(img, self.KEEP)
            good = corpus.check_rescue(t, img, corpus.Programs(None, native, windows, False), d)
        self.assertEqual(out.getvalue(), "rescue         %s\n" % ("ok" if good else "FAIL"))
        self.assertEqual(t.checks, 10)
        return good, t.failures

    def test_a_reader_that_goes_on(self):
        self.assertEqual(self.check(self.reader(), self.reader()), (True, []))

    def test_one_that_stops_or_does_not_name_a_file(self):
        for flaw in ({"before": True}, {"silent": True}):
            for who, readers in (("bcw.exe", (self.reader(**flaw), self.reader())),
                                 ("native", (self.reader(), self.reader(**flaw)))):
                good, failures = self.check(*readers)
                self.assertFalse(good)
                self.assertEqual([f.split(who)[0] for f in failures], [
                    "rescue: a file's data: export: ", "rescue: an inode: list: ", "rescue: an inode: export: ",
                    "rescue: flip-00: export: ", "rescue: flip-00: export --rescue --all: "])

    def test_an_export_that_does_not_say_how_it_ended_or_lists_something_else(self):
        for flaw in ({"end": False}, {"listed": False}):
            good, failures = self.check(self.reader(), self.reader(**flaw))
            self.assertFalse(good)
            self.assertEqual([f.split("native")[0] for f in failures][:2], [
                "rescue: a file's data: export: ", "rescue: an inode: export: "])

    def test_an_export_that_names_a_file_in_its_list_alone(self):
        good, failures = self.check(self.reader(going=False), self.reader())
        self.assertFalse(good)
        self.assertEqual([f.split("bcw.exe")[0] for f in failures][:2], [
            "rescue: a file's data: export: ", "rescue: an inode: export: "])

    def test_success_with_something_unread(self):
        good, failures = self.check(self.reader(code=0), self.reader())
        self.assertFalse(good)
        self.assertEqual([f.split("bcw.exe")[0] for f in failures], [
            "rescue: a file's data: export: ", "rescue: an inode: list: ", "rescue: an inode: export: ",
            "rescue: flip-00: export: ", "rescue: flip-00: export --rescue --all: "])

    def test_copies_in_which_nothing_was_damaged_prove_nothing(self):
        def unread(args, imgs, *a, **kw):
            """Says what is wanted of the damaged copies, whatever is in them."""
            got = self.reader()(args, imgs)
            if args[0] == "cat" or imgs[0].endswith("a.img"):
                return got
            gone = {b"snaps/s1/.stage/d.v2"} if self.copies.pop(0) else {b"keep/k", b"snaps/s1/keep/k"}
            rest = {p: s for p, s in self.whole.items() if p not in gone}
            lines = b"".join(b"f 644 1 1.5 %s\n" % p for p in rest) if args == corpus.LIST else b""
            if args == corpus.LIST:
                return answer(6, lines, not_read(*gone))
            err = ended(not_read(*gone), len(rest), len(gone))
            return answer(6, err=err, files={**rest, LIST: corpus.list_of(answer(0, err=err))})
        self.whole = {p: corpus.sha(d) for p, d in self.FILES.items()}
        self.copies = [False, False, True, True, True, True, False, False, False, False]
        with mock.patch.object(corpus.damage, "break_data", lambda *a: 0), \
                mock.patch.object(corpus.damage, "break_dirent", lambda *a: 0):
            good, failures = self.check(unread, unread)
        self.assertFalse(good)
        self.assertEqual(len(failures), 6, failures)
        for f in failures:
            self.assertIn("; 0 places changed", f)


class Parts(unittest.TestCase):
    """The copies with some extents of one file damaged: an image that holds that file's data at 16 KiB."""
    TEXT = bytes(range(1, 256)) * 6  # 3 extents of one sector each
    AT, OTHER = 16 << 10, b"another"

    def extents(self, compress=b"none"):
        return b"".join(
            b"u64s 7 type extent 2:%d:U32_MAX len 1 ver 0  : durability: 1 \n"
            b"  crc32: c_size 1 size 1 offset 0 nonce 0 csum crc32c 0:1  compress %s\n"
            b"  ptr:  a.img 0:0:%d gen 0\n" % (n + 1, compress, 32 + n) for n in range(3))

    def reader(self, name=b".incomplete", fill=b"\0", lost=1, said=0, whole=False, silent=False):
        """bcw; or one that calls a part @name, has @fill for what is missing, loses @lost extents for each, says @said
        bytes too many, copies the part without being asked (@whole), or does not name the file (@silent)."""
        def read(args, imgs, key=b"", timeout=600, **places):
            if args[0] == "cat":
                return answer(0, self.TEXT)
            with open(imgs[0], "rb") as f:
                data = f.read()[self.AT:][:len(self.TEXT)]
            files = {b"a": corpus.sha(self.OTHER)}
            bad = [n for n in range(3) if data[512 * n:][:512] != self.TEXT[512 * n:][:512]]
            if not bad:
                return answer(0, files={**files, corpus.BIG: corpus.sha(self.TEXT)})
            part = bytearray(self.TEXT)
            for n in bad:
                gone = part[512 * n:512 * (n + lost)]
                part[512 * n:512 * (n + lost)] = fill * len(gone)
            missing = sum(len(self.TEXT[512 * n:][:512]) for n in bad) + said
            end, rescue, only = b"", args != corpus.EXPORT, args == corpus.RESCUE_ONLY
            if only:
                del files[b"a"]
            if rescue or whole:
                files[corpus.BIG + name] = corpus.sha(part)
                end += b"; %d of its %d bytes are missing, the rest is in x" % (missing, len(self.TEXT))
            path = b"another" if silent else corpus.BIG
            err = b"log\nbcw: not read: /%s: EIO%s\n" % (path, end)
            files[LIST] = corpus.list_of(answer(0, err=err))
            return answer(6, err=ended(err, 0 if only else 1, 1, rescue, 1 if only else 0), files=files)
        return read

    def check(self, windows=None, compress=b"none"):
        t = corpus.Tally()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            img = os.path.join(d, "a.img")
            with open(img, "wb") as f:
                f.write(bytes(self.AT) + self.TEXT)
            p = corpus.Programs(lambda *a: answer(0, self.extents(compress)), self.reader(), windows or self.reader(),
                                False)
            good = corpus.check_parts(t, "v1.40-plain", img, p, d)
        self.assertEqual(t.checks, 25)
        return good, t.failures

    def test_all_but_the_damaged_extents(self):
        self.assertEqual(self.check(), (True, []))

    def test_each_flaw_is_found(self):
        rescued = ["first: export --rescue --all", "middle: export --rescue --all", "last: export --rescue --all",
                   "first, middle, last: export --rescue --all"]
        plain = [r.replace(" --rescue --all", "") for r in rescued]
        alone = [r.replace(" --all", "") for r in rescued]
        both = [x for each in zip(plain, rescued, alone) for x in each]
        rescued = [x for each in zip(rescued, alone) for x in each]
        for flaw, want in (({"name": b""}, rescued), ({"fill": b"x"}, rescued), ({"lost": 2}, rescued[:4]),
                           ({"said": 1}, rescued), ({"whole": True}, plain), ({"silent": True}, both)):
            good, failures = self.check(self.reader(**flaw))
            self.assertFalse(good)
            self.assertEqual([f.split(": bcw.exe: ")[0] for f in failures], ["parts: v1.40-plain: " + w for w in want],
                             flaw)

    def test_a_file_of_another_kind_proves_nothing(self):
        good, failures = self.check(compress=b"zstd")
        self.assertFalse(good)
        self.assertIn("is not the file wanted", failures[0])


class Counts(unittest.TestCase):
    """The copies whose inode says something else than the extents: an image of 0 and 1 bytes for what was changed."""
    TEXT = b"t" * 1500000

    def reader(self, always=False, never=False, unsure=False):
        """bcw; or one that believes the count of a healthy image too (@always), looks at none (@never), or believes one
        that is said to be unsure (@unsure)."""
        def read(args, imgs, key=b"", timeout=600, **places):
            if args[0] == "cat":
                return answer(0, self.TEXT)
            with open(imgs[0], "rb") as f:
                sectors, cut, flags, marked = f.read(4)
            files, text = {b"a": "1"}, self.TEXT[:1000000] if cut else self.TEXT
            wrong = (sectors and (unsure or not flags) or cut) and (marked or always) and not never
            err = damaged_line(b"btrees: extents") if marked else b""
            if not wrong:
                return answer(6 if marked else 0, err=err, files={**files, corpus.BIG: corpus.sha(text)})
            if args == corpus.RESCUE:
                files[corpus.BIG + b".incomplete"] = corpus.sha(text)
            err = not_read(corpus.BIG) + err
            return answer(6, err=err, files={**files, LIST: corpus.list_of(answer(0, err=err))})
        return read

    def check(self, windows, found=1):
        def change(image, sectors, size, flags=0, new_sectors=0, new_size=0):
            self.assertEqual((sectors, size), (2930, len(self.TEXT)))
            image[:3] = bytes((new_sectors == 2938, new_size == 1000000, flags != 0))
            return found

        def mark(image, number):
            image[3] = 1
        t = corpus.Tally()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(corpus.damage, "change_inodes", change), \
                mock.patch.object(corpus.damage, "mark_lost", mark):
            img = os.path.join(d, "a.img")
            with open(img, "wb") as f:
                f.write(bytes(4))
            good = corpus.check_counts(t, img, corpus.Programs(None, self.reader(), windows, False), d)
        self.assertEqual(t.checks, 13)
        self.assertEqual(good, not t.failures)
        return [f.split(": bcw.exe: ")[0] for f in t.failures]

    def test_only_a_damaged_image_s_count_is_believed(self):
        self.assertEqual(self.check(self.reader()), [])
        self.assertEqual(self.check(self.reader(always=True)), ["counts: 8 sectors too many: export"])
        self.assertEqual(self.check(self.reader(unsure=True)),
                         ["counts: 8 too many, said to be unsure, marked: export"])
        self.assertEqual(self.check(self.reader(never=True)), [
            "counts: 8 sectors too many, marked: export", "counts: 8 sectors too many, marked: export --rescue --all",
            "counts: data past the end, marked: export", "counts: data past the end, marked: export --rescue --all"])

    def test_no_inode_changed_proves_nothing(self):
        self.assertEqual(len(self.check(self.reader(), found=0)), 12)


class Repaired(unittest.TestCase):
    """The copy whose superblock has a partial entry."""
    def check(self, found=2, **other):
        whole = {"code": 0, "out": b"text\n", "err": b"a.img: " + corpus.DROPPED + b"\n", "files": {b"a": "1"}}
        t = corpus.Tally()

        def read(args, imgs, key=b"", timeout=600, **places):
            return answer(**(whole if imgs[0].endswith("a.img") else {**whole, **other}))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(corpus.damage, "lengthen_field", lambda *a: found):
            img = os.path.join(d, "a.img")
            with open(img, "wb") as f:
                f.write(b"x")
            good = corpus.check_repaired(t, img, corpus.Programs(None, read, read, False), d)
        self.assertEqual((t.checks, good), (6, not t.failures))
        return len(t.failures)

    def test_the_answers_are_the_undamaged_image_s_and_it_is_said(self):
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.check(out=b"text\r\n"), 0, "bcw.exe")
        for flaw in ({"found": 0}, {"code": 4}, {"out": b"other\n"}, {"err": b"log\n"}, {"files": {}}):
            self.assertEqual(self.check(**flaw), 6, flaw)


class Above(unittest.TestCase):
    """The copies with nodes above the leaves damaged."""
    def check(self, damaged, found=1):
        whole = answer(0, files={b"a": "1"})
        t = corpus.Tally()

        def read(args, imgs, key=b"", timeout=600, **places):
            return whole if imgs[0].endswith("a.img") else damaged
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(corpus.damage, "break_above", lambda *a, **kw: found), \
                mock.patch.object(corpus.damage, "break_later_leaves", lambda *a, **kw: found):
            img = os.path.join(d, "a.img")
            with open(img, "wb") as f:
                f.write(b"x")
            good = corpus.check_above(t, img, corpus.Programs(None, read, read, False), d)
        self.assertEqual((t.checks, good), (32, not t.failures))
        return len(t.failures)

    def test_nothing_below_is_trusted(self):
        self.assertEqual(self.check(answer(6, err=not_read(b"a"))), 0)
        self.assertEqual(self.check(answer(6, err=not_read(b"a")), found=0), 32)
        self.assertEqual(self.check(answer(6)), 32)
        self.assertEqual(self.check(answer(6, err=b"bcw: x\nbcw: /: EIO\n")), 0)
        self.assertEqual(self.check(answer(6, err=b"bcw: /: EIO\nbcw: Export finished.\n")), 32)
        self.assertEqual(self.check(answer(6, err=not_read(b"a"), files={b"a": "2"})), 32)
        self.assertEqual(self.check(answer(134, err=not_read(b"a"))), 32)
        self.assertEqual(self.check(answer(6, files={b"a": "1"})), 32)


class Own(unittest.TestCase):
    """The filesystems that corpus.py formats itself, by a fake format: images that hold the data of the file "small"."""
    WHOLE = {b"data": corpus.sha(corpus.own_data("data")), b"small": corpus.sha(corpus.own_data("small")), b"empty": "e", b"hole": "h"}

    def check(self, check, reader):
        def format_own(oracle, scratch, options, images):
            self.options = options
            imgs = [os.path.join(scratch, i) for i in images]
            for img in imgs:
                with open(img, "wb") as f:
                    f.write(corpus.own_data("small"))
            return imgs
        t = corpus.Tally()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(corpus, "format_own", format_own), \
                contextlib.redirect_stdout(io.StringIO()):
            good = check(t, corpus.Programs(None, reader, reader, False), d)
        self.assertEqual(good, not t.failures)
        return len(t.failures)

    def unchecked(self, said=corpus.UNCHECKED, always=False, refuses=False):
        """bcw; or one that says @said of files without checksums, or @always, or @refuses the changed file."""
        def read(args, imgs, key=b"", timeout=600, **places):
            with open(imgs[0], "rb") as f:
                small = f.read()
            if refuses and small != corpus.own_data("small"):
                return answer(6, err=not_read(b"small") + said, files={p: s for p, s in self.WHOLE.items() if p != b"small"})
            end = said if self.options or always else b"\nbcw: Export finished. 4 files copied.\n"
            return answer(0, err=b"log" + end, files={**self.WHOLE, b"small": corpus.sha(small)})
        return read

    def test_what_has_no_checksums_is_copied_and_said(self):
        self.assertEqual(self.check(corpus.check_unchecked, self.unchecked()), 0)
        self.assertEqual(self.check(corpus.check_unchecked, self.unchecked(b"\nbcw: Export finished. 4 files copied.\n")), 8)
        self.assertEqual(self.check(corpus.check_unchecked, self.unchecked(corpus.UNCHECKED.replace(b"  2", b"  4"))), 8)
        self.assertEqual(self.check(corpus.check_unchecked, self.unchecked(always=True)), 2)
        self.assertEqual(self.check(corpus.check_unchecked, self.unchecked(refuses=True)), 4)

    END = (b"bcw: Export finished, but a disk of this file system is missing (1 of 2 given).\n  3 files copied\n"
           b"Give all its image files together, joined by `:`. Then export again into an empty folder.\n")

    def one_disk(self, line=not_read(b"data"), end=END, gone=(b"data",)):
        def read(args, imgs, key=b"", timeout=600, **places):
            if len(imgs) == 2:
                return answer(0, files=self.WHOLE)
            return answer(6, err=line + end, files={p: s for p, s in self.WHOLE.items() if p not in gone})
        return read

    def test_without_one_disk_nothing_is_called_damaged(self):
        self.assertEqual(self.check(corpus.check_one_disk, self.one_disk()), 0)
        for flaw in ({"end": b"\nbcw: Export finished with errors.\n"}, {"line": b"\n"},
                     {"line": not_read(b"data").replace(b"EIO", b"damaged: EIO")},
                     {"end": self.END.replace(b"  3 files copied", b"  1 damaged file skipped")},
                     {"end": self.END + b"To save it, run it again with --rescue.\n"}):
            self.assertEqual(self.check(corpus.check_one_disk, self.one_disk(**flaw)), 8, flaw)
        self.assertEqual(self.check(corpus.check_one_disk, self.one_disk(gone=())), 1, "nothing was on the other disk")


class Losses(unittest.TestCase):
    """That cmd_check runs the checks of lost data, on the rows that were built."""
    def run_check(self, rows, blocked=(), passes=True):
        asked = []

        def fake(name):
            def check(t, *args, **named):
                asked.append(name)
                t.check(passes, name)
                return passes
            return check
        with tempfile.TemporaryDirectory() as work:
            world, results = World(work), os.path.join(work, "results.toml")

            def build_images(*args, **kw):
                world.images = fakebti.build(work, rows, blocked=blocked)
            with mock.patch.object(corpus, "build_images", build_images), \
                    mock.patch.object(corpus, "profile_rows", lambda p: [(r, "image") for r in rows]), \
                    mock.patch.object(corpus, "programs", lambda *a: world.programs()), \
                    mock.patch.object(corpus, "check_images", lambda *a: {"images": len(rows)}), \
                    mock.patch.object(corpus, "check_lost", fake("lost")), \
                    mock.patch.object(corpus, "check_rescue", fake("rescue")), \
                    mock.patch.object(corpus, "check_parts", fake("parts")), \
                    mock.patch.object(corpus, "check_counts", fake("counts")), \
                    mock.patch.object(corpus, "check_repaired", fake("repaired")), \
                    mock.patch.object(corpus, "check_above", fake("above")), \
                    mock.patch.object(corpus, "check_journal", fake("journal")), \
                    mock.patch.object(corpus, "check_early", fake("early")), \
                    mock.patch.object(corpus, "check_unchecked", fake("unchecked")), \
                    mock.patch.object(corpus, "check_one_disk", fake("one disk")), \
                    mock.patch.object(corpus, "check_unplugged", fake("unplugged")), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = corpus.cmd_check(work, "oracle", "native", "bcw.exe", results)
            with open(results) as f:
                return asked, code, re.search(r"(?m)^lost_data = (\d+)$", f.read())[1]

    def test_each_runs_on_its_row(self):
        rows = ("v1.40-plain", "compress-zstd", "snapshots", "big-dir", "unclean", "multi-2dev")
        every = ["lost", "rescue", "parts", "parts", "counts", "repaired", "above", "journal", "early", "unchecked", "one disk",
                 "unplugged"]
        self.assertEqual(self.run_check(rows), (every, 0, "12"))
        self.assertEqual(self.run_check(rows, passes=False), (every, 1, "0"))
        self.assertEqual(self.run_check(rows, blocked=("snapshots",)), (every[2:-1], 0, "9"))
        self.assertEqual(self.run_check(rows[:1]), (["parts", "counts", "repaired", "unchecked"], 0, "4"))


class BtiCalls(unittest.TestCase):
    """How corpus.py runs bti: the command lines, and what it makes of the exit codes."""
    def test_build_passes_the_engines_given(self):
        with mock.patch.object(corpus.subprocess, "run", return_value=mock.Mock(returncode=3)) as run:
            corpus.build_images("W", "windi-full", "O", "", "F", reuse=True, rows=["a", "b"])
        self.assertEqual(run.call_args.args[0], corpus.BTI + [
            "build", "--out", "W", "--profile", "windi-full", "--bcachefs-bin", "O", "--row", "a", "--row", "b",
            "--fixture-bin", "F", "--reuse"])

    def test_a_usage_error_of_bti_build_stops_the_run(self):
        with mock.patch.object(corpus.subprocess, "run", return_value=mock.Mock(returncode=2)), \
                self.assertRaisesRegex(RuntimeError, "bti build exited 2"):
            corpus.build_images("W", "windi-full", "O")

    def test_bti_s_rows_and_its_failures(self):
        self.assertEqual(corpus.profile_rows(corpus.BUNDLE)[-1], ("drop-subvol", "damaged"))
        self.assertIn(("encrypted", "image"), corpus.profile_rows(corpus.SUBSET))
        with self.assertRaisesRegex(RuntimeError, "bti list --profile no-such exited 2"):
            corpus.profile_rows("no-such")


# bcw at a terminal: asks until the passphrase is right, the terminal's echo off while it reads,
# turned off a little after the prompt as under Wine
TERMINAL = textwrap.dedent('''\
    import sys, termios, time
    leak = {leak}
    def ask():
        a = termios.tcgetattr(0)
        sys.stderr.write("Enter passphrase: ")
        sys.stderr.flush()
        time.sleep(0.2)
        a[3] &= ~termios.ECHO
        termios.tcsetattr(0, termios.TCSANOW, a)
        line = sys.stdin.readline()
        a[3] |= termios.ECHO
        termios.tcsetattr(0, termios.TCSANOW, a)
        return line.strip()
    while True:
        typed = ask()
        if typed == "test-only passphrase":
            break
        sys.stderr.write("incorrect passphrase\\n")
    if leak:
        sys.stderr.write("typed: %s\\n" % typed)
    print("d 755 0 1.0 files")
    ''')


class Terminal:
    def __init__(self, leak=False):
        self.code = TERMINAL.format(leak=leak)

    def command(self, args, imgs):
        return [sys.executable, "-I", "-c", self.code]


class Console(unittest.TestCase):
    def test_typed_after_each_prompt_and_not_shown(self):
        code, out, shown = corpus.type_passphrases(Terminal().command([], []), [b"wrong\n", PASSPHRASE])
        self.assertEqual((code, out), (0, b"d 755 0 1.0 files\n"))
        self.assertEqual(shown.count(b"Enter passphrase:"), 2)
        self.assertNotIn(b"test-only", shown)

    def test_no_exit_in_time(self):
        code, out, _ = corpus.type_passphrases([sys.executable, "-I", "-c", "import time; time.sleep(30)"], [],
                                               timeout=0.2)
        self.assertEqual((code, out), ("timeout", b""))

    def check(self, windows, native):
        t = corpus.Tally()
        p = corpus.Programs(None, native, windows, True)
        return corpus.check_console(t, "encrypted", ["e.img"], p), t.failures

    def test_both_at_a_terminal(self):
        self.assertEqual(self.check(Terminal(), Terminal()), (True, []))

    def test_a_terminal_that_shows_the_passphrase(self):
        self.assertEqual(self.check(Terminal(), Terminal(leak=True)),
                         (False, ["encrypted: native: the terminal showed the passphrase"]))


if __name__ == "__main__":
    unittest.main()
