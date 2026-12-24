#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of damage.py on small made-up images, and of corpus.py's checks that use its journal part, with
stand-in readers and a stand-in format. No Wine, no oracle.

usage: python3 -I scripts/corpus/test_damage.py
"""

import contextlib
import dataclasses
import io
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import corpus  # noqa: E402
import damage  # noqa: E402
from bti import superblock  # noqa: E402

UUID = 0x1122334455667788
KEYS, ROOT, LOG = damage.KEYS, damage.ROOT, damage.LOG


def item(kind, btree, level=0, u64s=1):
    return struct.pack("<HBBBxxx", u64s, btree, level, kind) + bytes(8 * u64s)


def key(offset, kind, value=b""):
    """An unpacked key, as the journal has them."""
    value += bytes(-len(value) % 8)
    return struct.pack("<BBBx16xIQQ", 5 + len(value) // 8, 1, kind, 0, offset, 4096) + value


def keys_item(btree, *held, level=0):
    held = b"".join(held)
    return struct.pack("<HBBBxxx", len(held) // 8, btree, level, KEYS) + held


LRU = keys_item(10, key(3, 26))


def made(name, inum):
    """The journal's items for a new file."""
    dirent = key(77, damage.DIRENT, struct.pack("<QB", inum, damage.DT_REG) + name + b"\0")
    return keys_item(damage.DIRENTS, dirent) + keys_item(damage.INODES, key(inum, 29, bytes(16))) + LRU


