// SPDX-License-Identifier: GPL-2.0
//! The tree in an image: a path followed from the root, and every entry below
//! a directory.

use bcachefs_kernel::posix::inode::InodeUnpacked;
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Kind, join};
use bcw_core::names::escape;
use std::collections::HashSet;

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

    /// The names in directory @dir, without `.` and `..`, in byte order.
    fn readdir(&self, dir: SubvolInum, dir_u: &InodeUnpacked) -> Result<Vec<Vec<u8>>>;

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

pub fn shown(path: &[Vec<u8>]) -> String {
    format!("/{}", escape(&path.join(&b'/')))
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

pub fn kind(bi: &InodeUnpacked, path: &[u8]) -> Result<Kind> {
    Kind::from_mode(mode(bi)).ok_or_else(|| {
        Error::new(
            Class::Read,
            format!("{}: unknown file type, mode {:o}", escape(path), mode(bi)),
        )
    })
}

/// A directory's children: name, inode number, inode.
fn children(
    img: &dyn Tree,
    dir: SubvolInum,
    dir_u: &InodeUnpacked,
) -> Result<Vec<(Vec<u8>, SubvolInum, InodeUnpacked)>> {
    let mut out = Vec::new();
    for name in img.readdir(dir, dir_u)? {
        let Some(inum) = img.lookup(dir, dir_u, &name)? else {
            return Err(Error::new(
                Class::Read,
                format!("{}: listed but not found", escape(&name)),
            ));
        };
        let bi = img.inode(inum)?;
        out.push((name, inum, bi));
    }
    Ok(out)
}

/// What walk() calls for each entry: its path, inode number and inode.
pub type Visit<'a> = dyn FnMut(&[u8], SubvolInum, &InodeUnpacked) -> Result<()> + 'a;

/// @e, said of the directory @rel below @at (the path walk() started from).
fn in_dir(at: &[Vec<u8>], rel: &[u8], e: Error) -> Error {
    let mut path = at.to_vec();
    if !rel.is_empty() {
        path.extend(rel.split(|&b| b == b'/').map(<[u8]>::to_vec));
    }
    Error::new(e.class, format!("{}: {}", shown(&path), e.msg))
}

/// Every entry below @top, the directory at path @at, depth first in byte
/// order, each directory once: a directory reached twice is a damaged
/// image, not a reason to loop. A directory that cannot be read is named.
pub fn walk(
    img: &dyn Tree,
    at: &[Vec<u8>],
    top: SubvolInum,
    top_u: InodeUnpacked,
    recursive: bool,
    visit: &mut Visit<'_>,
) -> Result<()> {
    let mut seen = HashSet::new();
    seen.insert((top.subvol, top.inum));
    let mut stack = vec![(Vec::new(), top, top_u)];
    while let Some((path, dir, dir_u)) = stack.pop() {
        let mut subdirs = Vec::new();
        let entries = children(img, dir, &dir_u).map_err(|e| in_dir(at, &path, e))?;
        for (name, inum, bi) in entries {
            let p = join(&path, &name);
            visit(&p, inum, &bi)?;
            if recursive && kind(&bi, &p)? == Kind::Dir {
                if !seen.insert((inum.subvol, inum.inum)) {
                    return Err(Error::new(
                        Class::Read,
                        format!(
                            "{}: a directory reached twice: the image is damaged",
                            escape(&p)
                        ),
                    ));
                }
                subdirs.push((p, inum, bi));
            }
        }
        stack.extend(subdirs.into_iter().rev());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_directory_that_cannot_be_read_is_named() {
        let e = || Error::new(Class::Read, "reading a directory: ENOENT");
        let keep = [b"keep".to_vec()];
        for (at, rel, want) in [
            (&keep[..], &b""[..], "/keep: reading a directory: ENOENT"),
            (
                &keep[..],
                b"a/b c",
                "/keep/a/b c: reading a directory: ENOENT",
            ),
            (&[], b"", "/: reading a directory: ENOENT"),
            (&[], b"x\n", "/x\\x0a: reading a directory: ENOENT"),
        ] {
            let got = in_dir(at, rel, e());
            assert_eq!((got.class, got.msg.as_str()), (Class::Read, want));
        }
    }
}
