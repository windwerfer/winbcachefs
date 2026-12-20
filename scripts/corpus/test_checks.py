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
from test_hostile import damaged_reply  # noqa: E402
from corpus import IMGS, PASSPHRASE, SPECS, Answer, Exit, esc, unesc  # noqa: E402

ROWS = ("v1.40-plain", "compress-zstd", "names", "v1.37-empty", "casefold", "multi-2dev", "encrypted")
GOOD = {"images": 7, "list_match": 7, "hash_match": 7, "show_super_match": 7, "refused_correctly": 1,
        "compressed_rows_verified": 1, "blocked_rows": 0, "images_unchanged": 7, "old_version_rows": 1,
        "unclean_rows": 0, "casefold_rows": 1, "big_dir_rows": 0, "multi_device_rows": 1, "encrypted_rows": 1,
        "snapshot_rows": 0, "damaged_subvol": 0, "refused_future": 4, "future_compatible_read": 1,
        "refused_damaged": 2, "output_limited": 1}
# The oracle's `list -b` lines of a built snapshots and snapshots-deep row (the series at 66f0d49)
ORACLE_KEYS = {
    "subvolumes": b"""\
u64s 11 type subvolume 0:1:0 len 0 ver 0  : root 4096 snapshot id 4294967286 creation_parent 0 fs_parent 0 live
u64s 11 type subvolume 0:2:0 len 0 ver 0  : root 4096 snapshot id 4294967294 creation_parent 1 fs_parent 1 ro snapshot live
u64s 11 type subvolume 0:3:0 len 0 ver 0  : root 4096 snapshot id 4294967292 creation_parent 1 fs_parent 1 snapshot live
u64s 11 type subvolume 0:5:0 len 0 ver 0  : root 2147483662 snapshot id 4294967289 creation_parent 4 fs_parent 4 ro snapshot live
""",
    "snapshots": b"""\
u64s 13 type snapshot 0:4294967290:0 len 0 ver 0  : parent          0 children 4294967289 4294967288 subvol 0 tree 2 depth 0 skiplist 0 0 0 live
u64s 13 type snapshot 0:4294967151:0 len 0 ver 0  : parent 4294967153 children          0          0 subvol 1 tree 1 depth 72 skiplist 4294967161 4294967253 4294967275 live
"""}


def snapshot_failures(t):
    """@t's failures but the output limit's, whose row (v1.40-plain) the snapshot tests do not build."""
    return [f for f in t.failures if not f.startswith("output limit: ")]


def answer(code, out=b"", err=b"", files=None, sha=None):
    return Answer(code, out, err, sha or corpus.sha(out), files or {})


class World:
    """The images of @work: rows (path -> row, manifest) and refusal images (path -> name). Each
    program answers as bcw or the oracle would; @flaw(who, args, imgs, answer) may change an answer."""
    def __init__(self, work):
        self.work, self.images, self.flaw = work, {}, None

    # the source of images, as corpus.Built
    def row(self, row):
        d = os.path.join(self.work, row)
        os.makedirs(d, exist_ok=True)
        _, m = corpus.generate(row, d)
        imgs = corpus.images_of(row, d)
        for i, img in enumerate(imgs):
            with open(img, "wb") as f:
                f.write(b"%s member %d" % (row.encode(), i))
            self.images[img] = (row, m)
        return imgs, m

    def refusal(self, name):
        img = corpus.refusal_image(name, self.work)
        os.makedirs(os.path.dirname(img), exist_ok=True)
        with open(img, "wb") as f:
            f.write(name.encode())
        self.images[img] = name
        return img

    def damaged(self, name):
        img = os.path.join(self.work, "snapshots", name + ".img")
        with open(img, "wb") as f:
            f.write(name.encode())
        self.images[img] = ("damaged", name)
        return img

    def programs(self, console=False):
        return corpus.Programs(*(Prog(self, who) for who in ("oracle", "native", "windows")), console)

    def answer(self, who, args, imgs, key, places):
        a = self.reply(who, args, imgs, key, places)
        return self.flaw(who, args, imgs, a) if self.flaw else a

    def reply(self, who, args, imgs, key, places):
        what = self.images[imgs[0]]
        if isinstance(what, str):
            _, _, code, msg, _ = corpus.REFUSALS[what]
            return answer(code, b"" if code else b"read", msg.replace(b"\\", b""))
        if what[0] == "damaged":
            return damaged_reply(what[1], args)
        row, m = what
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
        if who == "oracle" and args[0] == "fsck":
            return answer(0, b"clean shutdown complete")
        if who == "oracle" and args[:2] == ["list", "-b"] and args[2] in ORACLE_KEYS:
            return answer(0, ORACLE_KEYS[args[2]])
        if who == "oracle":
            return answer(0, b" ".join(re.sub(rb"\\b", b"", e) for e in SPECS[row]["extents"]))
        if args[:2] == ["list", "-R"]:
            return answer(0, listing(m, who if SPECS[row]["empty"] else "any"))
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


def listing(m, who):
    """bcw list -R of @m, lost+found's time @who's own (made at open on an empty image)."""
    lines = ["d 700 0 %s lost+found" % ("1.5" if who == "windows" else "2.5")]
    for p in sorted(m):
        e = m[p]
        line = "%s %o %d %s %s" % (e["kind"], e["perm"], e["size"], e["mtime"], esc(p))
        lines.append(line + (" -> " + esc(e["target"]) if e["kind"] == "l" else ""))
    return ("\n".join(lines) + "\n").encode()


