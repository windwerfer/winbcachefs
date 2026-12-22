// SPDX-License-Identifier: GPL-2.0
//! bcw, the winbcachefs image reader: `show-super`, `list`, `cat`, `export`
//! and `subvolumes` on a bcachefs image file, read-only, through bcachefs's own
//! `fs/`. Every failure is an error with a stable exit code
//! (`bcw_core::error::Class`), never a panic of ours.

pub mod damage;
pub mod engine;
mod unlock;

use bcachefs_kernel::posix::inode::InodeUnpacked;
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcw_core::cli::{self, Command, Source};
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Entry, Kind, join};
use bcw_core::names::escape;
use bcw_core::sparse::SparseFile;
use bcw_core::winname;
use damage::Damage;
use engine::Image;
use std::collections::{HashMap, HashSet};
use std::ffi::OsString;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const UPSTREAM: &str = include_str!("../../../UPSTREAM");

fn upstream_short() -> &'static str {
    UPSTREAM
        .lines()
        .find_map(|l| l.strip_prefix("short="))
        .unwrap_or("unknown")
}

fn host(what: impl std::fmt::Display, e: std::io::Error) -> Error {
    Error::new(Class::HostIo, format!("{what}: {e}"))
}

fn write_out(out: &mut dyn Write, bytes: &[u8]) -> Result<()> {
    out.write_all(bytes).map_err(|e| host("standard output", e))
}

/// Runs @args (without the program name); the exit code.
pub fn run(args: &[OsString], out: &mut dyn Write, err: &mut dyn Write) -> i32 {
    let r = cli::parse(args).and_then(|c| dispatch(c, out, err));
    let flushed = out.flush();
    match r.and_then(|()| flushed.map_err(|e| host("standard output", e))) {
        Ok(()) => 0,
        Err(e) => {
            let _ = writeln!(err, "bcw: {e}");
            e.class.exit_code()
        }
    }
}

fn dispatch(c: Command, out: &mut dyn Write, err: &mut dyn Write) -> Result<()> {
    match c {
        Command::Help => write_out(out, format!("{}\n", cli::USAGE).as_bytes()),
        Command::Version => write_out(
            out,
            format!(
                "bcw {} (winbcachefs {}, bcachefs-tools {} with the winbcachefs patches)\n",
                env!("CARGO_PKG_VERSION"),
                option_env!("BCW_COMMIT").unwrap_or("commit unknown"),
                upstream_short()
            )
            .as_bytes(),
        ),
        Command::ShowSuper { source } => {
            let img = Image::open_super(&source)?;
            write_out(out, img.super_text()?.as_bytes())
        }
        Command::List {
            source,
            path,
            recursive,
        } => reading(&source, err, |img, _| list(img, &path, recursive, out)),
        Command::Cat {
            source,
            path,
            max_output,
        } => reading(&source, err, |img, _| cat(img, &path, max_output, out)),
        Command::Export {
            source,
            dir,
            path,
            max_output,
        } => reading(&source, err, |img, err| {
            export(img, &path, &dir, max_output, err)
        }),
        Command::Subvolumes { source } => reading(&source, err, |img, _| {
            for s in img.subvolumes()? {
                write_out(out, format!("{}\n", s.line()).as_bytes())?;
            }
            Ok(())
        }),
    }
}

/// @command on @source's filesystem. If `fs/` lost data on the way, it fails,
/// whatever the command could give.
fn reading(
    source: &Source,
    err: &mut dyn Write,
    command: impl FnOnce(&Image, &mut dyn Write) -> Result<()>,
) -> Result<()> {
    let img = Image::open(source)?;
    let done = command(&img, err);
    let damage = img.damage();
    if damage.is_none() && img.torn() {
        let _ = writeln!(err, "bcw: {TORN}");
    }
    outcome(done, damage, err)
}

/// A power cut leaves the last write to the journal half done, and leaving it
/// out is right; a damaged one looks the same, so it is said and no error.
const TORN: &str = "note: the last changes before a crash or power cut were incomplete and are \
                    left out; this is the state just before them.";

/// A command's result on an image with @damage: an error it ended with stays
/// its error, the damage said before it.
fn outcome(done: Result<()>, damage: Option<Damage>, err: &mut dyn Write) -> Result<()> {
    let Some(damage) = damage else {
        return done;
    };
    if done.is_err() {
        let _ = writeln!(err, "bcw: {damage}");
        return done;
    }
    Err(Error::new(Class::Read, damage.to_string()))
}

fn shown(path: &[Vec<u8>]) -> String {
    format!("/{}", escape(&path.join(&b'/')))
}

fn mode(bi: &InodeUnpacked) -> u32 {
    bi.bi_mode.0.into()
}

/// @path's last name; the root's is empty.
fn leaf(path: &[Vec<u8>]) -> &[u8] {
    path.last().map_or(&[], Vec::as_slice)
}

