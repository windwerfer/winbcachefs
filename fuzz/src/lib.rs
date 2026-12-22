// SPDX-License-Identifier: GPL-2.0
//! The checksums inside a mutated btree node or journal bucket, made again as
//! fs/ will check them, so that a mutation reaches the code behind the check
//! instead of ending there. The structures are walked as fs/ walks them
//! (btree/read.rs `read_bset`, journal/read.rs `read_bucket`), but on plain
//! bytes: every length is the input's, so none is trusted.

use bcachefs_kernel::format::{
    BsetHead, BtreeNodeEntryHead, BtreeNodeFirstEntryHead, Csum, CsumType, JsetHead,
};
use std::mem::offset_of;

const CSUM: usize = size_of::<Csum>();
const CSUM_TYPE_MASK: u32 = 0xf;

/// Where a structure's fields are, from its start.
struct Layout {
    flags: usize,
    u64s: usize,
    /// How many bytes u64s has.
    u64s_len: usize,
    /// Where what u64s counts starts.
    data: usize,
}

/// A bset, in a node's first entry or a later one: its u64s end its header.
const fn bset_at(at: usize) -> Layout {
    let data = at + size_of::<BsetHead>();
    Layout {
        flags: at + offset_of!(BsetHead, flags),
        u64s: data - 2,
        u64s_len: 2,
        data,
    }
}

const FIRST_BSET: usize = offset_of!(BtreeNodeFirstEntryHead, keys);
const NEXT_BSET: usize = offset_of!(BtreeNodeEntryHead, keys);

const JSET_MAGIC: usize = offset_of!(JsetHead, magic);
const JSET: Layout = Layout {
    flags: offset_of!(JsetHead, flags),
    u64s: offset_of!(JsetHead, flags) + 4,
    u64s_len: 4,
    data: size_of::<JsetHead>(),
};

/// @len bytes at @at, little-endian.
fn int(bytes: &[u8], at: usize, len: usize) -> Option<u64> {
    let mut le = [0u8; 8];
    le.get_mut(..len)?
        .copy_from_slice(bytes.get(at..at.checked_add(len)?)?);
    Some(u64::from_le_bytes(le))
}

/// The checksum of the structure @s starts with made again. A structure that
/// claims to run past @s is checked by fs/ with its u64s cut to @cut(the u64s
/// that fit), so that is what its checksum is made of. The structure's length
/// as claimed, or None if @s ends inside its header.
fn repair(s: &mut [u8], l: &Layout, cut: impl Fn(usize) -> usize) -> Option<usize> {
    let fits = s.len().checked_sub(l.data)? / 8;
    let claimed = usize::try_from(int(s, l.u64s, l.u64s_len)?).ok()?;
    let ty = CsumType((int(s, l.flags, 4)? as u32) & CSUM_TYPE_MASK);

    let u64s = if claimed > fits { cut(fits) } else { claimed };
    // an unknown type, or an encryption type without its key, is refused for
    // its type: no checksum to make
    if ty.bytes().is_some() && !ty.is_encryption() {
        let field = l.u64s..l.u64s + l.u64s_len;
        s[field.clone()].copy_from_slice(&u64s.to_le_bytes()[..l.u64s_len]);
        let csum = ty.checksum_unkeyed(&s[CSUM..l.data + u64s * 8]);
        s[field].copy_from_slice(&claimed.to_le_bytes()[..l.u64s_len]);
        s[..8].copy_from_slice(&csum.lo.get().to_le_bytes());
        s[8..CSUM].copy_from_slice(&csum.hi.get().to_le_bytes());
    }
    Some(l.data + claimed * 8)
}

/// Every bset's checksum in btree node @node, all the sectors written of it,
/// of a filesystem with @block byte blocks.
pub fn repair_node(node: &mut [u8], block: usize) {
    let seq = |bytes: &[u8], bset: usize| int(bytes, bset + offset_of!(BsetHead, seq), 8);
    let node_seq = seq(node, FIRST_BSET);
    let (mut at, mut bset) = (0, FIRST_BSET);
    while let Some(entry) = node.get_mut(at..)
        && let Some(s) = seq(entry, bset)
        && Some(s) == node_seq
        && let Some(len) = repair(entry, &bset_at(bset), |_| 0)
    {
        at += len.next_multiple_of(block);
        bset = NEXT_BSET;
    }
}

/// Every journal entry's checksum in journal bucket @bucket, all of it, of a
/// filesystem with @block byte blocks and jsets of magic @magic.
pub fn repair_journal(bucket: &mut [u8], block: usize, magic: u64) {
    let mut at = 0;
    while let Some(jset) = bucket.get_mut(at..)
        && int(jset, JSET_MAGIC, 8) == Some(magic)
        && let Some(len) = repair(jset, &JSET, |fits| fits)
    {
        at += len.next_multiple_of(block);
    }
}

/// The jset magic of the filesystem whose journal bucket @bucket is.
pub fn journal_magic(bucket: &[u8]) -> Option<u64> {
    int(bucket, JSET_MAGIC, 8)
}

/// Whether @input is one of the inputs, one in eight, whose checksums stay as
/// the mutation left them, so that fs/'s refusal is fuzzed too. Decided by the
/// input's bytes alone: an artifact replays as it was found.
pub fn left_as_is(input: &[u8]) -> bool {
    let hash = CsumType::xxhash.checksum_unkeyed(input).lo.get();
    hash.is_multiple_of(8)
}

#[cfg(test)]
mod tests;
