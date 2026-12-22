// SPDX-License-Identifier: GPL-2.0
//! What `fs/` lost on the way. It reads on past damage: a key it finds
//! invalid is dropped, a btree node whose checksum is wrong is used as it is,
//! and the read succeeds. What it noted of that in its own state is read
//! here, so that no command ends well with an answer that may be wrong.

use bcachefs_kernel::format::Btree;
use bcachefs_kernel::fs::{Fs, FsFlag};
use bcachefs_kernel::os::rcu;
use bcachefs_kernel::sb::members_format::MemberErrorType;
use std::cell::Cell;
use std::fmt;
use std::sync::atomic::Ordering::Relaxed;

/// The btrees a superblock's lost data bits can name. A journal key's or a
/// root's btree ID can be up to 255: one dropped there is a repair of the
/// open, which Watch::new() notes whatever the ID.
const BTREES: u32 = u64::BITS;

/// The btrees that hold something on every filesystem ever mounted: the root
/// directory's inode, its lost+found, and subvolume 1 with its snapshot.
const NEVER_EMPTY: [Btree; 4] = [
    Btree::inodes,
    Btree::dirents,
    Btree::subvolumes,
    Btree::snapshots,
];

/// Whether losing keys of @btree can change what bcw prints or writes, on a
/// filesystem of @devices devices (docs/agents/choices.md, 2026-12-22). A
/// btree this version doesn't know counts.
fn matters(btree: Btree, devices: u32) -> bool {
    match btree {
        // the buckets' generations: a wrong one refuses the data, or takes a
        // stale cached copy for good, which is on another device than the data
        Btree::alloc | Btree::bucket_gens => devices > 1,
        // for writing, or for fsck
        Btree::lru
        | Btree::freespace
        | Btree::need_discard
        | Btree::backpointers
        | Btree::stripe_backpointers
        | Btree::bucket_to_stripe
        | Btree::accounting
        | Btree::quotas
        | Btree::logged_ops
        | Btree::deleted_inodes
        | Btree::snapshot_trees
        | Btree::subvolume_children
        | Btree::reconcile_work
        | Btree::reconcile_hipri
        | Btree::reconcile_pending
        | Btree::reconcile_scan
        | Btree::reconcile_work_phys
        | Btree::reconcile_hipri_phys
        | Btree::damage
        // bcw shows none
        | Btree::xattrs => false,
        _ => true,
    }
}

/// Follows what one open filesystem loses.
pub struct Watch {
    /// Opening the filesystem repaired something no btree's loss explains.
    repaired: bool,
    /// The btrees with a node used in spite of an error, a bit each.
    unverified: Cell<u64>,
    /// The devices' checksum errors when the nodes were last looked at.
    checksums: Cell<i64>,
    /// A file was read that has data, but there is no btree of extents.
    extents_gone: Cell<bool>,
}

impl Watch {
    /// Of @fs, just opened: before a read can add a repair of its own.
    pub fn new(fs: &Fs) -> Self {
        // each btree that lost data is judged by itself, but a journal read
        // may have lost entries besides; a clean filesystem's isn't read
        let explained = fs.flags.get(FsFlag::clean_recovery)
            && (0..BTREES).any(|b| fs.btree_lost_data(Btree(b)));
        let watch = Watch {
            repaired: fs.flags.get(FsFlag::errors_fixed) && !explained,
            unverified: Cell::new(0),
            checksums: Cell::new(checksum_errors(fs)),
            extents_gone: Cell::new(false),
        };
        watch.look(fs);
        watch
    }

    /// To be called after each read: a node with an error is noted while it
    /// is in memory, which it need not stay.
    pub fn poll(&self, fs: &Fs) {
        let errors = checksum_errors(fs);
        if self.checksums.replace(errors) != errors {
            self.look(fs);
        }
    }

    /// To be called for each file read, with the @sectors its inode counts.
    /// A filesystem without data has no extents either, so only a file that
    /// has some shows that they are gone: it would read as zeroes.
    pub fn file(&self, fs: &Fs, sectors: u64) {
        if sectors != 0 && root_is_gone(fs, Btree::extents) {
            self.extents_gone.set(true);
        }
    }

    fn look(&self, fs: &Fs) {
        let rcu = rcu::read_lock();
        for (_, b) in fs.btree.cache.nodes.items_from(0, &rcu) {
            if b.hash_val() != 0 && b.flags.need_rewrite_error(Relaxed) {
                // past the last bit: as the last, which is no known btree's
                let bit = b.c.btree().0.min(BTREES - 1);
                self.unverified.set(self.unverified.get() | 1 << bit);
            }
        }
    }

