# SPDX-License-Identifier: GPL-2.0
"""What corpus.py changes in a corpus image, a bytearray, for its checks of lost data: a btree's nodes, its root,
the superblock's mark of lost data, the journal. Offsets are bcachefs-tools fs/format.rs's. Only
crc32c_nonzero (the default) is made again; any other checksum type is refused, not guessed.
"""

import re
import struct
import typing

from bti import superblock
from bti.superblock import CSUM_CRC32C_NONZERO, SB_OFFSET, crc32c

SB_UUID = 40  # the internal one, which the magics are made from
FIELD_CLEAN, FIELD_JOURNAL_V2, FIELD_EXT = 6, 9, 13  # superblock fields
CLEAN_START, EXT_LOST_DATA = 24, 88  # in them: the first item; the btrees that lost data, a bit each
BTREE_NODE_MAGIC, BTREE_NODE = 0x90135c78b99e07f5, 64 << 10  # bytes, the default size
JSET_MAGIC = 0x245235c1a3625032
CSUM, MAGIC, SEQ, FLAGS, U64S, LAST_SEQ, START = 0, 16, 24, 36, 40, 48, 56
NO_FLUSH = 1 << 5
SET_U64S, SET_KEYS = 22, 24  # in a set of keys: how long they are; the first one, which starts with its size
SECTORS_DIRTY = 1 << 6  # an inode's flag: its count of sectors is not to be believed
INODES, DIRENTS, DT_REG = 1, 2, 8  # btrees; a dirent's type, which its inode number is before and its name after
UNSEEN = (10, 11, 12, 13, 20)  # btrees for writing only: lru, freespace, need_discard, backpointers, accounting
KEY_TYPE, KEY_OFFSET, KEY_VALUE, DIRENT = 2, 24, 40, 10  # in an unpacked key; the type of a dirent's
PTR_WRITTEN = 16  # in a pointer to a node: how many of its sectors are
MIN_KEY, MAX_KEY = 32, 52  # of a node: snapshot, offset and inode number, 4, 8 and 8 bytes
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


def break_above(image, number, keys):
    """Every node of btree @number above its leaves damaged: with @keys the size of the first key of its last set,
    else the checksum; how many."""
    found = [node for node in nodes(image, number) if struct.unpack_from("<Q", image, node + 24)[0] >> 4 & 0xf]
    for node in found:
        image[key_sets(image, node)[-1] + SET_KEYS if keys else node] ^= 1
    return len(found)


def key_sets(image, node):
    """Where each set of keys of @node that has any starts, the first written first."""
    seq = image[node + 136:node + 144]
    # each has the node's sequence number, all but the first with a checksum before it
    starts = [node + 136] + [b + 16 for b in range(node + 512, node + BTREE_NODE, 512) if image[b + 16:b + 24] == seq]
    return [at for at in starts if struct.unpack_from("<H", image, at + SET_U64S)[0]]


def break_keys(image, number, back=0):
    """The size of a key in every node of btree @number made wrong, the first one of its set @back before the last;
    how many. The loss of a key that is in another set too changes nothing."""
    changed = 0
    for node in nodes(image, number):
        starts = key_sets(image, node)
        if back < len(starts):
            image[starts[-1 - back] + SET_KEYS] ^= 1
            changed += 1
    return changed


def key_checksum(image, node, at):
    """Where the checksum of the set of keys at @at in @node is, where the set ends, and whether that is a right crc32c."""
    kind, = struct.unpack_from("<I", image, at + 16)
    # the first set's checksum is the node's, and has its header in it
    csum = node if at == node + 136 else at - 16
    end = at + SET_KEYS + 8 * struct.unpack_from("<H", image, at + SET_U64S)[0]
    return csum, end, (kind & 0xf == CSUM_CRC32C_NONZERO
                       and struct.unpack_from("<I", image, csum)[0] == crc32c(image[csum + 16:end]))


def change_inodes(image, sectors, size, flags=0, new_sectors=None, new_size=None):
    """Every inode of @size bytes that counts @sectors made one with what is given of the rest, @flags added, the
    checksums of their sets of keys made again; how many."""
    old, changed = struct.pack("<QQ", sectors, size), 0
    values = struct.pack("<QQ", sectors if new_sectors is None else new_sectors, size if new_size is None else new_size)
    for node in nodes(image, INODES):
        for at in key_sets(image, node):
            csum, end, right = key_checksum(image, node, at)
            if not right:
                raise ValueError("keys at %d: not a right crc32c checksum" % at)
            found = image.find(old, at + SET_KEYS, end)
            while found >= 0:
                before, = struct.unpack_from("<Q", image, found - 8)
                struct.pack_into("<Q", image, found - 8, before | flags)
                image[found:found + 16] = values
                changed += 1
                found = image.find(old, found + 16, end)
            struct.pack_into("<I", image, csum, crc32c(image[csum + 16:end]))
    return changed