def root(sectors, node=1):
    """The journal's item for the root of the btree of inodes, the node @node, @sectors of it written."""
    held = key(0, 18, struct.pack("<QQHxxxxxx", 0, node, sectors))
    return struct.pack("<HBBBxxx", len(held) // 8, damage.INODES, 0, ROOT) + held


def btree_image():
    """An image with one node of btree 2, its last set of keys at 1024 and an empty one after that, and one of
    btree 9."""
    image = bytearray(64 << 10)
    struct.pack_into("<Q", image, 4096 + 40, UUID)
    for node, btree in ((8192, 2), (40960, 9)):
        struct.pack_into("<QQ", image, node + 16, UUID ^ damage.BTREE_NODE_MAGIC, btree)
        for at, u64s in ((node + 136, 3), (node + 512 + 16, 3), (node + 1024 + 16, 3), (node + 1536 + 16, 0)):
            struct.pack_into("<Q", image, at, 0xabcd00 + btree)
            struct.pack_into("<H", image, at + damage.SET_U64S, u64s)
    return image


def superblock_image():
    """An image with two superblock copies, each with a clean field (the roots of btrees 1 and 8) and an ext one."""
    image = bytearray(64 << 10)
    clean = bytes(16) + item(ROOT, 1) + item(ROOT, 8) + item(KEYS, 8)
    fields = b"".join(struct.pack("<II", 1 + len(f) // 8, kind) + f
                      for kind, f in ((damage.FIELD_CLEAN, clean), (damage.FIELD_EXT, bytes(120))))
    for o in (4096, 32768):
        layout = o + superblock.SB_LAYOUT
        image[layout + superblock.LAYOUT_NR] = 2
        struct.pack_into("<QQ", image, layout + superblock.LAYOUT_OFFSETS, 8, 64)
        struct.pack_into("<Q", image, o + superblock.SB_FLAGS0, superblock.CSUM_CRC32C_NONZERO << 2)
        struct.pack_into("<I", image, o + superblock.SB_U64S, len(fields) // 8)
        image[o + superblock.SB_FIELDS:o + superblock.SB_FIELDS + len(fields)] = fields
        struct.pack_into("<I", image, o, superblock.checksum(image, o))
    return image


def journal_image(entries, size=64 << 10):
    """An image with journal entries (seq, flush, last_seq, items) a block each from 16 KiB on."""
    image = bytearray(size)
    struct.pack_into("<Q", image, 4096 + 40, UUID)
    for i, (seq, flush, last_seq, held) in enumerate(entries):
        o = (4 + i) * 4096
        struct.pack_into("<QQIIIxxxxQ", image, o + damage.MAGIC, UUID ^ damage.JSET_MAGIC, seq, 0,
                         1 | (0 if flush else damage.NO_FLUSH), len(held) // 8, last_seq)
        image[o + damage.START:o + damage.START + len(held)] = held
        end = o + damage.START + len(held)
        struct.pack_into("<I", image, o, superblock.crc32c(image[o + damage.MAGIC:end]))
    return image


class Btrees(unittest.TestCase):
    def test_the_nodes_of_one_btree_are_changed(self):
        for change, at in ((damage.break_nodes, 8192), (damage.break_keys, 8192 + 1024 + 40)):
            before, image = btree_image(), btree_image()
            self.assertEqual(change(image, 2), 1)
            self.assertEqual([i for i in range(len(image)) if image[i] != before[i]], [at])
            self.assertEqual(change(btree_image(), 3), 0)

    def test_a_key_of_an_older_set_is_changed(self):
        before = btree_image()
        for back, at in ((0, 1024 + 16), (1, 512 + 16), (2, 136)):
            image = bytearray(before)
            self.assertEqual(damage.break_keys(image, 2, back), 1)
            self.assertEqual([i for i in range(len(image)) if image[i] != before[i]], [8192 + at + damage.SET_KEYS])
        self.assertEqual(damage.break_keys(image, 2, 3), 0)

    def test_where_the_extents_of_a_file_are(self):
        def extent(inum, end, sectors, compress, bucket, offset):
            return (b"u64s 7 type extent %d:%d:U32_MAX len %d ver 0  : durability: 1 \n"
                    b"  crc32: c_size 8 size 8 offset 0 nonce 0 csum crc32c 0:1  compress %s\n"
                    b"  ptr:  a.img 0:%d:%d gen 0\n" % (inum, end, sectors, compress, bucket, offset))
        listing = (extent(1, 8, 8, b"none", 3, 0) + extent(2, 8, 8, b"zstd", 4, 16) +
                   extent(2, 12, 4, b"incompressible", 5, 0))
        self.assertEqual(damage.extents(listing, 4096), [(0, 4096, 3 * damage.BUCKET, False)])
        self.assertEqual(damage.extents(listing, 12 * 512 - 1),
                         [(0, 4096, 4 * damage.BUCKET + 16 * 512, True), (4096, 6144, 5 * damage.BUCKET, False)])
        for text in (listing + extent(3, 8, 8, b"none", 9, 0), b""):
            with self.assertRaisesRegex(ValueError, "files end where"):
                damage.extents(text, 4096)

    def test_only_leaves_within_one_inode_number_are_changed(self):
        for level, first, last, want in ((0, 7, 7, 1), (0, 6, 7, 0), (1, 7, 7, 0)):
            image = btree_image()
            image[8192 + 24] |= level << 4
            struct.pack_into("<IQQIQQ", image, 8192 + damage.MIN_KEY, 1, 2, first, 3, 4, last)
            before = bytes(image)
            self.assertEqual(damage.break_later_leaves(image, 2), want)
            self.assertEqual([i for i, (a, b) in enumerate(zip(before, image)) if a != b], [8192] * want)
            image = bytearray(before)
            self.assertEqual(damage.break_later_leaves(image, 2, damage.MAGIC), want)
            self.assertEqual([i for i, (a, b) in enumerate(zip(before, image)) if a != b], [8192 + damage.MAGIC] * want)

    def test_only_nodes_above_the_leaves_are_changed(self):
        for keys, at in ((False, 8192), (True, 8192 + 1024 + 16 + damage.SET_KEYS)):
            image = btree_image()
            self.assertEqual(damage.break_above(image, 2, keys), 0)
            image[8192 + 24] |= 1 << 4
            before = bytes(image)
            self.assertEqual(damage.break_above(image, 2, keys), 1)
            self.assertEqual([i for i, (a, b) in enumerate(zip(before, image)) if a != b], [at])

    def test_an_inode_says_something_else(self):
        image, crc = bytearray(64 << 10), superblock.crc32c
        struct.pack_into("<Q", image, 4096 + 40, UUID)
        struct.pack_into("<QQ", image, 8192 + 16, UUID ^ damage.BTREE_NODE_MAGIC, damage.INODES)
        sets = ((8192, 8192 + 136), (8192 + 512, 8192 + 528))
        for csum, at in sets:
            struct.pack_into("<QQIHH", image, at, 0xabcd, 0, superblock.CSUM_CRC32C_NONZERO, 0, 4)
            struct.pack_into("<QQQ", image, at + 32, 1, 24, 12000)
            struct.pack_into("<I", image, csum, crc(image[csum + 16:at + 56]))
        self.assertEqual(damage.change_inodes(image, 23, 12000, new_sectors=1), 0)
        self.assertEqual(damage.change_inodes(image, 24, 12000, flags=damage.SECTORS_DIRTY, new_sectors=32), 2)
        self.assertEqual(damage.change_inodes(image, 32, 12000, new_size=5), 2)
        for csum, at in sets:
            self.assertEqual(struct.unpack_from("<QQQ", image, at + 32), (1 | 64, 32, 5))
            self.assertEqual(struct.unpack_from("<I", image, csum)[0], crc(image[csum + 16:at + 56]))
        image[8192] ^= 1
        with self.assertRaisesRegex(ValueError, "not a right crc32c"):
            damage.change_inodes(image, 32, 5)

    def test_a_dirent_s_inode_number_is_changed(self):
        before = btree_image()
        for at in (1000, 8192 + 600):  # in no node, and in one of the dirents; then a longer name, and a directory
            before[at:at + 16] = struct.pack("<QB", 4100, 8) + b"name\0\0\0"
        before[8192 + 700:8192 + 716] = struct.pack("<QB", 4101, 8) + b"name2\0\0"
        before[8192 + 800:8192 + 816] = struct.pack("<QB", 4102, 4) + b"name\0\0\0"
        image = bytearray(before)
        self.assertEqual(damage.break_dirent(image, b"name"), 1)
        self.assertEqual([i for i in range(len(image)) if image[i] != before[i]], [8192 + 605])
        self.assertEqual(struct.unpack_from("<Q", image, 8192 + 600)[0], 4100 | 1 << 40)

    def test_the_checksum_of_a_node_with_a_changed_dirent_stays_as_right_as_it_was(self):
        image, node = bytearray(64 << 10), 8192
        struct.pack_into("<Q", image, 4096 + 40, UUID)
        struct.pack_into("<QQ", image, node + 16, UUID ^ damage.BTREE_NODE_MAGIC, damage.DIRENTS)
        struct.pack_into("<QQIHH", image, node + 136, 0xabcd, 0, superblock.CSUM_CRC32C_NONZERO, 0, 4)
        image[node + 160:node + 174] = struct.pack("<QB", 4100, 8) + b"name\0"
        for wrong in (0, 1):
            struct.pack_into("<I", image, node, superblock.crc32c(image[node + 16:node + 192]) ^ wrong)
            self.assertEqual(damage.break_dirent(image, b"name"), 1)
            self.assertEqual(damage.key_checksum(image, node, node + 136), (node, node + 192, not wrong))

    def test_every_copy_of_a_sector_is_changed(self):
        sector = bytes(range(1, 129)) * 4
        before = bytearray(8 << 10)
        for at in (512, 4096, 6000):  # the last is no sector
            before[at:at + 512] = sector
        image = bytearray(before)
        self.assertEqual(damage.break_data(image, sector), 2)
        self.assertEqual([i for i in range(len(image)) if image[i] != before[i]], [512, 4096])

    def test_a_root_is_dropped_from_every_superblock_copy(self):
        image = superblock_image()
        self.assertEqual(damage.drop_root(image, 8), 2)
        for o in superblock.offsets(image):
            start = o + superblock.SB_FIELDS + damage.CLEAN_START
            self.assertEqual([(b, k) for _, b, _, k in damage.items(image, start, start + 48)],
                             [(1, ROOT), (8, LOG), (8, KEYS)])
            self.assertEqual(struct.unpack_from("<I", image, o)[0], superblock.checksum(image, o))
        self.assertEqual(damage.drop_root(image, 8), 0)

    def test_the_mark_is_one_more_bit(self):
        image = superblock_image()
        self.assertEqual((damage.mark_lost(image, 1), damage.mark_lost(image, 4)), (2, 2))
        at = image.index(struct.pack("<I", damage.FIELD_EXT), 4096 + superblock.SB_FIELDS) - 4
        self.assertEqual(struct.unpack_from("<Q", image, at + damage.EXT_LOST_DATA)[0], 1 << 1 | 1 << 4)

    def test_a_field_gets_8_bytes_more(self):
        before, image = superblock_image(), superblock_image()
        self.assertEqual(damage.lengthen_field(image, damage.FIELD_JOURNAL_V2), 0)
        self.assertEqual(image, before)
        self.assertEqual(damage.lengthen_field(image, damage.FIELD_CLEAN), 2)
        for o in superblock.offsets(image):
            self.assertEqual(superblock.length(image, o), superblock.length(before, o) + 8)
            (clean, _), (ext, kind) = damage.fields(image, o)
            (_, _), (old, _) = damage.fields(before, o)
            self.assertEqual((ext, kind), (old + 8, damage.FIELD_EXT))
            self.assertEqual(image[clean + 4:old] + bytes(8), before[clean + 4:old] + image[old:ext])
            self.assertEqual(image[ext:ext + 128], before[old:old + 128])
            self.assertEqual(struct.unpack_from("<I", image, o)[0], superblock.checksum(image, o))

    def test_another_checksum_type_is_refused(self):
        image = superblock_image()
        struct.pack_into("<Q", image, 4096 + superblock.SB_FLAGS0, 5 << 2)
        for change in (damage.mark_lost, damage.lengthen_field):
            with self.assertRaisesRegex(ValueError, "not a crc32c one"):
                change(image, 1)


class Journal(unittest.TestCase):
    def test_only_whole_entries_are_found(self):
        image = journal_image([(8, False, 0, b""), (7, True, 6, item(KEYS, 1)), (9, True, 9, b"")])
        image[6 * 4096] ^= 1
        self.assertEqual([(e.seq, e.at, e.flush, e.last_seq) for e in damage.entries(image)],
                         [(7, 5 * 4096, True, 6), (8, 4 * 4096, False, 0)])
        struct.pack_into("<I", image, 4 * 4096 + damage.FLAGS, 2)
        with self.assertRaisesRegex(ValueError, "entry 8: checksum type 2"):
            damage.entries(image)

    def test_a_replay_begins_where_the_flush_before_the_last_says(self):
        # 23 starts later: what is before that would be dropped, and 22 needs it
        image = journal_image([(20, False, 0, b""), (21, False, 0, b""), (22, True, 21, b""), (23, False, 0, b""),
                               (24, True, 23, b""), (25, False, 0, b"")])
        self.assertEqual([e.seq for e in damage.replaying_several(image)], [23, 24])
        self.assertEqual([(e.seq, e.last_seq) for e in damage.entries(image) if e.flush], [(22, 21), (24, 21)])

    def test_the_entry_not_replayed_is_older_than_all_that_are(self):
        image = journal_image([(n, n == 13, 12, b"") for n in range(10, 15)])
        self.assertEqual(damage.not_replayed(image).seq, 11)
        for few in ([(12, False, 0, b""), (13, True, 12, b"")], []):
            with self.assertRaisesRegex(ValueError, "no journal entry before"):
                damage.not_replayed(journal_image(few))

    def test_a_key_that_no_answer_needs_is_made_invalid(self):
        plain = keys_item(damage.INODES, key(5, 29))
        image = journal_image([(10, True, 10, made(b"f", 5)), (11, False, 0, made(b"g", 6)), (12, False, 0, plain),
                               (13, True, 13, made(b"h", 7))])
        whole = bytes(image)
        damage.drop_key(image)
        entry = damage.entries(image)[1]
        at = whole.index(LRU, entry.at) + 8
        self.assertEqual((entry.seq, entry.at < at < entry.end, whole[at], image[at]), (11, True, 5, 0))
        self.assertEqual({i for i, (a, b) in enumerate(zip(whole, image)) if a != b} - set(range(entry.at, entry.at + 4)), {at})
        with self.assertRaisesRegex(ValueError, "no journal entry has a key"):
            damage.drop_key(journal_image([(10, True, 10, plain), (11, True, 11, made(b"h", 7))]))

    def test_the_newest_flushed_entry_is_gone(self):
        for last, want in ((14, [(12, True), (14, False)]), (13, [(12, True), (14, False)])):  # 13's number is missing
            image = journal_image([(n, n in (12, 13), n, b"") for n in range(10, last + 1)])
            damage.missing_newest(image)
            self.assertEqual([(e.seq, e.flush) for e in damage.entries(image) if e.seq > 11], want)

    def test_a_journal_that_holds_too_little(self):
        def journal(seqs, flushes):
            return journal_image([(n, n in flushes, flushes.get(n, 0), b"" if n == nameless else made(b"f%d" % n, n))
                                  for n in seqs])
        nameless = 13
        self.assertTrue(damage.journal_will_do(journal(range(10, 16), {12: 11, 14: 14})))
        nameless = 14
        self.assertFalse(damage.journal_will_do(journal(range(10, 16), {13: 11, 14: 14})), "nothing new in 14")
        for what, seqs, flushes, usable in (
                ("one flush", range(10, 16), {14: 14}, False),
                ("no entry", (), {}, False),
                ("what the older flush needs is gone", (10, 12, 13, 14, 15), {12: 11, 14: 14}, False),
                ("one between them is gone", (10, 11, 12, 14, 15), {12: 11, 14: 14}, False),
                ("a killed writer's gap", (10, 11, 12, 13, 14, 16), {12: 11, 14: 14}, True),
                ("all are replayed", range(11, 16), {12: 11, 14: 11}, True)):
            with self.subTest(what):
                self.assertFalse(damage.journal_will_do(journal(seqs, flushes)))
                if not usable:
                    for change in (damage.replaying_several, damage.missing_newest):
                        with self.assertRaisesRegex(ValueError, "no two flushed journal entries"):
                            change(journal(seqs, flushes))

    def test_what_a_recovery_without_the_newest_entry_does_not_see(self):
        deleted = keys_item(damage.DIRENTS, key(78, 0, struct.pack("<QB", 9, 8) + b"no\0"))
        inner = keys_item(damage.DIRENTS, key(79, damage.DIRENT, struct.pack("<QB", 8, 8) + b"inner\0"), level=1)
        two = keys_item(damage.INODES, key(5, 29, bytes(8)), key(6, 29, bytes(24)), key(7, 29))
        image = journal_image([(11, False, 0, made(b"a", 1)), (12, True, 11, made(b"b", 2)),
                               (13, False, 0, made(b"c", 3) + deleted + inner), (14, True, 14, two + made(b"dd", 7)),
                               (15, False, 0, made(b"e", 10))])
        self.assertEqual(damage.left_out(image), ({b"c", b"dd"}, 2))

    def test_a_btree_not_written_since_the_newest_entry(self):
        def image(sectors, last_seq=6, node=1):
            return journal_image([(5, True, 5, root(8) + made(b"before", 1)),
                                  (6, True, last_seq, root(9) + made(b"one", 2) + made(b"two", 3) + root(sectors, node))])
        changed = image(12)
        self.assertEqual(damage.newest_names(changed), {b"one", b"two"})
        damage.not_written_since(changed, damage.INODES)
        self.assertEqual(damage.entries(changed), damage.entries(image(12)))  # its checksum is right
        newest = damage.entries(changed)[-1]
        said = [struct.unpack_from("<H", changed, at + damage.PTR_WRITTEN)[0]
                for at, _ in damage.roots(changed, newest, damage.INODES)]
        self.assertEqual(said, [8, 8])
        for wrong in (image(12, last_seq=5), image(12, node=2)):  # more is replayed; another node
            with self.assertRaises(ValueError):
                damage.not_written_since(wrong, damage.INODES)

    def test_a_btree_in_the_journal_alone(self):
        def of(*held, last_seq=3):
            return damage.unwritten(journal_image([(2, True, 2, item(KEYS, 5)), (3, True, 3, item(KEYS, 1)),
                                                   (4, True, last_seq, b"".join(held)),
                                                   (5, False, 0, item(ROOT, 1) + item(ROOT, 2))]))
        self.assertEqual(of(item(KEYS, 2)), {1, 2})
        self.assertEqual(of(item(KEYS, 2), last_seq=4), {2})
        self.assertEqual(of(item(KEYS, 2), item(ROOT, 1)), {2})
        self.assertEqual(of(item(KEYS, 2, level=1)), {1})
        self.assertEqual(damage.unwritten(bytes(64 << 10)), set())


WHOLE, OLDER = b"f 0644 1 1.5 a\nf 0644 1 1.5 b\n", b"f 0644 1 1.5 a\n"
DAMAGED = (b"bcw: the image is damaged: files may be missing or wrong. What was read is still there.\n"
           b"bcw: Keep the original image unchanged; to repair it, do. (Damaged: journal entries: 1)\n")
REPAIRED = DAMAGED.replace(b"journal entries: 1", b"the journal or a btree root, see above")
TORN = b"bcw: note: the last changes before a crash or power cut were incomplete and are left out.\n"


def reply(code, out, err=b""):
    return corpus.Answer(code, out, err, corpus.sha(out), {})


def good_reader(args, imgs, key=b"", timeout=600, **places):
    """list -R as bcw answers it, by the journal of the image."""
    with open(imgs[0], "rb") as f:
        image = f.read()
    whole = {e.seq: e for e in damage.entries(image)}
    if args == corpus.EXPORT:
        return corpus.Answer(6, b"", DAMAGED, corpus.sha(b""), {corpus.SKIPPED: "1"})
    if 13 not in whole:
        return reply(0, OLDER, TORN)
    if any(not image[at + 8] for e in whole.values() for at, _, _, kind in damage.items(image, e.at + damage.START, e.end)):
        return reply(6, WHOLE, REPAIRED)
    return reply(0, WHOLE) if set(range(whole[13].last_seq, 13)) <= set(whole) else reply(6, WHOLE, DAMAGED)


class CheckJournal(unittest.TestCase):
    def check(self, windows=good_reader, native=good_reader):
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "unclean.img")
            with open(img, "wb") as f:
                f.write(journal_image([(n, n in (12, 13), 11 if n == 12 else 13, made(b"b", 2) if n == 13 else LRU)
                                       for n in range(10, 15)]))
            t = corpus.Tally()
            with contextlib.redirect_stdout(io.StringIO()) as out:
                good = corpus.check_journal(t, img, corpus.Programs(None, native, windows, False), d)
        self.assertEqual(out.getvalue(), "lost-journal   %s\n" % ("ok" if good else "FAIL"))
        self.assertEqual(t.checks, 16)
        return good, t.failures

    def test_a_reader_that_notices(self):
        self.assertEqual(self.check(), (True, []))

    def flawed(self, was, now):
        """What is said of a bcw.exe, then of a native bcw, that answers @now where a good one answers @was."""
        def reader(args, imgs, *a, **kw):
            got = good_reader(args, imgs)
            return now if args == corpus.LIST and (got.returncode, got.stderr) == was else got
        said = []
        for kw in ({"windows": reader}, {"native": reader}):
            good, failures = self.check(**kw)
            self.assertFalse(good)
            said += failures
        return said

    def test_each_flaw_of_either_reader_is_a_failure(self):
        damaged, torn = (6, DAMAGED), (0, TORN)
        for was, now, want in (
                (damaged, reply(0, WHOLE), "journal: a replayed entry wrong: %s: exit 0, want 6; answer as undamaged"),
                (damaged, reply(0, WHOLE, DAMAGED), "journal: a replayed entry wrong: %s: exit 0, want 6"),
                (damaged, reply(6, WHOLE), "journal: a replayed entry wrong: %s: exit 6, want 6"),
                (damaged, reply(6, OLDER, DAMAGED), "journal: a replayed entry wrong: %s: exit 6, want 6; answer of the"),
                (torn, reply(0, OLDER), "journal: the newest entry%s wrong: %%s: exit 0, want 0; answer of the state"),
                (torn, reply(0, b"", TORN), "journal: the newest entry%s wrong: %%s: exit 0, want 0; answer another"),
                (torn, reply(0, WHOLE, TORN), "journal: the newest entry%s wrong: %%s: exit 0, want 0; answer as und"),
                (torn, reply(0, OLDER.replace(b"1.5", b"1.6"), TORN),
                 "journal: the newest entry%s wrong: %%s: exit 0, want 0; answer another"),
                (torn, reply(6, OLDER, DAMAGED), "journal: the newest entry%s wrong: %%s: exit 6, want 0")):
            wants = [want % what for what in ("", "'s header")] if was == torn else [want]
            failures = self.flawed(was, now)
            self.assertEqual(len(failures), 2 * len(wants), failures)
            for f, start in zip(failures, [w % who for who in ("bcw.exe", "native") for w in wants]):
                self.assertTrue(f.startswith(start), f)

    def test_no_file_is_trusted_after_a_damaged_entry_was_replayed(self):
        for files in ({b"a": "1", corpus.SKIPPED: "1"}, {}):
            def reader(args, imgs, *a, **kw):
                got = good_reader(args, imgs)
                return got if args == corpus.LIST else dataclasses.replace(got, files=files)
            good, failures = self.check(native=reader)
            self.assertFalse(good)
            self.assertEqual([f.split(" and no file")[0] for f in failures],
                             ["journal: %s wrong: export: native: exit 6, want 6" % what
                              for what in ("a replayed entry", "a key in a replayed entry")])

    def test_the_state_before(self):
        def before(text, names=(b"b",), others=0):
            return corpus.state_before(reply(0, text), reply(0, WHOLE), set(names), others)
        changed = OLDER.replace(b"1.5", b"1.6")
        self.assertTrue(before(OLDER))
        self.assertTrue(before(changed, others=1))
        self.assertFalse(before(changed))
        self.assertFalse(before(OLDER, names=(b"b", b"c")), "the undamaged listing lacks c")
        self.assertFalse(before(OLDER.replace(b" a", b" d/a")))

    def test_an_alarm_on_an_undamaged_or_unused_entry_is_a_failure(self):
        for answer in (reply(6, WHOLE, DAMAGED), reply(0, WHOLE, TORN)):
            failures = self.flawed((0, b""), answer)
            for what in ("nothing", "an entry not replayed"):
                self.assertTrue(any(f.startswith("journal: %s wrong: bcw.exe" % what) for f in failures), failures)


class UsableUnclean(unittest.TestCase):
    """An unclean image whose journal holds too little is built again, and no reader is asked."""
    GOOD = journal_image([(n, n in (12, 13), n, made(b"f", n)) for n in range(10, 15)])
    POOR = journal_image([(n, n == 13, n, b"") for n in range(10, 15)])

    def chosen(self, *images):
        """Which of @images is taken: the first is there, each other what the next build makes."""
        built = []

        def bti_out(*args):
            self.assertEqual((args[0], args[3:]), ("build", ("--row", "unclean", "--bcachefs-bin", "oracle")))
            os.makedirs(os.path.join(args[2], "unclean"))
            built.append(args[2])
            with open(os.path.join(args[2], "unclean", "unclean.img"), "wb") as f:
                f.write(images[len(built)])
        with tempfile.TemporaryDirectory() as d, mock.patch.object(corpus, "bti_out", bti_out), \
                mock.patch.object(corpus, "UNCLEAN_TRIES", 3):
            first = os.path.join(d, "a.img")
            with open(first, "wb") as f:
                f.write(images[0])
            with open(corpus.usable_unclean(corpus.Program(["oracle"]), first, d), "rb") as f:
                self.assertEqual(f.read(), self.GOOD)
        return len(built)

    def test_the_first_that_will_do_is_taken(self):
        self.assertEqual(self.chosen(self.GOOD), 0)
        self.assertEqual(self.chosen(self.POOR, self.POOR, self.GOOD), 2)

    def test_none_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "no journal of 3 unclean images will do"):
            self.chosen(*[self.POOR] * 4)


EARLY = [(4, True, 4, item(KEYS, 1) + item(KEYS, 4) + item(ROOT, 4))]
LATE = [(4, True, 4, item(KEYS, 1) + item(ROOT, 1))]


class Format:
    """The oracle's `format`: leaves @image, and ends at once or not before it is killed."""
    def __init__(self, image, ends=False):
        self.image, self.ends = bytes(image), ends

    def command(self, args, imgs):
        assert args == ["format", corpus.IMGS]
        code = "import sys, time; open(sys.argv[1], 'r+b').write(sys.stdin.buffer.read()); time.sleep(%d)"
        with open(imgs[0] + ".src", "wb") as f:
            f.write(self.image)
        return [sys.executable, "-I", "-c", code.replace("sys.stdin.buffer", "open(sys.argv[1] + '.src', 'rb')")
                % (0 if self.ends else 60), imgs[0]]


class CheckEarly(unittest.TestCase):
    def check(self, answers, fmt=None):
        t = corpus.Tally()
        oracle = fmt or Format(journal_image(EARLY))
        readers = [lambda *a, answer=answer, **kw: answer for answer in answers]
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            good = corpus.check_early(t, corpus.Programs(oracle, readers[1], readers[0], False), d, images=1)
        return good, t.failures

    def test_no_damage_may_be_said(self):
        fine, alarm = reply(0, b"", b"log\n"), reply(6, b"", b"log\n" + DAMAGED)
        self.assertEqual(self.check((fine, fine)), (True, []))
        for answers in ((alarm, fine), (fine, alarm), (fine, reply(0, b"", b"log\n" + TORN))):
            good, failures = self.check(answers)
            self.assertFalse(good)
            self.assertTrue(failures[0].startswith("killed early, inodes in the journal alone: exit "), failures)

    def test_a_format_that_is_never_caught_is_an_error(self):
        with mock.patch.object(corpus, "EARLY_TRIES", 2), self.assertRaisesRegex(RuntimeError, "no format of 2"):
            self.check((None, None), Format(journal_image(LATE), ends=True))


UNPLUGGED_LIST = b"".join(b"d 0755 0 1.000000000 %s\n" % path for path in sorted(corpus.FOUND))


class CheckUnplugged(unittest.TestCase):
    """With a stand-in for bc-fixture that leaves a journal with every name in it, and runs on or ends."""
    def check(self, answer, fsck=0, first=0, ends=False, replays=5, recovered=UNPLUGGED_LIST):
        t = corpus.Tally()
        held = b"".join(made(name, i + 1) for i, name in enumerate(sorted(corpus.CHANGED)))

        def native(args, imgs, *a, **places):
            return reply(0, recovered) if "recovered" in imgs[0] else answer
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            img, writer = os.path.join(d, "unplugged.img"), os.path.join(d, "fixture")
            with open(img, "wb") as f:
                f.write(journal_image([(4, True, 4, root(8)), (5, True, replays, root(9) + (b"" if ends else held))]))
            with open(writer, "w") as f:  # the first session has few ops
                f.write("#!/bin/sh\n[ $(wc -l < $2) -gt 100 ] || exit %d\n%s\n" % (first, "" if ends else "exec sleep 60"))
            os.chmod(writer, 0o755)
            p = corpus.Programs(lambda args, imgs: reply(fsck, b""), native, lambda *a, **places: answer, False)
            with mock.patch.object(corpus, "format_own", lambda *a: [img]):
                good = corpus.check_unplugged(t, p, d, writer)
        return good, t.failures

    def test_the_answer_must_be_the_recovered_one(self):
        self.assertEqual(self.check(reply(0, UNPLUGGED_LIST)), (True, []))
        old = UNPLUGGED_LIST.replace(b"1.0", b"0.0", 1)
        for wrong in (reply(0, old), reply(6, UNPLUGGED_LIST), reply(0, b"")):
            good, failures = self.check(wrong)
            self.assertFalse(good)
            self.assertTrue(failures[0].startswith("unplugged: list"), failures[0])

    def test_a_recovery_that_fails_or_lacks_the_changes_proves_nothing(self):
        self.assertIn("unplugged: fsck: exit 4", self.check(reply(0, UNPLUGGED_LIST), fsck=4)[1][0])
        self.assertIn("not there: [b'd/after'", self.check(reply(0, b""), recovered=b"")[1][0])

    def test_no_image_is_an_error(self):
        with mock.patch.object(corpus, "UNPLUG_TRIES", 2):
            for case, error in ((dict(ends=True), "2 killed writers will do: the writer ended"),
                                (dict(replays=4), "2 killed writers will do: journal entry 5"),
                                (dict(first=3), "bc-fixture exited 3")):
                with self.assertRaisesRegex(RuntimeError, error):
                    self.check(reply(0, UNPLUGGED_LIST), **case)


if __name__ == "__main__":
    unittest.main()
