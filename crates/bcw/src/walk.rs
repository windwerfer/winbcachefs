// SPDX-License-Identifier: GPL-2.0
//! The tree in an image: a path followed from the root, and every entry below
//! a directory.

use crate::report::Report;
use bcachefs_kernel::posix::inode::InodeUnpacked;
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Kind, join};
use bcw_core::names::{escape, escape_host, shorten};
use bcw_core::winname;
use std::collections::HashSet;
use std::path::Path;

/// What the commands read of a filesystem: an Image, or a test's.
pub trait Tree {
    fn inode(&self, inum: SubvolInum) -> Result<InodeUnpacked>;

    /// @name in directory @dir, if it is there.
    fn lookup(
        &self,
        dir: SubvolInum,
        dir_u: &InodeUnpacked,
        name: &[u8],
    ) -> Result<Option<SubvolInum>>;

    /// The names in directory @dir, without `.` and `..`, in byte order: all
    /// of them, or those before the error that comes with them.
    fn readdir(&self, dir: SubvolInum, dir_u: &InodeUnpacked) -> (Vec<Vec<u8>>, Result<()>);

    /// The most read_file() gives at a time.
    fn piece(&self) -> u64;

    /// Whether what was read so far may be wrong: also sizes, then.
    fn damaged(&self) -> bool;

    /// The whole file, in pieces, to @sink.
    fn read_file(
        &self,
        inum: SubvolInum,
        bi: &InodeUnpacked,
        sink: &mut dyn FnMut(&[u8]) -> Result<()>,
    ) -> Result<()>;

    /// A symlink's target.
    fn readlink(&self, inum: SubvolInum, bi: &InodeUnpacked) -> Result<Vec<u8>>;

    /// Seconds and nanoseconds of @t, an inode time in the filesystem's units.
    fn time(&self, t: u64) -> (i64, u32);
}

/// @path of the image, for a message.
pub fn shown(path: &[Vec<u8>]) -> String {
    shorten(format!("/{}", escape(&path.join(&b'/'))))
}

/// @path of the host, for a message.
pub fn host_shown(path: &Path) -> String {
    shorten(escape_host(path))
}

pub fn mode(bi: &InodeUnpacked) -> u32 {
    bi.bi_mode.0.into()
}

/// @path's last name; the root's is empty.
pub fn leaf(path: &[Vec<u8>]) -> &[u8] {
    path.last().map_or(&[], Vec::as_slice)
}

/// The inode @path names, from the root.
pub fn resolve(img: &dyn Tree, path: &[Vec<u8>]) -> Result<(SubvolInum, InodeUnpacked)> {
    let mut inum = SubvolInum::ROOT;
    let mut bi = img.inode(inum)?;
    for (i, name) in path.iter().enumerate() {
        if Kind::from_mode(mode(&bi)) != Some(Kind::Dir) {
            return Err(Error::new(
                Class::NotFound,
                format!("{}: not a directory", shown(&path[..i])),
            ));
        }
        inum = img.lookup(inum, &bi, name)?.ok_or_else(|| {
            Error::new(
                Class::NotFound,
                format!("{}: no such file or directory", shown(&path[..=i])),
            )
        })?;
        bi = img.inode(inum)?;
    }
    Ok((inum, bi))
}

pub fn kind(bi: &InodeUnpacked) -> Result<Kind> {
    Kind::from_mode(mode(bi)).ok_or_else(|| {
        Error::new(
            Class::Read,
            format!("unknown file type, mode {:o}", mode(bi)),
        )
    })
}

/// @e, said of @path.
pub fn of(path: &[Vec<u8>], e: Error) -> Error {
    Error::new(e.class, format!("{}: {}", shown(path), e.msg))
}

/// An entry walk() came to.
#[derive(Clone)]
pub struct Entry {
    /// From the directory the walk started from.
    pub path: Vec<u8>,
    pub inum: SubvolInum,
    pub inode: InodeUnpacked,
    pub kind: Kind,
}

/// The entry @name, at @path, of directory @dir.
fn child(
    img: &dyn Tree,
    (dir, dir_u): (SubvolInum, &InodeUnpacked),
    name: &[u8],
    path: Vec<u8>,
) -> Result<Entry> {
    let inum = img
        .lookup(dir, dir_u, name)?
        .ok_or_else(|| Error::new(Class::Read, "listed but not found"))?;
    let inode = img.inode(inum)?;
    Ok(Entry {
        path,
        inum,
        kind: kind(&inode)?,
        inode,
    })
}

/// Every entry below the directory @top, at path @at, given to @visit: depth
/// first in byte order. One that cannot be read, or that @visit cannot, is
/// noted in @report and the walk goes on; but there is none without @top. Each
/// directory is entered once: one reached twice is damage, not a reason to loop.
/// The paths of deep ones would take memory by the square of the depth, so the
/// walk ends where Windows' paths do.
pub fn walk(
    img: &dyn Tree,
    at: &[Vec<u8>],
    top: (SubvolInum, InodeUnpacked),
    recursive: bool,
    report: &mut Report<'_>,
    visit: &mut dyn FnMut(&Entry) -> Result<()>,
) -> Result<()> {
    let mut seen = HashSet::from([(top.0.subvol, top.0.inum)]);
    let mut stack = vec![(Vec::new(), top.0, top.1)];
    while let Some((dir_path, dir, dir_u)) = stack.pop() {
        let (names, read) = img.readdir(dir, &dir_u);
        if dir_path.is_empty() && names.is_empty() {
            return read.map_err(|e| of(at, e));
        }
        report.past_unread(&below(at, &dir_path), read)?;
        let mut subdirs = Vec::new();
        for name in names {
            let path = join(&dir_path, &name);
            let shown = below(at, &path);
            let visited = child(img, (dir, &dir_u), &name, path).and_then(|e| {
                if recursive && e.kind == Kind::Dir && !winname::holds_path(&e.path) {
                    return Err(Error::new(
                        Class::Read,
                        "a directory whose path is longer than Windows can hold; \
                         neither it nor what is in it is given",
                    ));
                }
                visit(&e)?;
                if recursive && e.kind == Kind::Dir {
                    if !seen.insert((e.inum.subvol, e.inum.inum)) {
                        return Err(Error::new(
                            Class::Read,
                            "a directory reached twice: the image is damaged",
                        ));
                    }
                    subdirs.push((e.path, e.inum, e.inode));
                }
                Ok(())
            });
            report.past_unread(&shown, visited)?;
        }
        stack.extend(subdirs.into_iter().rev());
    }
    Ok(())
}

/// The path from the root of @rel, below the directory @at, whole and escaped.
pub fn below(at: &[Vec<u8>], rel: &[u8]) -> String {
    let mut path = at.to_vec();
    if !rel.is_empty() {
        path.extend(rel.split(|&b| b == b'/').map(<[u8]>::to_vec));
    }
    format!("/{}", escape(&path.join(&b'/')))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_are_shown_from_the_root() {
        let keep = [b"keep".to_vec()];
        for (at, rel, want) in [
            (&keep[..], &b""[..], "/keep"),
            (&keep[..], b"a/b c", "/keep/a/b c"),
            (&[], b"", "/"),
            (&[], b"x\n", "/x\\x0a"),
        ] {
            assert_eq!(below(at, rel), want);
        }
    }
}
