// SPDX-License-Identifier: GPL-2.0
//! `export`: the tree below a directory of the image, written to the host.

use crate::report::Report;
use crate::walk::{Entry, Tree, below, host_shown, kind, of, resolve, shown, walk};
use crate::{advice, host, within_limit};
use bcw_core::error::{Class, Error, Result};
use bcw_core::listing::{Kind, join};
use bcw_core::names::{escape, shorten};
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
/// exported. The sizes of all files are checked first too: more than
/// @max_output exports nothing, but of a damaged image a single file with more
/// is left out, as its size may be the damage.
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
    let damaged = report.any_unread() || img.damaged();
    if damaged {
        plan.retain(|e| {
            let fits = e.kind != Kind::File || e.inode.bi_size <= max_output;
            if !fits {
                report.unread(
                    &below(path, &e.path),
                    format_args!(
                        "it claims {} bytes, more than the output limit of {max_output}; \
                         nothing of it was exported",
                        e.inode.bi_size
                    ),
                );
            }
            fits
        });
    }
    let total = plan
        .iter()
        .filter(|e| e.kind == Kind::File)
        .fold(0u64, |sum, e| sum.saturating_add(e.inode.bi_size));
    let advice = advice(
        damaged,
        "sizes may be wrong: export its directories one at a time",
    );
    within_limit(&shown(path), total, max_output, &advice)?;

    std::fs::create_dir_all(dir).map_err(|e| host(host_shown(dir), &e))?;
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
    /// The image does not give it: the error, and what is left of it.
    Read(Error, String),
    /// The host does not take it.
    Host(io::Error),
    /// It is whole, but under the name of a part, this one.
    Unnamed(io::Error, PathBuf),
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
                Err(Failed::Read(why, left)) => {
                    report.unread(&below(self.at, &e.path), format_args!("{why}; {left}"));
                    Ok(())
                }
                Err(Failed::Unnamed(why, part)) => {
                    report.unwritten(
                        &below(self.at, &e.path),
                        format_args!(
                            "all of it is in {}, which could not be renamed: {why}",
                            host_shown(&part)
                        ),
                    );
                    Ok(())
                }
            },
            k => {
                report.say(format_args!(
                    "{}: skipped, a {} is not exported yet",
                    shorten(escape(&e.path)),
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
                let why = host(host_shown(&to), &why);
                Err(Error::new(
                    why.class,
                    format!("{}; the export stopped here", why.msg),
                ))
            }
            Err(why) => {
                report.unwritten(&below(self.at, &e.path), host(host_shown(&to), &why));
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    /// The file @e at @to. One read in several pieces has a name that says it
    /// is a part until it is whole, which it stays if bcw is killed; a small one
    /// is written at once, without the time a rename takes. If the host fails,
    /// nothing is left there; if the image does, the part that was read.
    fn file(
        &self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let part = match e.inode.bi_size > self.img.piece() {
            true => self.part_file(e, to).map_err(Failed::Host)?,
            false => None,
        };
        let (at, mut out) = match part {
            Some(part) => part,
            None => (to.into(), (self.create)(to).map_err(Failed::Host)?),
        };
        let (mut have, mut refused) = (0, None);
        let read = self.img.read_file(e.inum, &e.inode, &mut |d| {
            have += d.len() as u64;
            out.write(d).map_err(|e| {
                let said = host(host_shown(&at), &e);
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
        let f = finished.map_err(|e| Failed::Host(removed(&at, e)))?;
        if let Err(why) = read {
            drop(f);
            let left = left_of(e.inode.bi_size, have, &at, at != to);
            return Err(Failed::Read(why, left));
        }
        self.set_time(e, &f, to, report);
        drop(f);
        match at == to {
            true => Ok(()),
            false => named(&at, to).map_err(|why| Failed::Unnamed(why, at)),
        }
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
                host_shown(to)
            )),
        }
    }

    /// A new file for the parts of @e beside @to, under a name no entry of the
    /// image has. None if there can be none, as when @to's is as long as a name
    /// can be. An error if @to is taken, before all of @e is read for nothing.
    fn part_file(&self, e: &Entry, to: &Path) -> io::Result<Option<(PathBuf, Box<dyn Out>)>> {
        free(to)?;
        for n in 1..=MAX_PART_NAMES {
            let suffix = match n {
                1 => ".incomplete".into(),
                n => format!(".incomplete-{n}"),
            };
            if self
                .names
                .contains(&folded(&[&e.path, suffix.as_bytes()].concat()))
            {
                continue;
            }
            let mut part = to.as_os_str().to_owned();
            part.push(suffix);
            match (self.create)(part.as_ref()) {
                Ok(out) => return Ok(Some((part.into(), out))),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
                Err(_) => return Ok(None),
            }
        }
        Ok(None)
    }
}

/// Where the first @have of @size bytes of a file are, in words: at @at, if
/// that name says that it is a @part; otherwise it is removed.
fn left_of(size: u64, have: u64, at: &Path, part: bool) -> String {
    if part && have != 0 {
        return format!("its first {have} of {size} bytes are in {}", host_shown(at));
    }
    match std::fs::remove_file(at) {
        Ok(()) => "nothing of it was exported".into(),
        Err(why) => format!(
            "{} is INCOMPLETE and could not be removed ({why}): delete it",
            host_shown(at)
        ),
    }
}

/// An error if there is something at @to.
fn free(to: &Path) -> io::Result<()> {
    match to.symlink_metadata() {
        Ok(_) => Err(io::ErrorKind::AlreadyExists.into()),
        // what is wrong with the name, its use says
        Err(_) => Ok(()),
    }
}

/// The whole file at @part given its name @to, if nothing has that by now: a
/// rename overwrites.
fn named(part: &Path, to: &Path) -> io::Result<()> {
    patiently(|| free(to).and_then(|()| std::fs::rename(part, to)))
}

/// @step, tried again for about a second: a virus scanner on Windows holds a
/// new file for a moment. A name that is taken stays taken.
fn patiently(mut step: impl FnMut() -> io::Result<()>) -> io::Result<()> {
    for wait in [10, 40, 150, 300, 500] {
        match step() {
            Err(e) if e.kind() != io::ErrorKind::AlreadyExists => {
                std::thread::sleep(Duration::from_millis(wait));
            }
            r => return r,
        }
    }
    step()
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
    use std::cell::{Cell, RefCell};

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
            .file_cut("f", &data, 2 * PIECE)
            .file("F.incomplete", b"the image's own")
            .file("g", b"good");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["F.incomplete", "f.incomplete-2", "g"]);
        assert_eq!(to.read("f.incomplete-2"), data[..2 * PIECE]);
        assert_eq!(to.read("F.incomplete"), b"the image's own");
        let part = to.0.join("f.incomplete-2");
        assert_eq!(
            lines(&said)[0],
            format!(
                "not read: /f: reading file data: EIO; its first 8192 of 12288 bytes are in {}",
                part.display()
            )
        );
    }

    #[test]
    fn a_part_s_name_is_compared_folded_whole() {
        // a sigma ends the name as `\u{3c2}`, and is `\u{3c3}` before `.incomplete`
        let to = Scratch::new("sigma");
        let img = TestTree::new()
            .file_cut("\u{391}\u{3a3}", &[7; 3 * PIECE], PIECE)
            .file("\u{391}\u{3a3}.incomplete", b"the image's own")
            .file("z", b"1");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.read("\u{391}\u{3a3}.incomplete"), b"the image's own");
        assert_eq!(to.read("\u{391}\u{3a3}.incomplete-2"), [7; PIECE]);
        assert_eq!(to.holds().len(), 3);
    }

    #[test]
    fn a_large_file_of_which_nothing_can_be_read_leaves_nothing() {
        let to = Scratch::new("empty");
        let img = TestTree::new().file_cut("f", &[7; 3 * PIECE], 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), [""; 0]);
        assert!(said.contains("EIO; nothing of it was exported\n"), "{said}");
    }

    /// create(), which tells every path, and makes a file at @taken with it.
    fn while_somebody_makes<'a>(
        made: &'a RefCell<Vec<String>>,
        taken: Option<PathBuf>,
    ) -> impl Fn(&Path) -> io::Result<Box<dyn Out>> + 'a {
        move |path| {
            let out = create(path)?;
            if let Some(taken) = &taken {
                std::fs::write(taken, b"somebody's")?;
            }
            let name = path.file_name().unwrap().to_str().unwrap();
            made.borrow_mut().push(name.into());
            Ok(out)
        }
    }

    #[test]
    fn only_a_file_read_in_several_pieces_is_renamed_when_it_is_whole() {
        let to = Scratch::new("pieces");
        let made = RefCell::default();
        let large = [7; PIECE + 1];
        let img = TestTree::new()
            .file("empty", b"")
            .file("large", &large)
            .file("small", &[7; PIECE]);
        let (code, said) = exported_by(&while_somebody_makes(&made, None), &img, &to);
        assert_eq!(code, 0, "{said}");
        assert_eq!(made.into_inner(), ["empty", "large.incomplete", "small"]);
        assert_eq!(to.holds(), ["empty", "large", "small"]);
        assert_eq!(to.read("large"), large);
        let time = std::fs::metadata(to.0.join("large")).unwrap().modified();
        assert_eq!(time.unwrap(), UNIX_EPOCH + Duration::from_secs(1));
    }

    #[test]
    fn a_whole_file_whose_name_was_taken_meanwhile_keeps_the_part_s() {
        let to = Scratch::new("taken");
        let made = RefCell::default();
        let img = TestTree::new().file("f", &[7; 2 * PIECE]);
        let taken = while_somebody_makes(&made, Some(to.0.join("f")));
        let (code, said) = exported_by(&taken, &img, &to);
        assert_eq!(code, 3, "{said}");
        assert_eq!(to.read("f"), b"somebody's");
        assert_eq!(to.read("f.incomplete"), [7; 2 * PIECE]);
        let part = to.0.join("f.incomplete").display().to_string();
        let lines = lines(&said);
        assert!(
            lines[0].starts_with(&format!(
                "not written: /f: all of it is in {part}, which could not be renamed: "
            )),
            "{said}"
        );
        assert!(lines[1].starts_with("exported 0 files"), "{said}");
        assert!(lines[2].starts_with("not written, or not whole, in all: 1."));
    }

    #[test]
    fn a_large_file_that_is_there_already_ends_the_export_before_it_is_read() {
        let to = Scratch::new("there");
        let made = RefCell::default();
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("f"), b"mine").unwrap();
        let img = TestTree::new().file("f", &[7; 2 * PIECE]).file("g", b"1");
        let (code, said) = exported_by(&while_somebody_makes(&made, None), &img, &to);
        assert_eq!(code, 3, "{said}");
        assert_eq!(made.into_inner(), [""; 0]);
        assert_eq!(to.holds(), ["f"]);
        assert_eq!(to.read("f"), b"mine");
    }

    #[test]
    fn a_file_somebody_holds_is_tried_again_for_a_while() {
        let tries = Cell::new(0);
        let held_for = |n: u32| {
            tries.set(0);
            patiently(|| {
                tries.set(tries.get() + 1);
                match tries.get() > n {
                    true => Ok(()),
                    false => Err(io::ErrorKind::PermissionDenied.into()),
                }
            })
        };
        assert!(held_for(2).is_ok());
        assert_eq!(tries.get(), 3);
        let e = held_for(u32::MAX).unwrap_err();
        assert_eq!(e.kind(), io::ErrorKind::PermissionDenied);
        assert_eq!(tries.get(), 6);
        tries.set(0);
        let taken = patiently(|| {
            tries.set(tries.get() + 1);
            Err(io::ErrorKind::AlreadyExists.into())
        });
        assert!(taken.is_err());
        assert_eq!(tries.get(), 1);
    }

    const KILLED: &str = "BCW_TEST_EXPORT_KILLED";

    /// The other process of the next test: it writes the first piece of `f`, then
    /// waits to be killed. Without its variable it is no test.
    #[test]
    fn killed_half_way() {
        let Some(dir) = std::env::var_os(KILLED) else {
            return;
        };
        struct Stuck(Box<dyn Out>, u32);
        impl Out for Stuck {
            fn write(&mut self, data: &[u8]) -> io::Result<()> {
                self.1 += 1;
                if self.1 == 2 {
                    std::thread::sleep(Duration::from_secs(60));
                }
                self.0.write(data)
            }

            fn finish(self: Box<Self>) -> io::Result<File> {
                self.0.finish()
            }
        }
        let img = TestTree::new()
            .file("a", b"1")
            .file("f", &[7; 3 * PIECE])
            .file("z", b"1");
        let stuck =
            |path: &Path| -> io::Result<Box<dyn Out>> { Ok(Box::new(Stuck(create(path)?, 0))) };
        let _ = ended(|report| export(&img, &stuck, &[], dir.as_ref(), u64::MAX, report));
    }

    #[test]
    fn a_killed_export_leaves_no_part_under_the_file_s_name() {
        let to = Scratch::new("killed");
        let mut other = std::process::Command::new(std::env::current_exe().unwrap())
            .args(["--exact", "export::tests::killed_half_way"])
            .env(KILLED, &to.0)
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        let has_part =
            |name: &str| std::fs::metadata(to.0.join(name)).is_ok_and(|m| m.len() == PIECE as u64);
        for _ in 0..3000 {
            if has_part("f") || has_part("f.incomplete") {
                break;
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        other.kill().unwrap();
        other.wait().unwrap();
        assert_eq!(to.holds(), ["a", "f.incomplete"]);
        assert_eq!(to.read("f.incomplete"), [7; PIECE]);
    }

    #[test]
    fn of_a_damaged_image_only_the_file_with_an_absurd_size_is_left_out() {
        let img = || {
            TestTree::new()
                .file("a", b"one")
                .file_of("b", 1 << 60)
                .file("c", b"three")
        };
        let limited = |img: &TestTree, to: &Scratch, max| {
            ended(|report| export(img, &create, &[], &to.0, max, report))
        };
        for (img, unread) in [(img().damaged(), 1), (img().no_inode("d"), 2)] {
            let to = Scratch::new("absurd");
            let (code, said) = limited(&img, &to, 1000);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["a", "c"]);
            assert!(said.contains(
                "bcw: not read: /b: it claims 1152921504606846976 bytes, more than the output \
                 limit of 1000; nothing of it was exported\n"
            ));
            assert!(said.contains(&format!("not read, in all: {unread}.")));
            assert!(!said.contains("--no-limit"), "{said}");

            // the sum of the others is still checked
            let to = Scratch::new("absurd-sum");
            let (code, said) = limited(&img, &to, 7);
            assert_eq!(code, 8, "{said}");
            assert!(!to.0.exists());
            assert!(said.contains("/: 8 bytes (holes included), more than the output limit of 7;"));
            assert!(said.contains("export its directories one at a time"));
            assert!(!said.contains("--no-limit"), "{said}");
        }
        let to = Scratch::new("absurd-good");
        let (code, said) = limited(&img(), &to, 1000);
        assert_eq!(code, 8, "{said}");
        assert!(!to.0.exists());
        assert!(said.contains("--no-limit") && !said.contains("not read"));
    }

    /// winname lets these pass: Windows holds them.
    #[test]
    fn what_a_terminal_takes_as_a_command_is_escaped_in_host_paths() {
        let name = "\u{9b}31m\u{7f}";
        let shown = "\\xc2\\x9b31m\\x7f";
        let img = TestTree::new()
            .dir(name)
            .file_cut(&format!("{name}/part"), &[7; 2 * PIECE], PIECE)
            .file(&format!("{name}/there"), b"1");
        for (create, line) in [
            (&create as &Create<'_>, "part.incomplete\n"),
            (&disk_with(PIECE, io::ErrorKind::StorageFull), "there: "),
        ] {
            let to = Scratch::new("control");
            let (_, said) = exported_by(create, &img, &to);
            assert!(said.contains(shown) && said.contains(line), "{said}");
            assert!(!said.contains(['\u{9b}', '\u{7f}']), "{said}");
        }
        let to = Scratch::new("control-there");
        std::fs::create_dir_all(to.0.join(name)).unwrap();
        let (_, said) = exported(&img, &to);
        assert!(said.contains(shown), "{said}");
        assert!(!said.contains(['\u{9b}', '\u{7f}']), "{said}");
    }

    #[test]
    fn a_part_that_cannot_have_a_name_is_removed() {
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
        let img = TestTree::new()
            .file("a", &[1; PIECE])
            .file_cut("b", b"unreadable", 0)
            .file("c", &[2; 3 * PIECE])
            .file("d", b"small");
        for full in [io::ErrorKind::StorageFull, io::ErrorKind::QuotaExceeded] {
            let to = Scratch::new("full");
            let (code, said) = exported_by(&disk_with(2 * PIECE, full), &img, &to);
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
