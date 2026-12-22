// SPDX-License-Identifier: GPL-2.0
//! `export`: the tree below a directory of the image, written to the host.

use crate::report::Report;
use crate::walk::{Entry, Tree, below, kind, of, resolve, shown, walk};
use crate::{host, within_limit};
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Kind, join};
use bcw_core::names::escape;
use bcw_core::sparse::SparseFile;
use bcw_core::winname;
use std::collections::{HashMap, HashSet};
use std::fs::File;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

/// A file being exported.
pub trait Out {
    /// @data at the end of what was written so far.
    fn write(&mut self, data: &[u8]) -> io::Result<()>;

    /// The file, all of it written.
    fn finish(self: Box<Self>) -> io::Result<File>;
}

impl Out for SparseFile {
    fn write(&mut self, data: &[u8]) -> io::Result<()> {
        SparseFile::write(self, data)
    }

    fn finish(self: Box<Self>) -> io::Result<File> {
        SparseFile::finish(*self)
    }
}

/// What makes the files of an export: create(), or a test's.
pub type Create<'a> = dyn Fn(&Path) -> io::Result<Box<dyn Out>> + 'a;

/// A new file at @path; one that is there is left alone, an error.
pub fn create(path: &Path) -> io::Result<Box<dyn Out>> {
    let f = File::options().write(true).create_new(true).open(path)?;
    Ok(Box::new(SparseFile::new(f)))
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
/// skipped is said. What cannot be read is noted in @report, and the rest is
/// exported.
pub fn export(
    img: &dyn Tree,
    create: &Create<'_>,
    path: &[Vec<u8>],
    dir: &Path,
    max_output: u64,
    report: &mut Report<'_>,
) -> Result<()> {
    let (top, top_u) = resolve(img, path)?;
    if kind(&top_u).map_err(|e| of(path, e))? != Kind::Dir {
        return Err(Error::new(
            Class::Usage,
            format!("{}: not a directory", shown(path)),
        ));
    }
    let mut plan = Vec::new();
    walk(img, path, (top, top_u), true, report, &mut |e| {
        plan.push(e.clone());
        Ok(())
    })?;
    check_names(&plan)?;
    let total = plan
        .iter()
        .filter(|e| e.kind == Kind::File)
        .fold(0u64, |sum, e| sum.saturating_add(e.inode.bi_size));
    within_limit(&shown(path), total, max_output)?;

    std::fs::create_dir_all(dir).map_err(|e| host(dir.display(), &e))?;
    let mut export = Export {
        img,
        create,
        at: path,
        dir,
        names: plan.iter().map(|e| folded(&e.path)).collect(),
        files: 0,
        dirs: 0,
        skipped: 0,
    };
    let done = plan.iter().try_for_each(|e| export.entry(e, report));
    report.say(format_args!(
        "exported {} files and {} directories; skipped {}",
        export.files, export.dirs, export.skipped
    ));
    done
}

/// Refuses a @plan with a name Windows cannot hold: the first one, in the
/// order of the walk.
fn check_names(plan: &[Entry]) -> Result<()> {
    let mut dirs: Vec<(&[u8], Vec<&[u8]>)> = Vec::new();
    let mut index: HashMap<&[u8], usize> = HashMap::new();
    for e in plan {
        let (parent, name) = match e.path.iter().rposition(|&b| b == b'/') {
            Some(i) => (&e.path[..i], &e.path[i + 1..]),
            None => (&e.path[..0], &e.path[..]),
        };
        let i = *index.entry(parent).or_insert_with(|| {
            dirs.push((parent, Vec::new()));
            dirs.len() - 1
        });
        dirs[i].1.push(name);
    }
    for (parent, names) in dirs {
        if let Some((name, problem)) = winname::first_problem(names) {
            return Err(Error::new(
                Class::Name,
                format!(
                    "{}: {problem}; nothing was exported (Windows names are phase 2)",
                    shown(&[join(parent, &name)])
                ),
            ));
        }
    }
    Ok(())
}

/// @path as Windows compares names, near enough: winname's own way.
fn folded(path: &[u8]) -> String {
    String::from_utf8_lossy(path).to_lowercase()
}

/// Whether every other file would meet @e too, or, for a file that is there
/// already, @dir is not the place for this export.
fn ends_the_export(e: &io::Error) -> bool {
    use io::ErrorKind::{AlreadyExists, QuotaExceeded, ReadOnlyFilesystem, StorageFull};
    matches!(
        e.kind(),
        AlreadyExists | QuotaExceeded | ReadOnlyFilesystem | StorageFull
    )
}

/// Why a file was not exported whole.
enum Failed {
    /// The image does not give it: the error, and how much was written.
    Read(Error, u64),
    /// The host does not take it.
    Host(io::Error),
}

struct Export<'a> {
    img: &'a dyn Tree,
    create: &'a Create<'a>,
    at: &'a [Vec<u8>],
    dir: &'a Path,
    /// Every path exported, folded().
    names: HashSet<String>,
    files: u64,
    dirs: u64,
    skipped: u64,
}

