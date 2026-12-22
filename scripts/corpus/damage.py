# SPDX-License-Identifier: GPL-2.0
"""What corpus.py changes in a corpus image, a bytearray, for its checks of lost data: a btree's nodes, its root,
the superblock's mark of lost data, the journal. Offsets are bcachefs-tools fs/format.rs's. Only
crc32c_nonzero (the default) is made again; any other checksum type is refused, not guessed.
"""

import struct
import typing

from bti import superblock
from bti.superblock import CSUM_CRC32C_NONZERO, SB_OFFSET, crc32c

SB_UUID = 40  # the internal one, which the magics are made from
FIELD_CLEAN, FIELD_EXT = 6, 13  # superblock fields
CLEAN_START, EXT_LOST_DATA = 24, 88  # in them: the first item; the btrees that lost data, a bit each
BTREE_NODE_MAGIC, BTREE_NODE = 0x90135c78b99e07f5, 64 << 10  # bytes, the default size
JSET_MAGIC = 0x245235c1a3625032
CSUM, MAGIC, SEQ, FLAGS, U64S, LAST_SEQ, START = 0, 16, 24, 36, 40, 48, 56
NO_FLUSH = 1 << 5
DIRENTS, DT_REG = 2, 8  # the btree; a dirent's type, which its inode number is before and its name after
KEYS, ROOT, LOG = 0, 1, 9  # types of a journal entry's items, and of the clean field's


def nodes(image, number):
    """Where each node of btree @number starts."""
    uuid, = struct.unpack_from("<Q", image, SB_OFFSET + SB_UUID)
    magic = struct.pack("<Q", uuid ^ BTREE_NODE_MAGIC)
    for node in range(0, len(image) - 4096 + 1, 4096):
        if image[node + 16:node + 24] == magic:
            flags, = struct.unpack_from("<Q", image, node + 24)
            if flags & 0xf | (flags >> 9 & 0xffff) << 4 == number:
                yield node


def break_nodes(image, number):
    """The checksum of every node of btree @number made wrong; how many."""
    found = list(nodes(image, number))
    for node in found:
        image[node] ^= 1
    return len(found)


def break_keys(image, number):
    """The size of a key in every node of btree @number made wrong; how many."""
    found = list(nodes(image, number))
    for node in found:
        # the first key of the last set of keys: the sets have the node's sequence number, a checksum before it
        seq = image[node + 136:node + 144]
        image[max(b for b in range(node, node + BTREE_NODE, 512) if image[b + 16:b + 24] == seq) + 40] ^= 1
    return len(found)


def break_dirent(image, name):
    """The inode number in every dirent @name, bytes, of a file made one that no inode has; how many."""
    entry, changed = bytes([DT_REG]) + name + bytes(1), 0
    for node in nodes(image, DIRENTS):
        at = image.find(entry, node, node + BTREE_NODE)
        while at >= 0:
            image[at - 3] ^= 1  # one of the 8 bytes before the type: bit 40
            changed += 1
            at = image.find(entry, at + 1, node + BTREE_NODE)
    return changed


def break_data(image, sector):
    """A bit of every copy in @image of @sector, 512 bytes of a file, flipped; how many."""
    changed, at = 0, image.find(sector)
    while at >= 0:
        if at % 512 == 0:
            image[at] ^= 1
            changed += 1
        at = image.find(sector, at + 1)
    return changed


def change_fields(image, kind, change):
    """@change(where it starts, where it ends) for the field @kind of every superblock copy, the checksums made
    again; the sum of what it returns."""
    changed = 0
    for o in superblock.offsets(image):
        if superblock.csum_type(image, o) != CSUM_CRC32C_NONZERO:
            raise ValueError("superblock at %d: not a crc32c one" % o)
        at, end = o + superblock.SB_FIELDS, o + superblock.length(image, o)
        while at < end:
            u64s, this = struct.unpack_from("<II", image, at)
            if not u64s:
                break
            if this == kind:
                changed += change(at, at + 8 * u64s)
            at += 8 * u64s
        struct.pack_into("<I", image, o, superblock.checksum(image, o))
    return changed


def items(image, at, end):
    """(where, btree, level, type) of each item with something in it from @at to @end."""
    while at + 8 <= end:
        u64s, btree, level, kind = struct.unpack_from("<HBBB", image, at)
        if u64s:
            yield at, btree, level, kind
        at += 8 + 8 * u64s


def drop_root(image, number):
    """The root of btree @number made an item fs/ skips, in the clean field: a clean image's roots are there; how
    many."""
    def change(at, end):
        roots = [i for i, btree, _, kind in items(image, at + CLEAN_START, end) if (btree, kind) == (number, ROOT)]
        for i in roots:
            image[i + 4] = LOG
        return len(roots)
    return change_fields(image, FIELD_CLEAN, change)


def mark_lost(image, number):
    """Btree @number marked as having lost data, as an open for writing marks it until a repair; in how many places."""
    def change(at, _):
        lost, = struct.unpack_from("<Q", image, at + EXT_LOST_DATA)
        struct.pack_into("<Q", image, at + EXT_LOST_DATA, lost | 1 << number)
        return 1
    return change_fields(image, FIELD_EXT, change)


class Entry(typing.NamedTuple):
    seq: int
    at: int  # in bytes
    end: int
    flush: bool
    last_seq: int


