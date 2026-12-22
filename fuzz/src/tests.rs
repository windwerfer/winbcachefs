// SPDX-License-Identifier: GPL-2.0
//! Judged by fs/'s own types and checksum, not by this crate's offsets.

use super::*;
use bcachefs_kernel::data::checksum::csum_vstruct;
use bcachefs_kernel::format::{BtreeNodeEntry, BtreeNodeFirstEntry, Jset, Nonce};
use bcachefs_kernel::util::vstructs::Unvalidated;

const BLOCK: usize = 512;
const MAGIC: u64 = 0x4f12_d530_0d2d_ee22;
const UNKEYED: [CsumType; 6] = [
    CsumType::crc32c_nonzero,
    CsumType::crc64_nonzero,
    CsumType::crc32c,
    CsumType::crc64,
    CsumType::xxhash,
    CsumType::none,
];

fn put(bytes: &mut [u8], at: usize, v: u64, len: usize) {
    bytes[at..at + len].copy_from_slice(&v.to_le_bytes()[..len]);
}

/// Bytes that are no structure: a fixed sequence, the same every run.
fn noise(len: usize, mut x: u64) -> Vec<u8> {
    (0..len)
        .map(|_| {
            x = x.wrapping_mul(6364136223846793005).wrapping_add(1);
            (x >> 56) as u8
        })
        .collect()
}

/// A node of 8 blocks: bsets of 20, 100 and 3 u64s at blocks 0, 1 and 3, then
/// one of another node.
fn node(ty: CsumType) -> Vec<u8> {
    let mut n = noise(8 * BLOCK, 1);
    for (block, bset, seq, u64s) in [
        (0, FIRST_BSET, 7, 20),
        (1, NEXT_BSET, 7, 100),
        (3, NEXT_BSET, 7, 3),
        (4, NEXT_BSET, 8, 3),
    ] {
        let at = block * BLOCK;
        let l = bset_at(at + bset);
        put(&mut n, at + bset + offset_of!(BsetHead, seq), seq, 8);
        put(&mut n, l.flags, ty.0.into(), 4);
        put(&mut n, l.u64s, u64s, 2);
    }
    n
}

/// A bucket of 8 blocks: jsets of 10, 90 and 4 u64s at blocks 0, 1 and 3, then
/// no jset.
fn bucket(ty: CsumType) -> Vec<u8> {
    let mut b = noise(8 * BLOCK, 2);
    for (block, u64s) in [(0, 10), (1, 90), (3, 4)] {
        let at = block * BLOCK;
        put(&mut b, at + JSET_MAGIC, MAGIC, 8);
        put(&mut b, at + JSET.flags, ty.0.into(), 4);
        put(&mut b, at + JSET.u64s, u64s, 4);
    }
    b
}

fn node_entries_pass(n: &[u8]) -> [bool; 4] {
    let first = BtreeNodeFirstEntry::<Unvalidated>::from_bytes(n).expect("a node");
    let ok = csum_vstruct(None, first.keys.csum_type(), Nonce::default(), first) == first.csum;
    let next = |block: usize| {
        let e = BtreeNodeEntry::<Unvalidated>::from_bytes(&n[block * BLOCK..]).expect("an entry");
        csum_vstruct(None, e.keys.csum_type(), Nonce::default(), e) == e.csum
    };
    [ok, next(1), next(3), next(4)]
}

fn jsets_pass(b: &[u8]) -> [bool; 3] {
    [0, 1, 3].map(|block| {
        let j = Jset::<Unvalidated>::from_bytes(&b[block * BLOCK..]).expect("a jset");
        csum_vstruct(None, j.csum_type(), Nonce::default(), j) == j.csum
    })
}

#[test]
fn every_bset_of_a_node_passes_once_repaired() {
    for ty in UNKEYED {
        let mut n = node(ty);
        assert_eq!(node_entries_pass(&n), [false; 4], "type {}", ty.0);
        repair_node(&mut n, BLOCK);
        assert_eq!(
            node_entries_pass(&n),
            [true, true, true, false],
            "type {}: the node's own bsets, and only those",
            ty.0
        );
    }
}

#[test]
fn every_jset_of_a_bucket_passes_once_repaired() {
    for ty in UNKEYED {
        let mut b = bucket(ty);
        assert_eq!(jsets_pass(&b), [false; 3], "type {}", ty.0);
        repair_journal(&mut b, BLOCK, MAGIC);
        assert_eq!(jsets_pass(&b), [true; 3], "type {}", ty.0);
    }
}

#[test]
fn only_checksums_change() {
    let (before, mut n) = (node(CsumType::crc64), node(CsumType::crc64));
    repair_node(&mut n, BLOCK);
    let (jbefore, mut b) = (bucket(CsumType::crc64), bucket(CsumType::crc64));
    repair_journal(&mut b, BLOCK, MAGIC);
    for (was, is) in [(before, n), (jbefore, b)] {
        for (i, (x, y)) in was.iter().zip(&is).enumerate() {
            assert!(x == y || i % BLOCK < CSUM, "byte {i} changed");
        }
    }
}

/// fs/ reads a bset that runs past its node as one without keys, and cuts a
/// jset that runs past its bucket: the checksum is checked after that.
#[test]
fn a_structure_past_the_end_is_checksummed_as_fs_cuts_it() {
    let mut n = node(CsumType::crc32c_nonzero);
    let u64s = bset_at(FIRST_BSET).u64s;
    put(&mut n, u64s, 0xffff, 2);
    repair_node(&mut n, BLOCK);
    assert_eq!(int(&n, u64s, 2), Some(0xffff));
    put(&mut n, u64s, 0, 2);
    assert!(node_entries_pass(&n)[0]);

    let mut b = bucket(CsumType::crc32c_nonzero);
    put(&mut b, JSET.u64s, 0xffff_ffff, 4);
    repair_journal(&mut b, BLOCK, MAGIC);
    let fits = (b.len() - JSET.data) / 8;
    put(&mut b, JSET.u64s, fits as u64, 4);
    assert!(jsets_pass(&b)[0]);
}

#[test]
fn a_type_without_a_checksum_to_make_is_left_alone() {
    for ty in (3..=4).chain(8..=15).map(CsumType) {
        let mut n = node(ty);
        repair_node(&mut n, BLOCK);
        assert_eq!(n, node(ty), "type {}", ty.0);
    }
}

#[test]
fn truncated_and_nonsense_input_does_not_panic() {
    let (n, b) = (node(CsumType::crc32c), bucket(CsumType::crc32c));
    for len in 0..=n.len() {
        repair_node(&mut n[..len].to_vec(), BLOCK);
        repair_journal(&mut b[..len].to_vec(), BLOCK, MAGIC);
    }
    for x in 0..2000 {
        // noise with the seq and the magic right, so that it is walked
        let mut d = noise(4 * BLOCK, x);
        for at in (0..d.len()).step_by(BLOCK) {
            put(&mut d, at + NEXT_BSET, 7, 8);
        }
        put(&mut d, FIRST_BSET, 7, 8);
        repair_node(&mut d, BLOCK);
        for at in (0..d.len()).step_by(BLOCK) {
            put(&mut d, at + JSET_MAGIC, MAGIC, 8);
        }
        repair_journal(&mut d, BLOCK, MAGIC);
    }
}

#[test]
fn one_input_in_eight_is_left_as_it_is() {
    let left = (0..8000u32)
        .filter(|i| left_as_is(&i.to_le_bytes()))
        .count();
    assert!((800..1200).contains(&left), "{left} of 8000");
}
