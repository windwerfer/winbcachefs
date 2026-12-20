#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of superblock.py, scripts/winvm/qmp.py, scripts/real/harness/pty.py, fuzz/seed.py and
trees.py's ops files: synthetic superblocks, a stand-in QMP server and oracle; no device, no
format, no VM.

usage: python3 -I scripts/corpus/test_tools.py
"""

import contextlib
import importlib.util
import io
import json
import os
import socket
import struct
import sys
import tempfile
import textwrap
import threading
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python3 -I leaves it out

import superblock as sb  # noqa: E402
import trees  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "winvm"))
import qmp  # noqa: E402


def load(rel, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


harness_pty = load("../real/harness/pty.py", "harness_pty")  # not "pty": that is the standard module
seed = load("../../fuzz/seed.py", "fuzz_seed")

COPIES = [8, 2048]  # sectors: the copies at 4 KiB and at 1 MiB
SB_SIZE = (1 << 20) + 4096


def sb_bytes(crypt=True, csum=sb.CSUM_CRC32C_NONZERO, nr=2):
    """An image of SB_SIZE bytes with a superblock copy at each of COPIES: clean, two fields (the
    second the crypt field when @crypt), each checksum right."""
    d = bytearray(SB_SIZE)
    for o in (s * 512 for s in COPIES):
        struct.pack_into("<HH", d, o + sb.SB_VERSION, 1 << 10 | 20, 1 << 10 | 20)
        struct.pack_into("<I", d, o + sb.SB_U64S, 4)
        struct.pack_into("<Q", d, o + sb.SB_FLAGS0, csum << 2 | 2)
        struct.pack_into("<Q", d, o + sb.SB_FLAGS5, 0x1234)
        d[o + sb.SB_LAYOUT + sb.LAYOUT_NR] = nr
        for i, s in enumerate(COPIES):
            struct.pack_into("<Q", d, o + sb.SB_LAYOUT + sb.LAYOUT_OFFSETS + 8 * i, s)
        struct.pack_into("<II", d, o + sb.SB_FIELDS, 2, 1)
        struct.pack_into("<II", d, o + sb.SB_FIELDS + 16, 2, sb.SB_FIELD_CRYPT if crypt else 3)
        struct.pack_into("<I", d, o, sb.checksum(d, o))
    return d


class SuperblockFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.img = os.path.join(self.dir.name, "sb.img")

    def write(self, d):
        with open(self.img, "wb") as f:
            f.write(d)

    def read(self):
        with open(self.img, "rb") as f:
            return f.read()

    def assert_each_copy(self, check):
        d = self.read()
        for o in (s * 512 for s in COPIES):
            self.assertEqual(struct.unpack_from("<I", d, o)[0], sb.checksum(d, o))
            self.assertEqual(d[o + 4:o + sb.SB_VERSION], bytes(12))
            check(d, o)

    def test_crc32c_is_castagnoli(self):
        self.assertEqual(sb.crc32c(b"123456789"), 0xE3069283)
        self.assertEqual(sb.crc32c(b""), 0)

    def test_the_layout_and_the_fields(self):
        d = sb_bytes()
        self.assertEqual(sb.offsets(d), [4096, 1 << 20])
        self.assertEqual(sb.length(d, 4096), sb.SB_FIELDS + 32)
        self.assertEqual(sb.csum_type(d, 4096), sb.CSUM_CRC32C_NONZERO)
        self.write(d)
        self.assertEqual(sb.fields(self.img), {"version": 1044, "version_min": 1044, "clean": 1,
                                               "features": 0, "features_hi": 0})

    def test_a_layout_of_no_copies_is_refused(self):
        for nr in (0, 62):
            with self.assertRaisesRegex(ValueError, "lists %d copies" % nr):
                sb.offsets(sb_bytes(nr=nr))

    def test_set_version_rewrites_every_copy(self):
        self.write(sb_bytes())
        sb.set_version(self.img, 1, 40)
        self.assert_each_copy(lambda d, o: self.assertEqual(
            struct.unpack_from("<HH", d, o + sb.SB_VERSION), (1 << 10 | 40,) * 2))

    def test_set_version_incompat_keeps_the_low_flags(self):
        self.write(sb_bytes())
        sb.set_version_incompat(self.img, 1, 33)
        v = 1 << 10 | 33
        self.assert_each_copy(lambda d, o: self.assertEqual(
            struct.unpack_from("<Q", d, o + sb.SB_FLAGS5)[0], 0x1234 | v << 32 | v << 48))
        self.assertEqual(sb.fields(self.img)["version"], v)

    def test_clear_clean_leaves_the_checksum_type(self):
        self.write(sb_bytes())
        sb.clear_clean(self.img)
        self.assert_each_copy(lambda d, o: self.assertEqual(
            struct.unpack_from("<Q", d, o + sb.SB_FLAGS0)[0], sb.CSUM_CRC32C_NONZERO << 2))
        self.assertEqual(sb.fields(self.img)["clean"], 0)

    def test_set_feature_in_either_word(self):
        self.write(sb_bytes())
        sb.set_feature(self.img, 3)
        sb.set_feature(self.img, 70)
        f = sb.fields(self.img)
        self.assertEqual((f["features"], f["features_hi"]), (1 << 3, 1 << 6))
        self.assert_each_copy(lambda d, o: None)

    def test_set_scrypt_n_finds_the_crypt_field(self):
        self.write(sb_bytes())
        sb.set_scrypt_n(self.img, 14)
        self.assert_each_copy(lambda d, o: self.assertEqual(
            struct.unpack_from("<H", d, o + sb.SB_FIELDS + 16 + sb.CRYPT_KDF_FLAGS)[0], 14))

    def test_no_crypt_field_is_refused_and_nothing_is_written(self):
        d = sb_bytes(crypt=False)
        self.write(d)
        with self.assertRaisesRegex(ValueError, "no crypt field in the superblock at 4096"):
            sb.set_scrypt_n(self.img, 14)
        self.assertEqual(self.read(), d)

    def test_a_field_of_length_zero_ends_the_search(self):
        d = sb_bytes(crypt=False)
        for o in (s * 512 for s in COPIES):
            struct.pack_into("<I", d, o + sb.SB_FIELDS, 0)
            struct.pack_into("<I", d, o, sb.checksum(d, o))
        self.write(d)
        with self.assertRaisesRegex(ValueError, "no crypt field"):
            sb.set_scrypt_n(self.img, 14)

    def test_a_bad_checksum_or_another_type_is_refused(self):
        bad = sb_bytes()
        bad[(1 << 20) + 600] ^= 1  # inside the second copy
        for d in (bad, sb_bytes(csum=2)):
            self.write(d)
            with self.assertRaisesRegex(ValueError, "not a crc32c one this can rewrite"):
                sb.clear_clean(self.img)
            self.assertEqual(self.read(), d)


class FakeQemu:
    """A QMP server on a Unix socket: a greeting, an event before each reply, then one reply per
    command from @replies (command -> reply), every request kept."""
    def __init__(self, path, replies):
        self.requests, self.replies = [], replies
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(path)
        self.server.listen(1)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        conn, _ = self.server.accept()
        with conn, conn.makefile("rw", encoding="utf-8") as f:
            f.write(json.dumps({"QMP": {"version": {}}}) + "\n")
            f.flush()
            for line in f:
                req = json.loads(line)
                self.requests.append(req)
                reply = self.replies.get(req["execute"], {"return": {}})
                if reply is None:
                    return  # QEMU went away
                f.write(json.dumps({"event": "STOP"}) + "\n" + json.dumps(reply) + "\n")
                f.flush()

    def close(self):
        self.server.close()  # the thread is a daemon: a client left open must not hold the test


class Qmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "qmp.sock")

    def serve(self, replies=None):
        q = FakeQemu(self.path, replies or {})
        self.addCleanup(q.close)
        return q

    def main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            qmp.main(["qmp.py"] + argv)
        return out.getvalue()

    def test_a_command_and_its_arguments(self):
        q = self.serve({"query-status": {"return": {"status": "running"}}})
        self.assertEqual(self.main([self.path, "query-status", '{"x": 1}']), '{"status": "running"}\n')
        self.assertEqual(q.requests, [{"execute": "qmp_capabilities"},
                                      {"execute": "query-status", "arguments": {"x": 1}}])

    def test_an_error_reply_is_the_exit_message(self):
        self.serve({"stop": {"error": {"class": "GenericError", "desc": "not now"}}})
        with self.assertRaises(SystemExit) as e:
            self.main([self.path, "stop"])
        self.assertEqual(str(e.exception.code), "qmp: stop: not now")

    def test_a_closed_socket_is_an_error(self):
        self.serve({"quit": None})
        c = qmp.Qmp(self.path)
        self.addCleanup(c.sock.close)
        with self.assertRaisesRegex(ConnectionError, "QEMU closed the QMP socket"):
            c.run("quit")

    def test_keys_are_pressed_until_the_time_is_up(self):
        q = self.serve()
        with mock.patch.object(qmp, "KEY_INTERVAL", 0.01):
            self.assertEqual(self.main([self.path, "keys", "0.05", "ret"]), "")
        presses = q.requests[1:]
        self.assertGreaterEqual(len(presses), 2)
        self.assertEqual(presses[0], {"execute": "send-key",
                                      "arguments": {"keys": [{"type": "qcode", "data": "ret"}]}})

    def test_no_socket_and_the_usage(self):
        with self.assertRaises(SystemExit) as e:
            self.main([self.path, "query-status"])
        self.assertRegex(str(e.exception.code), r"^qmp: \[Errno")
        with self.assertRaises(SystemExit) as e:
            self.main([self.path])
        self.assertTrue(str(e.exception.code).startswith("A minimal QMP client"))


PROMPT = textwrap.dedent('''\
    import getpass, sys
    p = getpass.getpass("Passphrase: ")
    print("got %r" % p)
    sys.exit(3)
    ''')


class Pty(unittest.TestCase):
    def run_pty(self, code):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = harness_pty.main([sys.executable, "-I", "-c", code])
        return status, out.getvalue()

    def test_the_passphrase_is_typed_at_the_prompt_and_not_shown(self):
        status, shown = self.run_pty(PROMPT)
        self.assertEqual(status, 3)
        self.assertIn("Passphrase: ", shown)
        self.assertIn("got 'test-only passphrase'", shown)
        self.assertEqual(shown.count("test-only passphrase"), 1)  # the echo was off

    def test_without_a_prompt_nothing_is_typed(self):
        status, shown = self.run_pty("print('no question')")
        self.assertEqual((status, shown.replace("\r", "")), (0, "no question\n"))


ORACLE = textwrap.dedent('''\
    #!{python} -I
    import sys
    a = sys.argv[1:]
    if a[:2] == ["show-super", "-f"]:
        print("Journal:\\n  Buckets:  3-5")
    elif a[0] == "show-super":
        print("External UUID: x\\nBucket size:              64.0k\\nVersion: 1.20")
    elif a[0] == "list":
        node = {{"inodes": "1:0", "extents": "2:8", "dirents": "3:16"}}.get(a[2])
        if node:
            print("btree node u64s 4 written 8 min_key POS_MIN\\n  ptr: 0 0:%s gen 0" % node)
    ''')


class Seed(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.oracle = os.path.join(self.dir.name, "oracle")
        with open(self.oracle, "w") as f:
            f.write(ORACLE.format(python=sys.executable))
        os.chmod(self.oracle, 0o700)
        self.made = []

    def format_image(self, oracle, tree, img, killed=False):
        """An image as the oracle would leave it: the superblocks, and journal buckets 3 and 4 with
        sequence numbers 7 and 9."""
        self.made.append((oracle, os.listdir(tree), os.path.basename(img), killed))
        d = sb_bytes()
        for bucket, seq in ((3, 7), (4, 9)):
            struct.pack_into("<Q", d, bucket * 65536 + 24, seq)
        with open(img, "wb") as f:
            f.write(d)

    def test_every_region_and_its_seed(self):
        out = os.path.join(self.dir.name, "seeds")
        printed = io.StringIO()
        with mock.patch.object(seed, "format_image", self.format_image), contextlib.redirect_stdout(printed):
            self.assertEqual(seed.main([self.oracle, out]), 0)
        self.assertEqual([(m[2], m[3]) for m in self.made], [("clean.img", False), ("unclean.img", True)])
        self.assertEqual(sorted(self.made[0][1]), ["big.txt", "d0", "d1", "d2", "link", "random.bin"])
        self.assertEqual(len(self.made[1][1]), 8)  # gen_many's directories
        want = {"superblock": (4096, sb.SB_FIELDS + 32), "btree_node": (65536, 4096),
                "extent": (2 * 65536 + 8 * 512, 4096), "dirent": (3 * 65536 + 16 * 512, 4096),
                "journal": (4 * 65536, 65536)}
        for target, (offset, length) in want.items():
            with open(os.path.join(out, target + ".region")) as f:
                self.assertEqual(f.read(), "%d %d\n" % (offset, length))
            with open(os.path.join(out, target + ".img"), "rb") as f:
                image = f.read()
            with open(os.path.join(out, "corpus", target, "seed"), "rb") as f:
                self.assertEqual(f.read(), image[offset:offset + length])
        self.assertTrue(printed.getvalue().endswith("BCW_FUZZ_SEEDS=%s\n" % out))

    def test_no_node_of_a_btree_stops(self):
        img = os.path.join(self.dir.name, "x.img")
        with self.assertRaisesRegex(SystemExit, "seed: no snapshots node in"):
            seed.root_node(self.oracle, img, "snapshots")

    def test_the_usage(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(seed.main([]), 2)
        self.assertIn("Seed images for the fuzz targets", out.getvalue())


# crates/bcw-fixture's ops (crates/bcw-fixture/src/ops.rs): verb -> argument counts
FIXTURE_ARITY = {"subvol": (1,), "mkdir": (1,), "unlink": (1,), "rename": (2,), "touch": (3,), "snapshot": (2, 3)}


class OpsFile(unittest.TestCase):
    def ops(self, row):
        with tempfile.TemporaryDirectory() as d:
            trees.gen(row, row, d, row)
            with open(os.path.join(d, "ops.txt")) as f:
                return [line.split(" ") for line in f.read().splitlines()]

    def test_every_line_is_an_op_the_fixture_takes(self):
        for row in trees.OPS:
            for words in self.ops(row):
                with self.subTest(row=row, op=words):
                    self.assertIn(len(words) - 1, FIXTURE_ARITY[words[0]])
                    paths = words[1:2] if words[0] == "touch" else [w for w in words[1:] if w != "ro"]
                    self.assertTrue(all(w.startswith("/") for w in paths))
                    self.assertTrue(all(c.isprintable() and not c.isspace() for w in words for c in w))
                    if words[0] == "snapshot" and len(words) == 4:
                        self.assertEqual(words[3], "ro")

    def test_the_deep_row_chains_its_snapshots(self):
        snaps = [w for w in self.ops("snapshots-deep") if w[0] == "snapshot"]
        self.assertEqual(len(snaps), trees.DEEP_SNAPSHOTS)
        self.assertGreaterEqual(trees.DEEP_SNAPSHOTS, 70)  # 2 IDs each: past the 128-ID bitmap
        self.assertEqual(snaps[-1], ["snapshot", "/", "/snaps/g%02d" % trees.DEEP_SNAPSHOTS, "ro"])

    def test_a_name_with_a_space_or_a_backslash_is_escaped(self):
        self.assertEqual(trees.ops_text([(b"mkdir", b"/a b\\c")]), "mkdir /a\\x20b\\x5cc\n")


if __name__ == "__main__":
    unittest.main()
