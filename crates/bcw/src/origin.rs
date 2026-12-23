// SPDX-License-Identifier: GPL-2.0
//! Whether the btree nodes that say something of a file are damaged. `fs/` uses
//! a node whose checksum is wrong, or that lost keys, as it is, and notes only
//! that the node is to be written anew: what it says may be wrong, however good
//! it looks. A node of which another copy is good is not noted so.

use bcachefs_kernel::btree::iter::{BtreeIter, BtreeIterFlags};
use bcachefs_kernel::errcode::BchError;
use bcachefs_kernel::format::Bpos;
use bcachefs_kernel::format::{BTREE_MAX_DEPTH, Btree};
use bcachefs_kernel::fs::Fs;
use std::ops::RangeInclusive;
use std::sync::atomic::Ordering::Relaxed;

/// Whether any node of @btree on the way to a key in @keys is damaged, or
/// cannot be read. Each is looked at while it is held, so that none that left
/// the memory meanwhile is missed: it is read again.
pub fn damaged(fs: &Fs, btree: Btree, keys: &RangeInclusive<Bpos>) -> bool {
    (0..BTREE_MAX_DEPTH)
        .try_fold(false, |bad, level| {
            Ok::<_, BchError>(bad || level_damaged(fs, btree, keys, level)?)
        })
        .unwrap_or(true)
}

fn level_damaged(
    fs: &Fs,
    btree: Btree,
    keys: &RangeInclusive<Bpos>,
    level: u32,
) -> Result<bool, BchError> {
    let trans = bcachefs_kernel::btree_trans!(fs);
    let mut at = *keys.start();
    loop {
        let node = trans.lockrestart_do(|t| {
            // no BtreeNodeIter: it asserts what a damaged interior node breaks
            let flags = BtreeIterFlags::empty();
            let mut iter = BtreeIter::new_level(t, btree, at, level, flags);
            iter.traverse(t)?;
            let node = iter.node(t);
            Ok(node.map(|n| (n.node().flags.need_rewrite_error(Relaxed), n.key().k.p)))
        })?;
        match node {
            // above the root; the leaves are never
            None => return Ok(level == 0),
            Some((true, _)) => return Ok(true),
            // a gap between two nodes
            Some((false, last)) if last < at => return Ok(true),
            Some((false, last)) if last >= *keys.end() => return Ok(false),
            Some((false, last)) => at = last.successor(),
        }
    }
}