def break_dirent(image, name):
    """The inode number in every dirent @name, bytes, of a file made one that no inode has; how many. The checksums that
    were right are made again: it is the file that is damaged, not the node with its name."""
    entry, changed = bytes([DT_REG]) + name + bytes(1), 0
    for node in nodes(image, DIRENTS):
        sums = [key_checksum(image, node, at) for at in key_sets(image, node)]
        right = [(csum, end) for csum, end, was_right in sums if was_right]
        at = image.find(entry, node, node + BTREE_NODE)
        while at >= 0:
            image[at - 3] ^= 1  # one of the 8 bytes before the type: bit 40
            changed += 1
            at = image.find(entry, at + 1, node + BTREE_NODE)
        for csum, end in right:
            struct.pack_into("<I", image, csum, crc32c(image[csum + 16:end]))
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


class Extent(typing.NamedTuple):
    start: int  # in the file, in bytes
    end: int
    at: int  # in the image
    compressed: bool


BUCKET = 64 << 10  # bytes, of a 64 MiB image
EXTENT = re.compile(rb"type extent (\d+):(\d+):\S+ len (\d+) .*\n.* compress (\S+)\n +ptr: .* 0:(\d+):(\d+) gen")


def extents(listing, size):
    """The extents of the file of @size bytes, by upstream's `list -b extents` of an image: @listing. No other may end in
    the same sector."""
    files = {}
    for inum, end, sectors, compress, bucket, offset in EXTENT.findall(listing):
        start = 512 * (int(end) - int(sectors))
        files.setdefault(inum, []).append(Extent(start, 512 * int(end), int(bucket) * BUCKET + 512 * int(offset),
                                                 compress not in (b"none", b"incompressible")))
    found = [e for e in files.values() if e[-1].end == (size + 511) // 512 * 512]
    if len(found) != 1:
        raise ValueError("%d files end where one of %d bytes does" % (len(found), size))
    return found[0]


def break_later_leaves(image, number, field=CSUM):
    """The checksum made wrong of every leaf of btree @number that begins and ends within the keys of one inode number, so
    that it is not the first leaf with any of them; with @field MAGIC the magic, so that it cannot be read; how many."""
    found = [node for node in nodes(image, number) if not struct.unpack_from("<Q", image, node + 24)[0] >> 4 & 0xf
             and struct.unpack_from("<Q", image, node + MIN_KEY + 12) == struct.unpack_from("<Q", image, node + MAX_KEY + 12)]
    for node in found:
        image[node + field] ^= 1
    return len(found)


def fields(image, o):
    """(where, type) of each field of the superblock at @o."""
    at, end = o + superblock.SB_FIELDS, o + superblock.length(image, o)
    while at < end:
        u64s, kind = struct.unpack_from("<II", image, at)
        if not u64s:
            break
        yield at, kind
        at += 8 * u64s


def change_fields(image, kind, change):
    """@change(where it starts, where it ends) for the field @kind of every superblock copy, the checksums made
    again; the sum of what it returns."""
    changed = 0
    for o in superblock.offsets(image):
        if superblock.csum_type(image, o) != CSUM_CRC32C_NONZERO:
            raise ValueError("superblock at %d: not a crc32c one" % o)
        for at, this in fields(image, o):
            if this == kind:
                changed += change(at, at + 8 * struct.unpack_from("<I", image, at)[0])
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


def lengthen_field(image, kind):
    """The field @kind of every superblock copy 8 zero bytes longer, those after it moved up, the checksums made again;
    how many."""
    changed = 0
    for o in superblock.offsets(image):
        if superblock.csum_type(image, o) != CSUM_CRC32C_NONZERO:
            raise ValueError("superblock at %d: not a crc32c one" % o)
        end = o + superblock.length(image, o)
        at = next((at for at, this in fields(image, o) if this == kind), None)
        if at is None:
            continue
        u64s, = struct.unpack_from("<I", image, at)
        after = at + 8 * u64s
        image[after:end + 8] = bytes(8) + image[after:end]
        struct.pack_into("<I", image, at, u64s + 1)
        struct.pack_into("<I", image, o + superblock.SB_U64S, (end - o - superblock.SB_FIELDS) // 8 + 1)
        struct.pack_into("<I", image, o, superblock.checksum(image, o))
        changed += 1
    return changed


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


def drop_key(image):
    """The first key for a btree that no answer comes from made one of size 0, in the last journal entry that has one of
    those a recovery of the unclean @image replays before the newest; its checksum made again. An open leaves the key
    out, and says that it repaired something."""
    found = entries(image)
    before, newest = last_two_flushed(found)
    for entry in reversed([e for e in found if before.last_seq <= e.seq < newest.seq]):
        for at, btree, _, kind in items(image, entry.at + START, entry.end):
            if btree in UNSEEN and kind == KEYS:
                image[at + 8] = 0
                struct.pack_into("<I", image, entry.at + CSUM, crc32c(image[entry.at + MAGIC:entry.end]))
                return
    raise ValueError("no journal entry has a key of the btrees %s" % (UNSEEN,))


def break_header(image, entry):
    """@entry's magic is wrong: fs/ takes it for empty space."""
    image[entry.at + MAGIC] ^= 1


def last_two_flushed(found):
    """The newest flushed one of the entries @found, and the flushed one before it: what a recovery without the newest
    starts from. fs/ needs all entries from that one's last_seq on. No other entry will do in its place, flushed or
    not: what the btrees got since has the numbers of later entries, and fs/ leaves it out."""
    flushes, seqs = [e for e in found if e.flush], {e.seq for e in found}
    if len(flushes) < 2 or not set(range(flushes[-2].last_seq, flushes[-1].seq + 1)) <= seqs:
        raise ValueError("no two flushed journal entries with all they need: %s" % sorted(seqs))
    return flushes[-2], flushes[-1]


def replaying_several(image):
    """@image, a bytearray of an unclean image, made to replay all that a recovery without its newest flushed entry
    needs, and up to that one; the last two entries replayed. The newest may not name a later start than the one
    before: fs/ drops what is older, even if a wrong checksum says it."""
    found = entries(image)
    before, newest = last_two_flushed(found)
    flushed(image, newest, before.last_seq)
    return next(e for e in found if e.seq == newest.seq - 1), newest


def not_replayed(image):
    """The newest entry of an unclean @image that is older than all its recovery replays."""
    found = entries(image)
    start = max((e.last_seq for e in found if e.flush), default=0)
    older = [e for e in found if e.seq < start]
    if not older:
        raise ValueError("no journal entry before %d: %s" % (start, [e.seq for e in found]))
    return older[-1]


def keys(image, entry, number):
    """(offset, type, value) of each key that @entry of @image has for a leaf of btree @number."""
    for at, btree, level, kind in items(image, entry.at + START, entry.end):
        if (btree, level, kind) != (number, 0, KEYS):
            continue
        key, end = at + 8, at + 8 + 8 * struct.unpack_from("<H", image, at)[0]
        while key < end and image[key]:
            offset, = struct.unpack_from("<Q", image, key + KEY_OFFSET)
            after = key + 8 * image[key]
            yield offset, image[key + KEY_TYPE], bytes(image[key + KEY_VALUE:after])
            key = after


def left_out(image):
    """What a recovery of the unclean @image without its newest flushed entry does not see, by the entries themselves:
    the names of the files and directories made after the flush before, and how many inodes of others were changed."""
    found = entries(image)
    before, newest = last_two_flushed(found)
    names, made, changed = set(), set(), set()
    for entry in (e for e in found if before.seq < e.seq <= newest.seq):
        for _, kind, value in keys(image, entry, DIRENTS):
            if kind == DIRENT:
                names.add(value[9:].partition(b"\0")[0])
                made.add(struct.unpack_from("<Q", value)[0])
        changed |= {inum for inum, _, _ in keys(image, entry, INODES)}
    return names, len(changed - made)


def newest_names(image):
    """The names in the dirents of the newest entry of @image."""
    return {value[9:].partition(b"\0")[0] for e in entries(image)[-1:]
            for _, kind, value in keys(image, e, DIRENTS) if kind == DIRENT}


def roots(image, entry, number):
    """Where the value of each pointer to the root of btree @number is that @entry of @image has, and where it ends."""
    return [(at + 8 + KEY_VALUE, at + 8 + 8 * image[at + 8]) for at, btree, _, kind
            in items(image, entry.at + START, entry.end) if (btree, kind) == (number, ROOT)]


def not_written_since(image, number):
    """@image, a bytearray of an unclean image, made one whose btree @number, a single node, was last written before its
    newest journal entry, the only one to replay: that entry says so of the root. What the node got since then is no
    part of it, as after a power cut."""
    before, newest = entries(image)[-2:]
    if not newest.flush or newest.last_seq != newest.seq:
        raise ValueError("journal entry %d is not all that is replayed" % newest.seq)
    old, old_end = roots(image, before, number)[-1]
    for at, end in roots(image, newest, number):
        image[at + PTR_WRITTEN:at + PTR_WRITTEN + 2] = image[old + PTR_WRITTEN:old + PTR_WRITTEN + 2]
        if image[at + 8:end] != image[old + 8:old_end]:  # the first 8 bytes are for memory only
            raise ValueError("btree %d has another root than before" % number)
    flushed(image, newest, newest.seq)


def missing_newest(image):
    """@image, a bytearray of an unclean image, without its newest flushed entry: that one has no header any more. If
    none follows it to show the gap, it is made the next one instead, never flushed: its own number is missing."""
    found = entries(image)
    _, newest = last_two_flushed(found)
    if found[-1].seq > newest.seq:
        break_header(image, newest)
    else:
        struct.pack_into("<Q", image, newest.at + SEQ, newest.seq + 1)
        unflushed(image, newest)


def journal_will_do(image):
    """Whether the journal of the unclean @image holds what replaying_several(), not_replayed(), drop_key() and
    missing_newest() need, names something in left_out(), and has no gap above its newest flushed entry, as a killed writer can leave
    one."""
    seqs = [e.seq for e in entries(image)]
    try:
        _, newest = last_two_flushed(entries(image))
        not_replayed(image)
        names, _ = left_out(image)
        drop_key(bytearray(image))
    except ValueError:
        return False
    return bool(names) and seqs[-1] - newest.seq == len(seqs) - 1 - seqs.index(newest.seq)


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
