// SPDX-License-Identifier: GPL-2.0
//! `export`: the tree below a directory of the image, written to the host.

use crate::walk::{Tree, kind, leaf, resolve, shown, walk};
use crate::{host, within_limit};
use bcachefs_kernel::posix::inode::InodeUnpacked;
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Kind, join};
use bcw_core::names::escape;
use bcw_core::sparse::SparseFile;
use bcw_core::winname;
use std::collections::HashMap;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

/// A name the host can hold: checked by winname first, so it is UTF-8.
fn host_name(name: &[u8]) -> Result<&str> {
    std::str::from_utf8(name)
        .map_err(|_| Error::new(Class::Name, format!("{}: not UTF-8", escape(name))))
}

fn host_path(root: &Path, rel: &[u8]) -> Result<PathBuf> {
    let mut p = root.to_path_buf();
    for c in rel.split(|&b| b == b'/') {
        p.push(host_name(c)?);
    }
    Ok(p)
}

/// The tree below @path, into @dir. Every name is checked before anything is
/// written: a name Windows cannot hold stops the export whole, unmangled.
/// Symlinks and special files are not written yet (phase 2), and each one
/// skipped is said.
pub fn export(
    img: &dyn Tree,
    path: &[Vec<u8>],
    dir: &Path,
    max_output: u64,
    err: &mut dyn Write,
) -> Result<()> {
    let (top, top_u) = resolve(img, path)?;
    if kind(&top_u, leaf(path))? != Kind::Dir {
        return Err(Error::new(
            Class::Usage,
            format!("{}: not a directory", shown(path)),
        ));
    }

    let mut plan: Vec<(Vec<u8>, SubvolInum, InodeUnpacked, Kind)> = Vec::new();
    // in the order seen, which decides the problem reported
    let mut dir_names: Vec<(Vec<u8>, Vec<Vec<u8>>)> = Vec::new();
    let mut dir_index: HashMap<Vec<u8>, usize> = HashMap::new();
    walk(img, path, top, top_u, true, &mut |p, inum, bi| {
        let (parent, name) = match p.iter().rposition(|&b| b == b'/') {
            Some(i) => (&p[..i], &p[i + 1..]),
            None => (&p[..0], p),
        };
        match dir_index.get(parent) {
            Some(&i) => dir_names[i].1.push(name.to_vec()),
            None => {
                dir_index.insert(parent.to_vec(), dir_names.len());
                dir_names.push((parent.to_vec(), vec![name.to_vec()]));
            }
        }
        plan.push((p.to_vec(), inum, *bi, kind(bi, p)?));
        Ok(())
    })?;
    for (parent, names) in &dir_names {
        if let Some((name, problem)) = winname::first_problem(names.iter().map(Vec::as_slice)) {
            return Err(Error::new(
                Class::Name,
                format!(
                    "{}: {problem}; nothing was exported (Windows names are phase 2)",
                    shown(&[join(parent, &name)])
                ),
            ));
        }
    }

    let total = plan
        .iter()
        .filter(|(.., k)| *k == Kind::File)
        .fold(0u64, |sum, (_, _, bi, _)| sum.saturating_add(bi.bi_size));
    within_limit(&shown(path), total, max_output)?;

    std::fs::create_dir_all(dir).map_err(|e| host(dir.display(), e))?;
    let (mut files, mut dirs, mut skipped) = (0u64, 0u64, 0u64);
    for (p, inum, bi, k) in &plan {
        let to = host_path(dir, p)?;
        match k {
            Kind::Dir => {
                std::fs::create_dir(&to).map_err(|e| host(to.display(), e))?;
                dirs += 1;
            }
            Kind::File => {
                export_file(img, *inum, bi, &to, err)?;
                files += 1;
            }
            k => {
                let _ = writeln!(
                    err,
                    "bcw: {}: skipped, a {} is not exported yet",
                    escape(p),
                    match k {
                        Kind::Symlink => "symlink",
                        _ => "special file",
                    }
                );
                skipped += 1;
            }
        }
    }
    let _ = writeln!(
        err,
        "bcw: exported {files} files and {dirs} directories; skipped {skipped}"
    );
    Ok(())
}

fn export_file(
    img: &dyn Tree,
    inum: SubvolInum,
    bi: &InodeUnpacked,
    to: &Path,
    err: &mut dyn Write,
) -> Result<()> {
    let f = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(to)
        .map_err(|e| host(to.display(), e))?;
    let mut f = SparseFile::new(f);
    img.read_file(inum, bi, &mut |d| {
        f.write(d).map_err(|e| host(to.display(), e))
    })?;
    let f = f.finish().map_err(|e| host(to.display(), e))?;
    let (sec, nsec) = img.time(bi.bi_mtime);
    match host_time(sec, nsec) {
        Some(t) => f.set_modified(t).map_err(|e| host(to.display(), e)),
        None => {
            let _ = writeln!(
                err,
                "bcw: {}: mtime {sec}.{nsec:09} is out of this host's range; not set",
                to.display()
            );
            Ok(())
        }
    }
}

/// None when the host's clock cannot hold it: Windows' ends in 30828.
fn host_time(sec: i64, nsec: u32) -> Option<SystemTime> {
    let whole = Duration::from_secs(sec.unsigned_abs());
    let t = match sec < 0 {
        true => UNIX_EPOCH.checked_sub(whole),
        false => UNIX_EPOCH.checked_add(whole),
    }?;
    t.checked_add(Duration::from_nanos(nsec.into()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn host_time_never_overflows() {
        assert_eq!(host_time(0, 5), Some(UNIX_EPOCH + Duration::from_nanos(5)));
        assert_eq!(
            host_time(-1, 500_000_000),
            UNIX_EPOCH.checked_sub(Duration::from_millis(500))
        );
        for sec in [i64::MAX, i64::MIN] {
            let t = host_time(sec, 999_999_999);
            if cfg!(windows) {
                assert_eq!(t, None);
            }
        }
    }

    #[test]
    fn host_paths_follow_the_image_path() {
        let p = host_path(Path::new("out"), b"a/b c").unwrap_or_default();
        assert_eq!(p, Path::new("out").join("a").join("b c"));
        assert_eq!(
            host_path(Path::new("out"), b"a/\xff").map_err(|e| e.class),
            Err(Class::Name)
        );
    }
}
