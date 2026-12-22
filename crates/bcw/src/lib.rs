// SPDX-License-Identifier: GPL-2.0
//! bcw, the winbcachefs image reader: `show-super`, `list`, `cat`, `export`
//! and `subvolumes` on a bcachefs image file, read-only, through bcachefs's own
//! `fs/`. Every failure is an error with a stable exit code
//! (`bcw_core::error::Class`), never a panic of ours.

pub mod damage;
pub mod engine;
mod export;
mod unlock;
mod walk;

use bcachefs_kernel::posix::inode::InodeUnpacked;
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcw_core::cli::{self, Command, Source};
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Entry, Kind};
use damage::Damage;
use engine::Image;
use export::export;
use std::ffi::OsString;
use std::io::Write;
use walk::{Tree, kind, leaf, mode, resolve, shown, walk};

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

fn entry(img: &dyn Tree, path: Vec<u8>, inum: SubvolInum, bi: &InodeUnpacked) -> Result<Entry> {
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

fn list(img: &dyn Tree, path: &[Vec<u8>], recursive: bool, out: &mut dyn Write) -> Result<()> {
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

fn cat(img: &dyn Tree, path: &[Vec<u8>], max_output: u64, out: &mut dyn Write) -> Result<()> {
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

#[cfg(test)]
mod tests {
    use super::*;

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
}