    /// What is lost so far, if it can matter to what was read.
    pub fn damage(&self, fs: &Fs) -> Option<Damage> {
        self.look(fs);
        let unverified = self.unverified.get();
        let lost = |b: Btree| {
            fs.btree_lost_data(b)
                || unverified & (1 << b.0) != 0
                || fs.btree.cache.roots.error(b.0).is_some()
                || (NEVER_EMPTY.contains(&b) && root_is_gone(fs, b))
                || (b == Btree::extents && self.extents_gone.get())
        };
        Damage::new(
            (0..BTREES)
                .map(Btree)
                .filter(|&b| matters(b, fs.nr_devices()) && lost(b))
                .map(|b| b.to_string())
                .collect(),
            self.repaired,
            [FsFlag::error, FsFlag::topology_error, FsFlag::emergency_ro]
                .into_iter()
                .any(|f| fs.flags.get(f)),
        )
    }
}

fn checksum_errors(fs: &Fs) -> i64 {
    fs.online_members()
        .map(|ca| ca.errors[MemberErrorType::checksum].load(Relaxed))
        .fold(0, i64::wrapping_add)
}

/// Whether @btree has an empty root made up by the open, none being recorded;
/// on a filesystem never mounted that is how every btree starts.
fn root_is_gone(fs: &Fs, btree: Btree) -> bool {
    !fs.flags.get(FsFlag::new_fs)
        && fs
            .btree_id_root(btree.0)
            .is_none_or(|b| b.flags.fake(Relaxed))
}

/// Why an answer may be incomplete or wrong.
#[derive(Debug, PartialEq, Eq)]
pub struct Damage(Vec<String>);

impl Damage {
    /// @btrees that lost data; whether the open @repaired something else, and
    /// whether `fs/` met an inconsistency (@other). None if none of it.
    fn new(btrees: Vec<String>, repaired: bool, other: bool) -> Option<Self> {
        let mut parts = Vec::new();
        if !btrees.is_empty() {
            parts.push(format!("btrees: {}", btrees.join(", ")));
        }
        if repaired {
            parts.push("the journal or a btree root, see above".to_owned());
        }
        if other && parts.is_empty() {
            parts.push("an inconsistency, see above".to_owned());
        }
        (!parts.is_empty()).then_some(Damage(parts))
    }

    #[cfg(test)]
    pub fn of_btrees(btrees: &[&str]) -> Option<Self> {
        Self::new(btrees.iter().map(|&b| b.to_owned()).collect(), false, false)
    }
}

impl fmt::Display for Damage {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "the image is damaged: files may be missing or wrong (damaged: {})",
            self.0.join("; ")
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_a_file_is_read_from_matters() {
        for b in [
            Btree::extents,
            Btree::inodes,
            Btree::dirents,
            Btree::reflink,
            Btree::subvolumes,
            Btree::snapshots,
            Btree::stripes,
            Btree(63),
        ] {
            assert!(matters(b, 1) && matters(b, 2), "{b}");
        }
    }

    #[test]
    fn what_only_writes_and_fsck_use_does_not() {
        for b in [Btree::lru, Btree::accounting, Btree::xattrs, Btree::damage] {
            assert!(!matters(b, 1) && !matters(b, 2), "{b}");
        }
    }

    #[test]
    fn bucket_generations_matter_where_there_can_be_a_cached_copy() {
        for b in [Btree::alloc, Btree::bucket_gens] {
            assert!(!matters(b, 1) && matters(b, 2), "{b}");
        }
    }

    #[test]
    fn the_line_names_what_is_damaged() {
        let line = |btrees: &[&str], repaired, other| {
            let btrees = btrees.iter().map(|&b| b.to_owned()).collect();
            Damage::new(btrees, repaired, other).map(|d| d.to_string())
        };
        assert_eq!(line(&[], false, false), None);
        for (got, want) in [
            (line(&["inodes"], false, true), "btrees: inodes"),
            (
                line(&["inodes", "snapshots"], true, false),
                "btrees: inodes, snapshots; the journal or a btree root, see above",
            ),
            (
                line(&[], true, true),
                "the journal or a btree root, see above",
            ),
            (line(&[], false, true), "an inconsistency, see above"),
        ] {
            let want =
                format!("the image is damaged: files may be missing or wrong (damaged: {want})");
            assert_eq!(got, Some(want));
        }
    }
}