class CheckImages(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.world = World(self.dir.name)

    def run_checks(self, rows=ROWS):
        t = corpus.Tally()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            counts = corpus.check_images(t, rows, self.world, self.world.programs(), self.dir.name)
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

    def test_the_snapshot_rows_pass_with_their_keys_and_fsck(self):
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

    def test_a_snapshot_row_fsck_rejects_fails(self):
        def flaw(who, args, imgs, a):
            return answer(1, err=b"subvolume points to missing snapshot") if args[0] == "fsck" else a
        self.world.flaw = flaw
        t, counts, _ = self.run_checks(rows=("snapshots",))
        self.assertEqual(counts["snapshot_rows"], 0)
        self.assertEqual(len(snapshot_failures(t)), 1)
        self.assertTrue(snapshot_failures(t)[0].startswith("snapshots: the oracle's fsck -n exited 1: "), t.failures)

    def test_a_snapshot_row_without_its_keys_fails(self):
        def flaw(who, args, imgs, a):
            return answer(0, a.stdout.replace(b"tree 2", b"tree 1")) if args[:3] == ["list", "-b", "snapshots"] else a
        self.world.flaw = flaw
        t, counts, _ = self.run_checks(rows=("snapshots",))
        self.assertEqual(counts["snapshot_rows"], 0)
        self.assertEqual(snapshot_failures(t), ["snapshots: no key in snapshots shows %r" % rb" tree 2 depth 0 "])

    def test_a_snapshot_row_unlike_its_subvolumes_golden_fails(self):
        def flaw(who, args, imgs, a):
            return answer(0, a.stdout.replace(b"/snaps/s1", b"/snaps/s9")) if who == "windows" and \
                args[0] == "subvolumes" else a
        self.world.flaw = flaw
        t, counts, _ = self.run_checks(rows=("snapshots",))
        self.assertEqual(counts["snapshot_rows"], 0)
        self.assertEqual(len(snapshot_failures(t)), 1, t.failures)
        self.assertTrue(snapshot_failures(t)[0].startswith(
            "snapshots: bcw subvolumes: exit 0 (native 0), not manifests/snapshots.subvolumes: "), t.failures)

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
            if who == "windows" and args[:2] == ["list", "-R"] and self.world.images[imgs[0]][0] == "casefold":
                a.stdout += b"f 644 1 1.0 extra\n"
            return a
        failures = self.flawed(flaw, list_match=6, casefold_rows=0)
        self.assertEqual(failures[:2], ["casefold: the listing differs from the native one",
                                        "casefold: paths differ from the generator: missing [], extra [b'extra']"])

    def test_a_read_that_writes_the_image(self):
        def flaw(who, args, imgs, a):
            if who == "native" and args[:2] == ["list", "-R"] and self.world.images[imgs[0]][0] == "compress-zstd":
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

    def test_the_passphrase_in_an_answer(self):
        def flaw(who, args, imgs, a):
            if who == "native" and a.returncode == Exit.OPEN:
                a.stderr += b" (you typed " + PASSPHRASE + b")"
            return a
        self.assertEqual(self.flawed(flaw, encrypted_rows=0), ["encrypted: the passphrase was printed"])

    def test_a_row_that_cannot_be_built_fails_alone(self):
        real = self.world.row

        def row(name):
            if name == "names":
                raise OSError("no space left")
            return real(name)
        self.world.row = row
        t, counts, _ = self.run_checks()
        self.assert_counts(counts, images=6, list_match=6, hash_match=6, show_super_match=6, images_unchanged=6,
                           refused_correctly=0)
        self.assertEqual(t.failures, ["names: OSError: no space left"])

    def test_no_output_limit_check_without_the_plain_row(self):
        t, counts, _ = self.run_checks(rows=("names",))
        self.assertEqual(counts["output_limited"], 0)
        self.assertIn("output limit: %s was not built" % corpus.images_of(
            "v1.40-plain", os.path.join(self.dir.name, "v1.40-plain"))[0], t.failures)

    def test_report_prints_the_first_failures(self):
        t = corpus.Tally()
        t.check(True, "fine")
        t.check(False, "broken")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(corpus.report(t, {"images": 3}), 1)
        self.assertEqual(out.getvalue(), "images 3, checks 2, passes 1\nFAIL: broken\n")


class CmdCheck(unittest.TestCase):
    def test_a_writer_row_without_the_writer_is_blocked_and_the_rest_checked(self):
        with tempfile.TemporaryDirectory() as work:
            world = World(work)
            results = os.path.join(work, "results.toml")
            with mock.patch.object(corpus, "Built", lambda *a, **k: world), \
                    mock.patch.object(corpus, "programs", lambda *a: world.programs()), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code = corpus.cmd_check(work, "oracle", "native", "bcw.exe", results,
                                        rows=("v1.40-plain", "compress-lz4"))
            with open(results) as f:
                text = f.read()
        self.assertEqual(code, 0)
        self.assertIn("compress-lz4   BLOCKED: no corpus writer given", out.getvalue())
        self.assertIn("\nblocked_rows = 1\n", text)
        self.assertIn("\nimages = 1\n", text)
        self.assertTrue(text.startswith("# Written by scripts/corpus/corpus.py; do not edit."))

    def test_a_fixture_row_without_the_fixture_is_blocked(self):
        self.assertEqual(corpus.blocked_rows(("snapshots", "compress-lz4", "names"), "", None),
                         {"snapshots": "no fixture writer given (crates/bcw-fixture)",
                          "compress-lz4": "no corpus writer given (scripts/corpus/build-writer.sh)"})
        self.assertEqual(corpus.blocked_rows(("snapshots", "compress-lz4"), "writer", "fixture"), {})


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
