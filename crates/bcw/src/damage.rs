// SPDX-License-Identifier: GPL-2.0
//! What `fs/` lost on the way. It reads on past damage: a key it finds
//! invalid is dropped, a btree node or a journal entry whose checksum is wrong
//! is used as it is, and the read succeeds. What it noted of that in its own
//! state is read here, so that no command ends well with an answer that may be
//! wrong.

use bcachefs_kernel::format::{Btree, JsetEntryType, SbFieldExt};
use bcachefs_kernel::fs::{Fs, FsFlag};
use bcachefs_kernel::journal::read::entry_type;
use bcachefs_kernel::opts::OptsGiven;
use bcachefs_kernel::os::rcu;
use bcachefs_kernel::sb::io::read_super_silent;
use bcachefs_kernel::sb::members_format::MemberErrorType;
use std::cell::Cell;
use std::ffi::CString;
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

/// @btree's bit in a set of them; one past the last bit has the last, which
/// is no known btree's.
fn bit(btree: Btree) -> u64 {
    1 << btree.0.min(BTREES - 1)
}

/// What replaying the journal in memory went by.
#[derive(Debug, Default, PartialEq, Eq)]
struct Journal {
    /// Entries replayed whose checksum is wrong: their keys may be too.
    unverified: usize,
    /// The newest entry was left out for its checksum, and the state before
    /// it is what is read. A write cut off by a power cut looks the same.
    torn: bool,
}

impl Journal {
    /// Of @entries, each as (seq, whether it is replayed, whether its checksum
    /// is right). One not replayed changes no answer, unless it is newer than
    /// all that are.
    fn new(entries: &[(u64, bool, bool)]) -> Self {
        let newest = entries.iter().filter(|e| e.1).map(|e| e.0).max();
        Journal {
            unverified: entries.iter().filter(|e| e.1 && !e.2).count(),
            torn: entries.iter().any(|e| !e.1 && !e.2 && Some(e.0) > newest),
        }
    }
}

/// Follows what one open filesystem loses.
pub struct Watch {
    /// Opening the filesystem repaired something no btree's loss explains.
    repaired: bool,
    journal: Journal,
    /// The btrees without a root, a bit each.
    rootless: u64,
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
            journal: journal(fs),
            rootless: rootless(fs),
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
    pub fn file(&self, sectors: u64) {
        if sectors != 0 && self.root_is_gone(Btree::extents) {
            self.extents_gone.set(true);
        }
    }

    fn root_is_gone(&self, btree: Btree) -> bool {
        self.rootless & bit(btree) != 0
    }

    /// Whether the newest changes were left out, as after a power cut.
    pub fn torn(&self) -> bool {
        self.journal.torn
    }

    fn look(&self, fs: &Fs) {
        let rcu = rcu::read_lock();
        for (_, b) in fs.btree.cache.nodes.items_from(0, &rcu) {
            if b.hash_val() != 0 && b.flags.need_rewrite_error(Relaxed) {
                self.unverified
                    .set(self.unverified.get() | bit(b.c.btree()));
            }
        }
    }

    /// What is lost so far, if it can matter to what was read from @devs.
    pub fn damage(&self, fs: &Fs, devs: &[CString], opts: &OptsGiven) -> Option<Damage> {
        self.look(fs);
        let unverified = self.unverified.get();
        let lost_now = |b: Btree| {
            unverified & bit(b) != 0
                || fs.btree.cache.roots.error(b.0).is_some()
                || (NEVER_EMPTY.contains(&b) && self.root_is_gone(b))
                || (b == Btree::extents && self.extents_gone.get())
        };
        let lost: Vec<Btree> = (0..BTREES)
            .map(Btree)
            .filter(|&b| matters(b, fs.nr_devices()) && (fs.btree_lost_data(b) || lost_now(b)))
            .collect();
        let found = Found {
            repaired: self.repaired,
            journal: self.journal.unverified,
            other: [FsFlag::error, FsFlag::topology_error, FsFlag::emergency_ro]
                .into_iter()
                .any(|f| fs.flags.get(f)),
            btrees: lost.iter().map(|b| b.to_string()).collect(),
        };
        if !found.any() {
            return None;
        }
        let marked = marked(devs, opts);
        let earlier = |b: &Btree| marked & bit(*b) != 0;
        let new = found.repaired
            || found.journal != 0
            || found.other
            || lost.iter().any(|b| !earlier(b) || lost_now(*b));
        Some(Damage {
            cause: cause(
                fs.online_members().count(),
                fs.nr_devices() as usize,
                lost.iter().any(earlier),
                new,
            ),
            found,
        })
    }
}

/// The btrees the superblocks on @devs say lost data before this open, which
/// changes only the copy in memory; a bit each.
fn marked(devs: &[CString], opts: &OptsGiven) -> u64 {
    devs.iter()
        .filter_map(|d| read_super_silent(d, &mut opts.clone()).ok())
        .filter_map(|h| h.sb().field::<SbFieldExt>().map(|e| e.btrees_lost_data()))
        .flat_map(|lost| (0..BTREES).filter(move |&b| lost.has(Btree(b))))
        .fold(0, |bits, b| bits | 1 << b)
}