def entries(image):
    """The whole entries in @image with a right checksum, by sequence number; of two with the same one, the first."""
    uuid, = struct.unpack_from("<Q", image, SB_OFFSET + SB_UUID)
    magic, found = struct.pack("<Q", uuid ^ JSET_MAGIC), {}
    at = image.find(magic)
    while at >= 0:
        o = at - MAGIC
        if o % 512 == 0:
            seq, _, flags, u64s = struct.unpack_from("<QIII", image, o + SEQ)
            end = o + START + 8 * u64s
            if flags & 0xf != CSUM_CRC32C_NONZERO:
                raise ValueError("journal entry %d: checksum type %d, not crc32c" % (seq, flags & 0xf))
            if end <= len(image) and struct.unpack_from("<I", image, o)[0] == crc32c(image[o + MAGIC:end]):
                last_seq, = struct.unpack_from("<Q", image, o + LAST_SEQ)
                found.setdefault(seq, Entry(seq, o, end, not flags & NO_FLUSH, last_seq))
        at = image.find(magic, at + 1)
    return [found[seq] for seq in sorted(found)]


def flushed(image, entry, last_seq):
    """@entry of @image, a bytearray, made one that recovery can start from: flushed, and saying that the
    journal is to be replayed from entry @last_seq on."""
    flags, = struct.unpack_from("<I", image, entry.at + FLAGS)
    struct.pack_into("<I", image, entry.at + FLAGS, flags & ~NO_FLUSH)
    struct.pack_into("<Q", image, entry.at + LAST_SEQ, last_seq)
    struct.pack_into("<I", image, entry.at + CSUM, crc32c(image[entry.at + MAGIC:entry.end]))


def unflushed(image, entry):
    """@entry of @image, a bytearray, made one that was not flushed, which recovery leaves out."""
    flags, = struct.unpack_from("<I", image, entry.at + FLAGS)
    struct.pack_into("<I", image, entry.at + FLAGS, flags | NO_FLUSH)
    struct.pack_into("<I", image, entry.at + CSUM, crc32c(image[entry.at + MAGIC:entry.end]))


def break_checksum(image, entry):
    image[entry.at + CSUM] ^= 1


def break_header(image, entry):
    """@entry's magic is wrong: fs/ takes it for empty space."""
    image[entry.at + MAGIC] ^= 1


def replay_start(found, entry):
    """Where a replay up to @entry, one of the entries @found, has to begin: at the last_seq of the newest one flushed
    by then, or the oldest there is. What is before that is in the btrees; without a later one keys are missing."""
    oldest = entry.seq
    seqs = {e.seq for e in found}
    while oldest - 1 in seqs:
        oldest -= 1
    return max([oldest] + [e.last_seq for e in found if e.flush and e.seq <= entry.seq])


def newest_flushed(found):
    """The number in @found of the newest flushed entry."""
    return max((i for i, e in enumerate(found) if e.flush), default=0)


def replaying_three(image):
    """@image, a bytearray of an unclean image, made to replay the last three entries up to its newest flushed
    one, which are returned; should the newest be unreadable, all up to the first of the three are replayed. No entry
    may name a later start than another: fs/ drops what is before the latest, even if a wrong checksum says it."""
    found = entries(image)
    end = newest_flushed(found) + 1
    last = found[max(end - 3, 0):end]
    if len(last) < 3 or last[2].seq - last[0].seq != 2:
        raise ValueError("no three journal entries in a row: %s" % [e.seq for e in found])
    start = replay_start(found, last[0])
    flushed(image, last[0], start)
    unflushed(image, last[1])
    flushed(image, last[2], start)
    return last


def not_replayed(image):
    """The newest entry of an unclean @image that is older than all its recovery replays."""
    found = entries(image)
    start = found[newest_flushed(found)].last_seq if found else 0
    older = [e for e in found if e.seq < start]
    if not older:
        raise ValueError("no journal entry before %d: %s" % (start, [e.seq for e in found]))
    return older[-1]


def missing_newest(image):
    """@image, a bytearray of an unclean image, made to replay up to the entry before its newest flushed one: that
    one has no header any more, and the next was never flushed. Without a next one, all three are one older."""
    found = entries(image)
    at = min(newest_flushed(found), len(found) - 2)
    three = found[max(at - 1, 0):at + 2]
    if len(three) < 3 or three[2].seq - three[0].seq != 2:
        raise ValueError("no three journal entries in a row: %s" % [e.seq for e in found])
    flushed(image, three[0], replay_start(found, three[0]))
    break_header(image, three[1])
    unflushed(image, three[2])


def btrees(image, entry, kind):
    """The btrees that @entry of @image has an item of type @kind for: KEYS, those of the leaves; or ROOT."""
    return {btree for _, btree, level, this in items(image, entry.at + START, entry.end)
            if this == kind and (kind == ROOT or not level)}


def unwritten(image):
    """The btrees of @image that recovery finds in the journal alone, no root of theirs being written yet."""
    found = entries(image)
    newest = next((e for e in reversed(found) if e.flush), None)
    if newest is None:
        return set()
    keys = [btrees(image, e, KEYS) for e in found if newest.last_seq <= e.seq <= newest.seq]
    return set().union(*keys) - btrees(image, newest, ROOT)