impl Export<'_> {
    /// @e exported, skipped, or noted in @report; an error ends the export.
    fn entry(&mut self, e: &Entry, report: &mut Report<'_>) -> Result<()> {
        let to = host_path(self.dir, &e.path)?;
        let written = match e.kind {
            Kind::Dir => std::fs::create_dir(&to).map(|()| self.dirs += 1),
            Kind::File => match self.file(e, &to, report) {
                Ok(()) => {
                    self.files += 1;
                    Ok(())
                }
                Err(Failed::Host(e)) => Err(e),
                Err(Failed::Read(why, have)) => {
                    let part = self.set_aside(e, &to, have);
                    report.unread(&below(self.at, &e.path), format_args!("{why}; {part}"));
                    Ok(())
                }
            },
            k => {
                report.say(format_args!(
                    "{}: skipped, a {} is not exported yet",
                    escape(&e.path),
                    match k {
                        Kind::Symlink => "symlink",
                        _ => "special file",
                    }
                ));
                self.skipped += 1;
                Ok(())
            }
        };
        match written {
            Err(why) if ends_the_export(&why) => {
                let why = host(to.display(), &why);
                Err(Error::new(
                    why.class,
                    format!("{}; the export stopped here", why.msg),
                ))
            }
            Err(why) => {
                report.unwritten(&below(self.at, &e.path), host(to.display(), &why));
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    /// The file @e at @to. If the host fails, nothing is left there; if the
    /// image does, what was read of it is, for set_aside().
    fn file(
        &self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let mut out = (self.create)(to).map_err(Failed::Host)?;
        let (mut have, mut refused) = (0, None);
        let read = self.img.read_file(e.inum, &e.inode, &mut |d| {
            have += d.len() as u64;
            out.write(d).map_err(|e| {
                let said = host(to.display(), &e);
                refused = Some(e);
                said
            })
        });
        let finished = match refused {
            Some(e) => {
                drop(out);
                Err(e)
            }
            None => out.finish(),
        };
        let f = finished.map_err(|e| Failed::Host(removed(to, e)))?;
        read.map_err(|e| Failed::Read(e, have))?;
        self.set_time(e, &f, to, report);
        Ok(())
    }

    /// A file whose time cannot be set is whole all the same: it is said.
    fn set_time(&self, e: &Entry, f: &File, to: &Path, report: &mut Report<'_>) {
        let (sec, nsec) = self.img.time(e.inode.bi_mtime);
        match host_time(sec, nsec) {
            Some(t) => {
                if let Err(why) = f.set_modified(t) {
                    report.unwritten(
                        &below(self.at, &e.path),
                        format_args!("exported, but its time could not be set: {why}"),
                    );
                }
            }
            None => report.say(format_args!(
                "{}: mtime {sec}.{nsec:09} is out of this host's range; not set",
                to.display()
            )),
        }
    }

    /// The first @have bytes of @e, at @to, under a name that says what they
    /// are, or removed if there is none; where they are now, in words.
    fn set_aside(&self, e: &Entry, to: &Path, have: u64) -> String {
        if have != 0
            && let Some(part) = self.part_name(e, to)
        {
            if std::fs::rename(to, &part).is_ok() {
                return format!(
                    "its first {have} of {} bytes are in {}",
                    e.inode.bi_size,
                    part.display()
                );
            }
            // the empty file part_name() made; what is left of it does no harm
            let _ = std::fs::remove_file(&part);
        }
        match std::fs::remove_file(to) {
            Ok(()) => "nothing of it was exported".into(),
            Err(why) => format!(
                "{} is INCOMPLETE and could not be removed ({why}): delete it",
                to.display()
            ),
        }
    }

    /// A name for a part of @e beside @to that no entry of the image has, made
    /// here as an empty file, so that renaming to it overwrites nobody's.
    fn part_name(&self, e: &Entry, to: &Path) -> Option<PathBuf> {
        for n in 1..=MAX_PART_NAMES {
            let suffix = match n {
                1 => ".incomplete".into(),
                n => format!(".incomplete-{n}"),
            };
            if self.names.contains(&(folded(&e.path) + &suffix)) {
                continue;
            }
            let mut part = to.as_os_str().to_owned();
            part.push(suffix);
            match File::options().write(true).create_new(true).open(&part) {
                Ok(_) => return Some(part.into()),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
                Err(_) => return None,
            }
        }
        None
    }
}

/// How many names are tried for a part of a file.
const MAX_PART_NAMES: u32 = 100;

/// @e, the file at @to removed, which it left incomplete.
fn removed(to: &Path, e: io::Error) -> io::Error {
    match std::fs::remove_file(to) {
        Ok(()) => e,
        Err(why) => io::Error::new(
            e.kind(),
            format!("{e}; the file is INCOMPLETE and could not be removed ({why}): delete it"),
        ),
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
    use crate::ended;
    use crate::test_tree::{PIECE, Scratch, TestTree, disk_with};

    /// An export of @img to @to: the exit code, and what it said.
    fn exported_by(create: &Create<'_>, img: &TestTree, to: &Scratch) -> (i32, String) {
        ended(|report| export(img, create, &[], &to.0, u64::MAX, report))
    }

    fn exported(img: &TestTree, to: &Scratch) -> (i32, String) {
        exported_by(&create, img, to)
    }

    /// @said without the first part of its lines, each `bcw: `.
    fn lines(said: &str) -> Vec<&str> {
        said.lines()
            .map(|l| l.strip_prefix("bcw: ").unwrap())
            .collect()
    }

    #[test]
    fn a_file_that_cannot_be_read_does_not_end_the_export() {
        let to = Scratch::new("unreadable");
        let img = TestTree::new()
            .dir("d")
            .file("d/a", b"one")
            .file_cut("d/b", b"two", 0)
            .file("d/c", b"three")
            .file("z", b"four");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["d/", "d/a", "d/c", "z"]);
        assert_eq!(to.read("d/c"), b"three");
        let lines = lines(&said);
        assert_eq!(
            lines,
            [
                "not read: /d/b: reading file data: EIO; nothing of it was exported",
                "exported 3 files and 1 directories; skipped 0",
                "not read, in all: 1. What is in an unreadable directory is not counted.",
            ]
        );
    }

    #[test]
    fn a_directory_or_an_inode_that_cannot_be_read_does_not_end_the_export() {
        let to = Scratch::new("dir");
        let img = TestTree::new()
            .no_inode("a")
            .dir("bad")
            .file("bad/early", b"1")
            .cut_dir("bad")
            .dir("good")
            .file("good/f", b"2");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bad/", "bad/early", "good/", "good/f"]);
        assert!(said.starts_with("bcw: not read: /a: inode 1:"), "{said}");
        assert!(said.contains("\nbcw: not read: /bad: reading a directory: EIO\n"));
        assert!(said.contains("\nbcw: not read, in all: 2."));
    }

    #[test]
    fn the_part_of_a_file_that_was_read_never_has_the_file_s_name() {
        let to = Scratch::new("half");
        let data = vec![7; 3 * PIECE];
        let img = TestTree::new()
            .file_cut("f", &data, PIECE)
            .file("F.incomplete", b"the image's own")
            .file("g", b"good");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["F.incomplete", "f.incomplete-2", "g"]);
        assert_eq!(to.read("f.incomplete-2"), data[..PIECE]);
        assert_eq!(to.read("F.incomplete"), b"the image's own");
        let part = to.0.join("f.incomplete-2");
        assert_eq!(
            lines(&said)[0],
            format!(
                "not read: /f: reading file data: EIO; its first 4096 of 12288 bytes are in {}",
                part.display()
            )
        );
    }

    #[test]
    fn a_part_that_cannot_be_renamed_is_removed() {
        let to = Scratch::new("long");
        let name = "x".repeat(255);
        let img = TestTree::new().file_cut(&name, &[7; 2 * PIECE], PIECE);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), [""; 0]);
        assert!(said.contains("EIO; nothing of it was exported\n"), "{said}");
    }

    #[test]
    fn a_full_disk_ends_the_export_at_once() {
        let to = Scratch::new("full");
        let img = TestTree::new()
            .file("a", &[1; PIECE])
            .file_cut("b", b"unreadable", 0)
            .file("c", &[2; 3 * PIECE])
            .file("d", b"small");
        let (code, said) = exported_by(&disk_with(2 * PIECE), &img, &to);
        assert_eq!(code, 3, "{said}");
        assert_eq!(to.holds(), ["a"]);
        let lines = lines(&said);
        assert!(lines[0].starts_with("not read: /b: "), "{said}");
        assert!(lines[2].starts_with("not read, in all: 1."), "{said}");
        let c = to.0.join("c").display().to_string();
        assert!(lines[3].starts_with(&c), "{said}");
        assert!(lines[3].ends_with("; the export stopped here"), "{said}");
        assert_eq!(lines.len(), 4);
    }

    #[test]
    fn an_existing_file_is_left_alone_and_ends_the_export() {
        let to = Scratch::new("exists");
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("b"), b"mine").unwrap();
        let img = TestTree::new()
            .file("a", b"1")
            .file("b", b"2")
            .file("c", b"3");
        assert_eq!(exported(&img, &to).0, 3);
        assert_eq!(to.holds(), ["a", "b"]);
        assert_eq!(to.read("b"), b"mine");
    }

    /// Windows holds this name, Linux does not: 255 bytes are its limit.
    #[cfg(not(windows))]
    #[test]
    fn a_name_the_target_refuses_does_not_end_the_export() {
        let to = Scratch::new("name");
        let img = TestTree::new()
            .file("a", b"1")
            .file(&"\u{e9}".repeat(200), b"2")
            .file_cut("b", b"3", 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 3, "{said}");
        assert_eq!(to.holds(), ["a"]);
        let lines = lines(&said);
        assert!(lines[1].starts_with("not written: /\u{e9}"), "{said}");
        assert!(lines[3].starts_with("not read, in all: 1."));
        assert!(lines[4].starts_with("not written, or not whole, in all: 1."));
    }

    #[test]
    fn more_failures_than_lines_are_still_counted() {
        let to = Scratch::new("many");
        let img = (0..250).fold(TestTree::new().file("z", b"last"), |img, i| {
            img.file_cut(&format!("f{i:03}"), b"x", 0)
        });
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(to.holds(), ["z"]);
        let lines = lines(&said);
        assert_eq!(lines.len(), 103, "{said}");
        assert!(lines[99].starts_with("not read: /f099: "));
        assert_eq!(lines[100], "not read: more, only counted from here on");
        assert!(lines[102].starts_with("not read, in all: 250."));
    }

    #[test]
    fn an_unreadable_top_or_a_name_windows_cannot_hold_exports_nothing() {
        for (name, img, want, line) in [
            (
                "top",
                TestTree::new().cut_dir(""),
                6,
                "/: reading a directory: EIO",
            ),
            (
                "bad-name",
                TestTree::new()
                    .file("a", b"1")
                    .file("b:", b"2")
                    .no_inode("c"),
                7,
                "/b:: contains ':', reserved on Windows; nothing was exported \
                 (Windows names are phase 2)",
            ),
        ] {
            let to = Scratch::new(name);
            let (code, said) = exported(&img, &to);
            assert_eq!(code, want, "{said}");
            assert_eq!(lines(&said).last(), Some(&line));
            assert!(!to.0.exists());
        }
    }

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