/// The journal's part of @fs, just opened: a clean filesystem's isn't read.
fn journal(fs: &Fs) -> Journal {
    let Some(keys) = fs.journal_keys_get() else {
        return Journal::default();
    };
    let entries: Vec<_> = keys
        .value()
        .all_replays()
        .map(|(i, j)| (j.seq.get(), !i.ignored(), i.csum_good))
        .collect();
    Journal::new(&entries)
}

fn checksum_errors(fs: &Fs) -> i64 {
    fs.online_members()
        .map(|ca| ca.errors[MemberErrorType::checksum].load(Relaxed))
        .fold(0, i64::wrapping_add)
}

/// The btrees whose root is gone, a bit each: the open made up an empty one,
/// none being recorded.
fn rootless(fs: &Fs) -> u64 {
    if fs.flags.get(FsFlag::new_fs) {
        return 0;
    }
    let (mut keys, mut nodes) = (0, 0);
    if let Some(journal) = fs.journal_keys_get() {
        for (_, j) in journal.value().replays() {
            for e in j.start.iter() {
                if entry_type(e) == JsetEntryType::btree_keys && e.u64s() != 0 {
                    let level = if e.level == 0 { &mut keys } else { &mut nodes };
                    *level |= bit(Btree(e.btree_id.into()));
                }
            }
        }
    }
    let made_up = (0..Btree::NR)
        .map(Btree)
        .filter(|b| fs.btree_id_root(b.0).is_none_or(|b| b.is_fake()))
        .fold(0, |bits, b| bits | bit(b));
    gone(made_up, keys, nodes)
}

/// Of the btrees with a root @made_up, those that had one: every btree starts
/// without, all its @keys in the journal, until its first node is written.
/// Keys of @nodes, above the leaves, are in the journal only after that.
fn gone(made_up: u64, keys: u64, nodes: u64) -> u64 {
    made_up & (!keys | nodes)
}

/// What was found, for the line that names it.
#[derive(Debug, Default, PartialEq, Eq)]
struct Found {
    /// The open repaired something no btree's loss explains.
    repaired: bool,
    /// Journal entries replayed with a wrong checksum.
    journal: usize,
    /// `fs/` met an inconsistency.
    other: bool,
    /// The btrees that lost data.
    btrees: Vec<String>,
}

impl Found {
    fn any(&self) -> bool {
        self.repaired || self.journal != 0 || self.other || !self.btrees.is_empty()
    }
}

impl fmt::Display for Found {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let mut parts = Vec::new();
        if self.repaired {
            parts.push("the journal or a btree root, see above".to_owned());
        }
        if self.journal != 0 {
            parts.push(format!("journal entries: {}", self.journal));
        }
        if self.other && parts.is_empty() && self.btrees.is_empty() {
            parts.push("an inconsistency, see above".to_owned());
        }
        if !self.btrees.is_empty() {
            parts.push(format!("btrees: {}", self.btrees.join(", ")));
        }
        write!(f, "{}", parts.join("; "))
    }
}

/// What to tell somebody who does not know bcachefs.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Cause {
    /// So many devices given, of so many.
    DeviceMissing(usize, usize),
    /// All of it was noted on the image before.
    Marked,
    /// Damage met now; whether some was noted on the image before.
    Damaged { marked: bool },
}

/// Without all its devices a filesystem looks damaged: whether it is shows
/// only once they are all given.
fn cause(given: usize, devices: usize, marked: bool, new: bool) -> Cause {
    if given < devices {
        Cause::DeviceMissing(given, devices)
    } else if marked && !new {
        Cause::Marked
    } else {
        Cause::Damaged { marked }
    }
}

/// Why an answer may be incomplete or wrong.
#[derive(Debug, PartialEq, Eq)]
pub struct Damage {
    cause: Cause,
    found: Found,
}

impl Damage {
    #[cfg(test)]
    pub fn of_btrees(btrees: &[&str]) -> Self {
        Damage {
            cause: Cause::Damaged { marked: false },
            found: Found {
                btrees: btrees.iter().map(|&b| b.to_owned()).collect(),
                ..Found::default()
            },
        }
    }
}

const REPAIR: &str = "Keep the original image unchanged; to repair it, run `bcachefs fsck` \
                      on a copy, on Linux.";