/// The inode @path names, from the root.
fn resolve(img: &Image, path: &[Vec<u8>]) -> Result<(SubvolInum, InodeUnpacked)> {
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

fn kind(bi: &InodeUnpacked, path: &[u8]) -> Result<Kind> {
    Kind::from_mode(mode(bi)).ok_or_else(|| {
        Error::new(
            Class::Read,
            format!("{}: unknown file type, mode {:o}", escape(path), mode(bi)),
        )
    })
}

fn entry(img: &Image, path: Vec<u8>, inum: SubvolInum, bi: &InodeUnpacked) -> Result<Entry> {
    let kind = kind(bi, &path)?;
    let (mtime_sec, mtime_nsec) = img.time(bi.bi_mtime);
    let target = match kind {
        Kind::Symlink => Some(img.readlink(inum, bi)?),
        _ => None,
    };
    Ok(Entry {
        path,
        kind,
        perm: mode(bi) & 0o7777,
        size: bi.bi_size,
        mtime_sec,
        mtime_nsec,
        target,
    })
}

/// A directory's children: name, inode number, inode.
fn children(
    img: &Image,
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
type Visit<'a> = dyn FnMut(&[u8], SubvolInum, &InodeUnpacked) -> Result<()> + 'a;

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
fn walk(
    img: &Image,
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

fn list(img: &Image, path: &[Vec<u8>], recursive: bool, out: &mut dyn Write) -> Result<()> {
    let (inum, bi) = resolve(img, path)?;
    if kind(&bi, leaf(path))? != Kind::Dir {
        let line = entry(img, leaf(path).to_vec(), inum, &bi)?.line();
        return write_out(out, format!("{line}\n").as_bytes());
    }
    walk(img, path, inum, bi, recursive, &mut |p, inum, bi| {
        let line = entry(img, p.to_vec(), inum, bi)?.line();
        write_out(out, format!("{line}\n").as_bytes())
    })
}

/// Refuses @bytes of output past @max, before anything is written.
fn within_limit(what: &str, bytes: u64, max: u64) -> Result<()> {
    if bytes <= max {
        return Ok(());
    }
    Err(Error::new(
        Class::TooBig,
        format!(
            "{what}: {bytes} bytes (holes included), more than the output limit of {max}; \
             nothing was written (raise it with --max-output BYTES, or --no-limit)"
        ),
    ))
}

fn cat(img: &Image, path: &[Vec<u8>], max_output: u64, out: &mut dyn Write) -> Result<()> {
    let (inum, bi) = resolve(img, path)?;
    match kind(&bi, leaf(path))? {
        Kind::File => {
            within_limit(&shown(path), bi.bi_size, max_output)?;
            img.read_file(inum, &bi, &mut |d| write_out(out, d))
        }
        k => Err(Error::new(
            Class::Usage,
            format!("{}: not a regular file (type {})", shown(path), k.letter()),
        )),
    }
}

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
fn export(
    img: &Image,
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
    img: &Image,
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

    fn run_args(a: &[&str]) -> (i32, String, String) {
        let args: Vec<OsString> = a.iter().map(OsString::from).collect();
        let (mut out, mut err) = (Vec::new(), Vec::new());
        let code = run(&args, &mut out, &mut err);
        (
            code,
            String::from_utf8_lossy(&out).into_owned(),
            String::from_utf8_lossy(&err).into_owned(),
        )
    }

    #[test]
    fn help_and_version() {
        let (code, out, _) = run_args(&[]);
        assert_eq!(code, 0);
        assert!(out.starts_with("usage: bcw"));
        let (code, out, _) = run_args(&["version"]);
        assert_eq!(code, 0);
        assert!(out.starts_with("bcw ") && out.contains(upstream_short()));
        assert_ne!(upstream_short(), "unknown");
    }

    #[test]
    fn usage_errors_exit_2() {
        let (code, out, err) = run_args(&["frobnicate"]);
        assert_eq!((code, out.as_str()), (2, ""));
        assert!(err.starts_with("bcw: unknown command"));
    }

    #[test]
    fn a_missing_image_is_a_host_error() {
        let missing = std::env::temp_dir().join("bcw-test-no-such-image.img");
        let p = missing.to_str().unwrap_or("bcw-test-no-such-image.img");
        for cmd in [
            &["list", p][..],
            &["cat", p, "a"],
            &["show-super", p],
            &["subvolumes", p],
        ] {
            let (code, _, err) = run_args(cmd);
            assert_eq!(code, Class::HostIo.exit_code(), "{cmd:?}: {err}");
            assert!(err.contains("bcw-test-no-such-image.img"));
        }
    }

    #[test]
    fn a_damaged_image_never_ends_well() {
        let damage = || Some(Damage::of_btrees(&["snapshots"]));
        let mut err = Vec::new();
        assert_eq!(outcome(Ok(()), None, &mut err), Ok(()));
        let e = outcome(Ok(()), damage(), &mut err).unwrap_err();
        assert_eq!(e.class, Class::Read);
        assert!(e.msg.ends_with("(Damaged: btrees: snapshots)"), "{}", e.msg);
        assert!(err.is_empty(), "run() says the error");

        let missing = || Error::new(Class::NotFound, "/a: no such file or directory");
        assert_eq!(outcome(Err(missing()), damage(), &mut err), Err(missing()));
        assert!(String::from_utf8_lossy(&err).starts_with("bcw: the image is damaged"));
    }

    #[test]
    fn output_over_the_limit_is_refused() {
        assert!(within_limit("/f", 10, 10).is_ok());
        let e = within_limit("/f", 11, 10).unwrap_err();
        assert_eq!(e.class, Class::TooBig);
        assert!(e.msg.contains("--no-limit"), "{}", e.msg);
    }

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