/// Two lines, so that with a command's own error it is three: what happened;
/// what to do, and what an expert asks for.
impl fmt::Display for Damage {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        const MAY: &str = "files may be missing or wrong. What was read is still there.";
        const STAYS: &str = "stays until a repair.";
        match self.cause {
            Cause::DeviceMissing(given, devices) => write!(
                f,
                "a device of this filesystem is missing ({given} of {devices} found): {MAY}\n\
                 bcw: Give all its image files together, joined by `{}`.",
                if cfg!(windows) { ';' } else { ':' }
            )?,
            Cause::Marked => write!(
                f,
                "the image is marked as having lost data earlier: {MAY} The mark {STAYS}\n\
                 bcw: {REPAIR}"
            )?,
            Cause::Damaged { marked } => {
                write!(f, "the image is damaged: {MAY}")?;
                if marked {
                    write!(f, " Its mark of data lost earlier {STAYS}")?;
                }
                write!(f, "\nbcw: {REPAIR}")?;
            }
        }
        write!(f, " (Damaged: {})", self.found)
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
    fn only_a_replayed_entry_or_the_newest_counts() {
        let of = |unverified, torn| Journal { unverified, torn };
        let (good, bad) = (true, false);
        for (entries, want) in [
            (vec![], of(0, false)),
            (vec![(14, true, good), (15, true, good)], of(0, false)),
            (vec![(14, true, bad), (15, true, good)], of(1, false)),
            (vec![(14, true, bad), (15, true, bad)], of(2, false)),
            // left out: older than what is replayed, or never flushed
            (vec![(13, false, bad), (14, true, good)], of(0, false)),
            (vec![(14, true, good), (15, false, good)], of(0, false)),
            // the newest
            (vec![(14, true, good), (15, false, bad)], of(0, true)),
            (vec![(15, false, bad)], of(0, true)),
        ] {
            assert_eq!(Journal::new(&entries), want, "{entries:?}");
        }
    }

    #[test]
    fn a_btree_still_in_the_journal_alone_is_not_gone() {
        let b = bit(Btree::inodes);
        assert_eq!(gone(b, 0, 0), b, "nothing left of it");
        assert_eq!(gone(b, b, 0), 0, "not written yet");
        assert_eq!(gone(b, b, b), b, "its nodes were written");
        assert_eq!(gone(b, bit(Btree::dirents), 0), b, "another's keys");
        assert_eq!(gone(0, 0, 0), 0);
        assert_eq!(bit(Btree(255)), 1 << 63);
    }

    #[test]
    fn a_missing_device_comes_before_damage_and_a_mark_is_told_apart() {
        use Cause::{Damaged, DeviceMissing, Marked};
        assert_eq!(cause(1, 2, true, true), DeviceMissing(1, 2));
        assert_eq!(cause(2, 2, true, false), Marked);
        assert_eq!(cause(1, 1, true, true), Damaged { marked: true });
        assert_eq!(cause(1, 1, false, true), Damaged { marked: false });
    }

    #[test]
    fn what_was_found_is_named_the_btrees_last() {
        let found = |repaired, journal, other, btrees: &[&str]| Found {
            repaired,
            journal,
            other,
            btrees: btrees.iter().map(|&b| b.to_owned()).collect(),
        };
        assert!(!found(false, 0, false, &[]).any());
        for (got, want) in [
            (found(false, 0, true, &["inodes"]), "btrees: inodes"),
            (
                found(true, 2, false, &["inodes", "snapshots"]),
                "the journal or a btree root, see above; journal entries: 2; \
                 btrees: inodes, snapshots",
            ),
            (
                found(true, 0, true, &[]),
                "the journal or a btree root, see above",
            ),
            (found(false, 1, true, &[]), "journal entries: 1"),
            (found(false, 0, true, &[]), "an inconsistency, see above"),
        ] {
            assert!(got.any(), "{want}");
            assert_eq!(got.to_string(), want);
        }
    }

    #[test]
    fn the_message_says_what_happened_and_what_to_do_in_two_lines() {
        let said = |cause| {
            let d = Damage {
                cause,
                ..Damage::of_btrees(&["inodes"])
            };
            let lines: Vec<String> = d.to_string().lines().map(str::to_owned).collect();
            assert_eq!(lines.len(), 2, "{lines:?}");
            assert!(lines[0].contains("files may be missing or wrong"));
            assert!(lines[1].ends_with(" (Damaged: btrees: inodes)"));
            lines
        };
        let fsck = "`bcachefs fsck` on a copy, on Linux";
        let damaged = said(Cause::Damaged { marked: false });
        assert!(damaged[0].starts_with("the image is damaged: "));
        assert!(damaged[1].contains("original image unchanged") && damaged[1].contains(fsck));
        assert!(!damaged[0].contains("mark"));

        let both = said(Cause::Damaged { marked: true });
        assert!(both[0].starts_with("the image is damaged: "));
        assert!(both[0].ends_with("mark of data lost earlier stays until a repair."));

        let marked = said(Cause::Marked);
        assert!(marked[0].contains("lost data earlier"));
        assert!(marked[0].ends_with("The mark stays until a repair."));
        assert!(marked[1].contains(fsck));

        let missing = said(Cause::DeviceMissing(1, 2));
        assert!(missing[0].contains("device of this filesystem is missing (1 of 2 found)"));
        assert!(missing[1].contains("all its image files"));
        assert!(!missing.concat().contains("the image is damaged"));
    }
}
