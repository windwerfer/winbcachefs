// SPDX-License-Identifier: GPL-2.0
//! `export`: the tree below a directory of the image, written to the host.

use crate::report::Report;
use crate::rescue::salvage;
use crate::walk::{Entry, Tree, below, host_shown, kind, of, pieces, resolve, shown, walk};
use crate::{advice, host, within_limit};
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

/// How to export.
#[derive(Clone, Copy)]
pub struct How {
    /// The most to write, in bytes.
    pub max_output: u64,
    /// Of a damaged file, keep what can be read.
    pub rescue: bool,
}

/// The tree below @path, into @dir. Every name is checked before anything is
/// written: a name Windows cannot hold stops the export whole, unmangled.
/// Symlinks and special files are not written yet (phase 2), and each one
/// skipped is said. What cannot be read is noted in @report, and the rest is
/// exported; at the end comes a summary of all that is not there, or not whole.
/// A damaged file is not exported, or to be rescued under the name of a part.
/// The sizes of all files are checked first too: more than @max_output exports
/// nothing, but of a damaged image a single file with more is left out, as its
/// size may be the damage.
pub fn export(
    img: &dyn Tree,
    create: &Create<'_>,
    path: &[Vec<u8>],
    dir: &Path,
    how: How,
    report: &mut Report<'_>,
) -> Result<()> {
    let max_output = how.max_output;
    let (top, top_u) = resolve(img, path)?;
    if kind(&top_u).map_err(|e| of(path, e))? != Kind::Dir {
        return Err(Error::new(
            Class::Usage,
            format!("{}: not a directory", shown(path)),
        ));
    }
    let mut plan = Vec::new();
    report.keep();
    let unread = walk(img, path, (top, top_u), true, report, &mut |e| {
        plan.push(e.clone());
        Ok(())
    })?;
    check_names(&plan)?;
    let all = plan.iter().map(|e| &e.path).chain(&unread);
    let names = all.map(|p| folded(p)).collect();
    let damaged = report.any_unread() || img.damaged();
    if damaged {
        plan.retain(|e| {
            let fits = e.kind != Kind::File || e.inode.bi_size <= max_output;
            if !fits {
                report.unread(
                    &below(path, &e.path),
                    format_args!(
                        "left out because of its size: it claims {} bytes, more than the \
                         output limit of {max_output}",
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
        how,
        names,
        damaged: Damaged::default(),
        files: 0,
        dirs: 0,
        skipped: 0,
    };
    let mut stopped = None;
    let done = plan.iter().try_for_each(|e| {
        let done = export.entry(e, report);
        if done.is_err() {
            stopped = Some(below(path, &e.path));
        }
        done
    });
    report.summary(stopped.as_deref(), |text| {
        // also those that could not be read: @text names them as not there
        let (names, _) = img.readdir(top, &top_u);
        write_list(create, dir, &names, text)
    });
    if let Some(line) = export.damaged.line(how.rescue) {
        report.say(line);
    }
    report.say(format_args!(
        "exported {} files and {} directories; skipped {}",
        export.files, export.dirs, export.skipped
    ));
    done
}

/// @text in a new file in @dir, under a name that is none of @names, those the
/// image has there; a file that is there is left alone.
fn write_list(create: &Create<'_>, dir: &Path, names: &[Vec<u8>], text: &str) -> Result<PathBuf> {
    let names: HashSet<_> = names.iter().map(|n| folded(n)).collect();
    for n in 1..=MAX_FREE_NAMES {
        let name = match n {
            1 => "bcw-not-copied.txt".into(),
            n => format!("bcw-not-copied-{n}.txt"),
        };
        if names.contains(&name) {
            continue;
        }
        let path = dir.join(name);
        let said = |e| host(host_shown(&path), &e);
        let mut out = match create(&path) {
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            out => out.map_err(said)?,
        };
        let written = match out.write(text.as_bytes()) {
            Ok(()) => out.finish().map(drop),
            Err(e) => {
                drop(out);
                Err(e)
            }
        };
        return match written {
            Ok(()) => Ok(path),
            Err(e) => Err(said(removed(&path, e))),
        };
    }
    Err(Error::new(
        Class::HostIo,
        format!(
            "{}: bcw-not-copied.txt and {} names like it are taken",
            host_shown(dir),
            MAX_FREE_NAMES - 1
        ),
    ))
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

/// Why copying a file ended early.
enum Stopped {
    /// The image does not give it.
    Read(Error),
    /// The host does not take it.
    Host(io::Error),
}

/// What is missing of a file.
struct Lost {
    /// How many bytes, as far as that is known: zeroes in what is exported.
    missing: u64,
    /// Whether it is known where.
    placed: bool,
    /// The first reason.
    why: Error,
}

/// The files whose data could not all be read.
#[derive(Default)]
struct Damaged {
    files: u64,
    /// Those of which a part was kept.
    parts: u64,
    /// The bytes missing of them all.
    missing: u64,
}

impl Damaged {
    fn add(&mut self, missing: u64) {
        self.files += 1;
        self.missing = self.missing.saturating_add(missing);
    }

    /// What to say of them at the end, if there are any.
    fn line(&self, rescue: bool) -> Option<String> {
        let Damaged {
            files,
            parts,
            missing,
        } = self;
        if *files == 0 {
            return None;
        }
        Some(match rescue {
            true => format!(
                "damaged files: {files}; {missing} bytes of them are missing, in all. Of {parts} \
                 the rest was kept as NAME.incomplete, with zeroes for what is missing."
            ),
            false => format!(
                "damaged files, not copied: {files}. To copy what can be read of them, export \
                 with --rescue into another, empty folder."
            ),
        })
    }
}

/// Why a file was not exported whole.
enum Failed {
    /// The image does not give it: why, and what is left of it.
    Read(String),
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
    how: How,
    /// Every path found in the image, folded(), exported or not.
    names: HashSet<String>,
    damaged: Damaged,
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
                Err(Failed::Read(why)) => {
                    report.unread(&below(self.at, &e.path), why);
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
                report.skipped(
                    &below(self.at, &e.path),
                    match k {
                        Kind::Symlink => "a symlink, which is not exported yet",
                        _ => "a special file, which is not exported yet",
                    },
                );
                self.skipped += 1;
                Ok(())
            }
        };
        match written {
            Err(why) if ends_the_export(&why) => {
                let why = host(host_shown(&to), &why);
                Err(Error::new(
                    why.class,
                    format!(
                        "{}; the export stopped here, and nothing after it was copied",
                        why.msg
                    ),
                ))
            }
            Err(why) => {
                report.unwritten(&below(self.at, &e.path), host(host_shown(&to), &why));
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    /// The file @e at @to. A small one is read first, and written at once under
    /// its name, without the time a rename takes. Any other has a name that says
    /// it is a part until it is whole; it keeps that if bcw is killed, or if
    /// something is missing and what there is was asked for. Otherwise nothing is
    /// left of it.
    fn file(
        &mut self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        if e.inode.bi_size <= self.img.piece() {
            let mut data = Vec::new();
            let read = self.img.read_file((e.inum, &e.inode), &mut |d| {
                data.extend_from_slice(d);
                Ok(())
            });
            match read.and_then(|()| self.miscounted(e).map_or(Ok(()), |lost| Err(lost.why))) {
                Ok(()) => {
                    let mut out = (self.create)(to).map_err(Failed::Host)?;
                    let written = match out.write(&data) {
                        Ok(()) => out.finish(),
                        Err(e) => {
                            drop(out);
                            Err(e)
                        }
                    };
                    let f = written.map_err(|e| Failed::Host(removed(to, e)))?;
                    self.set_time(e, &f, to, report);
                    return Ok(());
                }
                Err(why) if !self.how.rescue => return Err(self.nothing_of(e, &why)),
                Err(_) => {}
            }
        }
        self.in_pieces(e, to, report)
    }

    fn in_pieces(
        &mut self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let part = self.part_file(e, to).map_err(Failed::Host)?;
        let has_part = part.is_some();
        let (at, mut out) = match part {
            Some(part) => part,
            None => (to.into(), (self.create)(to).map_err(Failed::Host)?),
        };
        let written = self.copy(e, self.how.rescue && has_part, &mut *out);
        let finished = match written {
            Ok(lost) => out.finish().map(|f| (f, lost)).map_err(Stopped::Host),
            Err(why) => {
                drop(out);
                Err(why)
            }
        };
        let (f, lost) = match finished {
            Ok(done) => done,
            Err(Stopped::Host(e)) => return Err(Failed::Host(removed(&at, e))),
            Err(Stopped::Read(why)) => {
                let mut why = why.to_string();
                if self.how.rescue {
                    why += "; what could be read was not kept, as no NAME.incomplete can be made";
                }
                return Err(self.nothing_of(e, &gone(&at, why)));
            }
        };
        let Some(Lost {
            missing,
            placed,
            why,
        }) = lost
        else {
            self.set_time(e, &f, to, report);
            drop(f);
            return match has_part {
                true => named(&at, to).map_err(|why| Failed::Unnamed(why, at)),
                false => Ok(()),
            };
        };
        if missing == e.inode.bi_size {
            drop(f);
            return Err(self.nothing_of(e, &gone(&at, why.to_string())));
        }
        self.set_time(e, &f, &at, report);
        self.damaged.add(missing);
        self.damaged.parts += 1;
        let place = match placed {
            true => "with zeroes in their place",
            false => "with zeroes for them, nobody can say where",
        };
        Err(Failed::Read(format!(
            "only partly read: {why}; {missing} of its {} bytes are missing, the rest is in {}, \
             {place}",
            e.inode.bi_size,
            host_shown(&at)
        )))
    }

    /// @e to @out. If all that can be read is asked for (@rescue): what is missing,
    /// if anything is.
    fn copy(
        &self,
        e: &Entry,
        rescue: bool,
        out: &mut dyn Out,
    ) -> std::result::Result<Option<Lost>, Stopped> {
        let file = (e.inum, &e.inode);
        let mut lost: Option<Lost> = None;
        for range in pieces(e.inode.bi_size, self.img.piece()) {
            let data = match self.img.read(file, range.clone()) {
                Ok(data) => data,
                Err(why) if rescue => {
                    let (data, missing) = salvage(self.img, file, range);
                    if missing != 0 {
                        let lost = lost.get_or_insert(Lost {
                            missing: 0,
                            placed: true,
                            why,
                        });
                        lost.missing += missing;
                    }
                    data
                }
                Err(why) => return Err(Stopped::Read(why)),
            };
            out.write(&data).map_err(Stopped::Host)?;
        }
        match (self.miscounted(e), lost) {
            (Some(uncounted), None) if !rescue => Err(Stopped::Read(uncounted.why)),
            (Some(uncounted), Some(lost)) => Ok(Some(Lost {
                missing: e.inode.bi_size.min(lost.missing + uncounted.missing),
                placed: false,
                why: lost.why,
            })),
            (uncounted, lost) => Ok(uncounted.or(lost)),
        }
    }

    /// What of @e reads as a hole and is none, as far as its inode shows it.
    fn miscounted(&self, e: &Entry) -> Option<Lost> {
        let (counted, found) = self.img.miscounted((e.inum, &e.inode))?;
        Some(Lost {
            missing: e.inode.bi_size.min(counted.saturating_sub(found)),
            placed: false,
            why: Error::new(
                Class::Read,
                format!("{counted} bytes of data belong to it, and {found} were found"),
            ),
        })
    }

    /// Nothing of @e is exported: @why.
    fn nothing_of(&mut self, e: &Entry, why: &dyn std::fmt::Display) -> Failed {
        self.damaged.add(e.inode.bi_size);
        Failed::Read(format!("unreadable: {why}"))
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
        for n in 1..=MAX_FREE_NAMES {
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

/// @why, the file at @at removed, of which not enough could be read.
fn gone(at: &Path, why: String) -> String {
    match std::fs::remove_file(at) {
        Ok(()) => why,
        Err(e) => format!(
            "{why}; {} is INCOMPLETE and could not be removed ({e}): delete it",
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

/// How many names are tried for a part of a file, and for the list of what was
/// not copied.
const MAX_FREE_NAMES: u32 = 100;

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

    const WHOLE: How = How {
        max_output: u64::MAX,
        rescue: false,
    };
    const RESCUE: How = How {
        rescue: true,
        ..WHOLE
    };

    /// An export of @img to @to: the exit code, and what it said.
    fn exported_by(create: &Create<'_>, img: &TestTree, to: &Scratch) -> (i32, String) {
        ended(|report| export(img, create, &[], &to.0, WHOLE, report))
    }

    fn rescued(img: &TestTree, to: &Scratch) -> (i32, String) {
        ended(|report| export(img, &create, &[], &to.0, RESCUE, report))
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
                "not read: /d/b: unreadable: reading file data: EIO",
                "summary: not copied, or not completely: 1",
                "not read: /d/b: unreadable: reading file data: EIO",
                "damaged files, not copied: 1. To copy what can be read of them, export with \
                 --rescue into another, empty folder.",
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
        assert!(
            said.starts_with("bcw: not read: /a: unreadable: inode 1:"),
            "{said}"
        );
        assert!(said.contains("\nbcw: not read: /bad: unreadable: reading a directory: EIO\n"));
        assert!(said.contains("\nbcw: not read, in all: 2."));
    }

    /// @len bytes, none of them zero.
    fn data(len: usize) -> Vec<u8> {
        (0..len).map(|i| (i % 251) as u8 + 1).collect()
    }

    #[test]
    fn nothing_of_a_damaged_file_is_copied_unless_asked_for() {
        let img = TestTree::new()
            .file_cut("large", &data(3 * PIECE), 2 * PIECE)
            .file_bad("small", &data(PIECE), 512, &[7])
            .file("z", b"good");
        let to = Scratch::new("damaged");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["z"]);
        let lines = lines(&said);
        assert_eq!(
            lines[..2],
            [
                "not read: /large: unreadable: reading file data: EIO",
                "not read: /small: unreadable: reading file data: EIO"
            ]
        );
        assert_eq!(
            lines[5],
            "damaged files, not copied: 2. To copy what can be read of them, export with \
             --rescue into another, empty folder."
        );
    }

    #[test]
    fn a_rescued_file_has_all_that_can_be_read_at_its_place() {
        const EXTENT: usize = 512;
        for (name, len, bad) in [
            ("small-first", PIECE - 9, &[0][..]),
            ("small-middle", PIECE - 9, &[3, 4]),
            ("small-last", PIECE - 9, &[7]),
            ("large-first", 3 * PIECE + 9, &[0]),
            ("large-middle", 3 * PIECE + 9, &[8, 12]),
            ("large-last", 3 * PIECE + 9, &[24]),
            ("large-all-over", 3 * PIECE + 9, &[1, 9, 10, 23]),
        ] {
            let whole = data(len);
            let mut want = whole.clone();
            for b in bad {
                want[b * EXTENT..len.min((b + 1) * EXTENT)].fill(0);
            }
            let missing = want.iter().filter(|&&b| b == 0).count();
            let to = Scratch::new(name);
            let img = TestTree::new()
                .file_bad("f", &whole, EXTENT, bad)
                .file("g", b"good")
                .file("h", &whole);
            let (code, said) = rescued(&img, &to);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["f.incomplete", "g", "h"]);
            assert!(to.read("f.incomplete") == want, "{name}");
            assert!(to.read("h") == whole, "{name}");
            let part = to.0.join("f.incomplete");
            let line = format!(
                "not read: /f: only partly read: reading file data: EIO; {missing} of its {len} \
                 bytes are missing, the rest is in {}, with zeroes in their place",
                part.display()
            );
            let lines = lines(&said);
            assert_eq!((lines[0], lines[2]), (&*line, &*line));
            assert_eq!(
                lines[3],
                format!(
                    "damaged files: 1; {missing} bytes of them are missing, in all. Of 1 the rest \
                     was kept as NAME.incomplete, with zeroes for what is missing."
                )
            );
            let time = std::fs::metadata(part).unwrap().modified().unwrap();
            assert_eq!(time, UNIX_EPOCH + Duration::from_secs(1));
        }
    }

    #[test]
    fn a_rescue_counts_the_files_of_which_nothing_is_left_too() {
        let to = Scratch::new("nothing");
        let img = TestTree::new()
            .file_cut("a", &data(3 * PIECE), 0)
            .file_cut("b", b"small", 0)
            .file_bad("c", &data(PIECE), 1024, &[2]);
        let (code, said) = rescued(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["c.incomplete"]);
        assert!(said.contains("/a: unreadable: reading file data: EIO\n"));
        let missing = 3 * PIECE + 5 + 1024;
        assert!(said.contains(&format!(
            "damaged files: 3; {missing} bytes of them are missing, in all. Of 1 the rest"
        )));
    }

    #[test]
    fn a_file_with_a_part_that_only_its_inode_knows_of_is_damaged() {
        for (len, bad, uncounted) in [
            (PIECE, &[][..], 1024),
            (3 * PIECE, &[], 1024),
            (3 * PIECE, &[2, 3], 1024),
            (3 * PIECE, &[], 9 * PIECE as i64),
            (3 * PIECE, &[], -512),
        ] {
            let whole = data(len);
            let img = TestTree::new()
                .file_bad("f", &whole, 512, bad)
                .miscounted("f", uncounted)
                .file("g", &whole);
            let to = Scratch::new("miscounted");
            let (code, said) = exported(&img, &to);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["g"]);
            assert!(said.contains("damaged files, not copied: 1."), "{said}");

            let to = Scratch::new("miscounted-rescue");
            let (code, said) = rescued(&img, &to);
            assert_eq!(code, 6, "{said}");
            let missing = bad.len() as i64 * 512 + uncounted.max(0);
            if missing > len as i64 {
                assert_eq!(to.holds(), ["g"]);
                continue;
            }
            assert_eq!(to.holds(), ["f.incomplete", "g"]);
            assert!(
                said.contains(&format!("; {missing} of its {len} bytes are missing, "))
                    && said.contains("zeroes for them, nobody can say where"),
                "{said}"
            );
        }
    }

    #[test]
    fn a_rescue_of_an_intact_image_is_an_export() {
        let to = Scratch::new("rescue-intact");
        let img = TestTree::new()
            .file("a", &data(2 * PIECE))
            .file("b", b"small")
            .file("empty", b"");
        let (code, said) = rescued(&img, &to);
        assert_eq!(code, 0, "{said}");
        assert_eq!(to.holds(), ["a", "b", "empty"]);
        assert_eq!(
            lines(&said),
            ["exported 3 files and 0 directories; skipped 0"]
        );
    }

    #[test]
    fn a_rescued_part_takes_no_name_of_the_image_s_or_of_a_file_that_is_there() {
        let to = Scratch::new("part-names");
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("a.incomplete"), b"mine").unwrap();
        let bad = data(PIECE);
        let img = TestTree::new()
            .file_bad("a", &bad, 512, &[1])
            .file_bad("b", &bad, 512, &[1])
            .file("B.incomplete", b"the image's own")
            .file_bad("c", &bad, 512, &[1])
            .no_inode("C.incomplete")
            .file_bad("d", &bad, 512, &[1])
            .file_of("d.incomplete", 1 << 60);
        let how = How {
            max_output: 1 << 20,
            ..RESCUE
        };
        let (code, said) = ended(|report| export(&img, &create, &[], &to.0, how, report));
        assert_eq!(code, 6, "{said}");
        assert_eq!(
            to.holds(),
            [
                "B.incomplete",
                "a.incomplete",
                "a.incomplete-2",
                "b.incomplete-2",
                "c.incomplete-2",
                "d.incomplete-2"
            ]
        );
        assert_eq!(to.read("a.incomplete"), b"mine");
        assert_eq!(to.read("B.incomplete"), b"the image's own");
    }

    #[test]
    fn a_part_s_name_is_compared_folded_whole() {
        // a sigma ends the name as `\u{3c2}`, and is `\u{3c3}` before `.incomplete`
        let to = Scratch::new("sigma");
        let img = TestTree::new()
            .file_cut("\u{391}\u{3a3}", &[7; 3 * PIECE], PIECE)
            .file("\u{391}\u{3a3}.incomplete", b"the image's own")
            .file("z", b"1");
        let (code, said) = rescued(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.read("\u{391}\u{3a3}.incomplete"), b"the image's own");
        let part = to.read("\u{391}\u{3a3}.incomplete-2");
        assert_eq!(part[..PIECE], [7; PIECE]);
        assert_eq!(part[PIECE..], [0; 2 * PIECE]);
        assert_eq!(to.holds().len(), 3);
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
        assert!(lines[3].starts_with("exported 0 files"), "{said}");
        assert!(lines[4].starts_with("not written, or not whole, in all: 1."));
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
        let _ = ended(|report| export(&img, &stuck, &[], dir.as_ref(), WHOLE, report));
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
        let limited = |img: &TestTree, to: &Scratch, max_output, rescue| {
            let how = How { max_output, rescue };
            ended(|report| export(img, &create, &[], &to.0, how, report))
        };
        for (img, unread, rescue) in [
            (img().damaged(), 1, false),
            (img().damaged(), 1, true),
            (img().no_inode("d"), 2, false),
            (img().no_inode("d"), 2, true),
        ] {
            let to = Scratch::new("absurd");
            let (code, said) = limited(&img, &to, 1000, rescue);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["a", "c"]);
            assert!(said.contains(
                "bcw: not read: /b: left out because of its size: it claims 1152921504606846976 \
                 bytes, more than the output limit of 1000\n"
            ));
            assert!(said.contains(&format!("not read, in all: {unread}.")));
            assert!(!said.contains("--no-limit"), "{said}");

            // the sum of the others is still checked
            let to = Scratch::new("absurd-sum");
            let (code, said) = limited(&img, &to, 7, rescue);
            assert_eq!(code, 8, "{said}");
            assert!(!to.0.exists());
            assert!(said.contains("/: 8 bytes (holes included), more than the output limit of 7;"));
            assert!(said.contains("export its directories one at a time"));
            assert!(!said.contains("--no-limit"), "{said}");
        }
        let to = Scratch::new("absurd-good");
        let (code, said) = limited(&img(), &to, 1000, true);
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
        for (create, how, line) in [
            (&create as &Create<'_>, RESCUE, "part.incomplete, "),
            (
                &disk_with(PIECE, io::ErrorKind::StorageFull),
                WHOLE,
                "there: ",
            ),
        ] {
            let to = Scratch::new("control");
            let (_, said) = ended(|report| export(&img, create, &[], &to.0, how, report));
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
    fn a_part_that_cannot_have_a_name_is_not_kept() {
        let long = "x".repeat(255);
        let img = TestTree::new()
            .file_cut(&long, &[7; 2 * PIECE], PIECE)
            .file(&"y".repeat(255), &[7; 2 * PIECE])
            .file_bad(&"z".repeat(255), &[7; PIECE], 512, &[1]);
        for (how, end) in [
            (WHOLE, ": unreadable: reading file data: EIO\n"),
            (
                RESCUE,
                "EIO; what could be read was not kept, as no NAME.incomplete can be made\n",
            ),
        ] {
            let to = Scratch::new("long");
            let (code, said) = ended(|report| export(&img, &create, &[], &to.0, how, report));
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["y".repeat(255)]);
            assert_eq!(said.matches(end).count(), 4, "{said}");
        }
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
            assert_eq!(lines[1], format!("summary: {}", stopped_at("/c")));
            assert_eq!(lines[2], "not copied, or not completely, before that: 1");
            assert_eq!(lines[3], lines[0]);
            assert!(
                lines[4].starts_with("damaged files, not copied: 1."),
                "{said}"
            );
            assert!(lines[6].starts_with("not read, in all: 1."), "{said}");
            let c = to.0.join("c").display().to_string();
            assert!(lines[7].starts_with(&c), "{said}");
            assert!(
                lines[7].ends_with("; the export stopped here, and nothing after it was copied")
            );
            assert_eq!(lines.len(), 8);
        }
    }

    fn stopped_at(path: &str) -> String {
        format!(
            "the export stopped at {path}: neither it nor what comes after it was copied, \
             and what comes after it is not listed"
        )
    }

    #[test]
    fn an_export_that_stopped_says_so_with_nothing_else_to_name() {
        let to = Scratch::new("stopped");
        let img = TestTree::new().dir("d").file("d/a", &[1; PIECE]);
        let full = disk_with(0, io::ErrorKind::StorageFull);
        let (code, said) = exported_by(&full, &img, &to);
        assert_eq!(code, 3, "{said}");
        let lines = lines(&said);
        assert_eq!(lines[0], format!("summary: {}", stopped_at("/d/a")));
        assert_eq!(lines[1], "exported 0 files and 1 directories; skipped 0");
        assert_eq!(lines.len(), 3);
    }

    #[test]
    fn the_list_of_an_export_that_stopped_says_that_it_ends_there() {
        let to = Scratch::new("stopped-list");
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("y"), b"mine").unwrap();
        let img = unreadable(101).file("y", b"1").file_cut("yy", b"2", 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 3, "{said}");
        let text = String::from_utf8(to.read("bcw-not-copied.txt")).unwrap();
        let text: Vec<_> = text.lines().collect();
        assert_eq!(text[0], stopped_at("/y"));
        assert_eq!(text.len(), 102);
        assert!(text[101].starts_with("not read: /f100: "));
        let end = summary(&said);
        assert_eq!(end[0], format!("summary: {}", stopped_at("/y")));
        assert_eq!(end[1], "not copied, or not completely, before that: 101");
        assert!(end[103].starts_with("the 101 of them are listed in "));
        assert!(!said.contains("yy") && !said.contains("all are listed"));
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
        assert_eq!(lines[2], "summary: not copied, or not completely: 2");
        assert_eq!(lines[3..5], lines[..2]);
        assert!(lines[5].starts_with("damaged files, not copied: 1."));
        assert!(lines[7].starts_with("not read, in all: 1."));
        assert!(lines[8].starts_with("not written, or not whole, in all: 1."));
    }

    /// @n files that cannot be read, and one that can.
    fn unreadable(n: usize) -> TestTree {
        (0..n).fold(TestTree::new().file("z", b"last"), |img, i| {
            img.file_cut(&format!("f{i:03}"), b"x", 0)
        })
    }

    /// The lines of an export's summary.
    fn summary(said: &str) -> Vec<&str> {
        let is_first = |l: &&str| l.starts_with("summary: ");
        lines(said)
            .into_iter()
            .skip_while(|l| !is_first(l))
            .collect()
    }

    #[test]
    fn up_to_a_hundred_failures_are_all_in_the_summary() {
        let to = Scratch::new("hundred");
        let (code, said) = exported(&unreadable(100), &to);
        assert_eq!(code, 6);
        assert_eq!(to.holds(), ["z"]);
        let end = summary(&said);
        assert_eq!(end.len(), 104, "{said}");
        assert_eq!(end[0], "summary: not copied, or not completely: 100");
        assert_eq!(end[1..101], lines(&said)[..100]);
        assert!(end[101].starts_with("damaged files, not copied: 100."));
        assert_eq!(end[102], "exported 1 files and 0 directories; skipped 0");
        assert!(end[103].starts_with("not read, in all: 100."));
    }

    #[test]
    fn more_failures_than_lines_are_listed_in_a_file() {
        let to = Scratch::new("many");
        let (code, said) = exported(&unreadable(101), &to);
        assert_eq!(code, 6);
        assert_eq!(to.holds(), ["bcw-not-copied.txt", "z"]);
        let text = String::from_utf8(to.read("bcw-not-copied.txt")).unwrap();
        assert_eq!(text.lines().count(), 101);
        assert_eq!(
            text.lines().last(),
            Some("not read: /f100: unreadable: reading file data: EIO")
        );
        assert_eq!(
            lines(&said)[100],
            "not read: more, only counted from here on"
        );
        let end = summary(&said);
        assert_eq!(end[0], "summary: not copied, or not completely: 101");
        assert!(end[100].starts_with("not read: /f099: "));
        assert_eq!(end[101], "... and 1 more");
        let file = to.0.join("bcw-not-copied.txt");
        assert_eq!(
            end[102],
            format!("the 101 of them are listed in {}", file.display())
        );
        assert!(end[103].starts_with("damaged files, not copied: 101."));
        assert!(end[105].starts_with("not read, in all: 101."));
        assert_eq!(end.len(), 106);
    }

    #[test]
    fn the_list_overwrites_no_file() {
        let to = Scratch::new("list-taken");
        let img = unreadable(101).file("bcw-not-copied.txt", b"the image's own");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(to.read("bcw-not-copied.txt"), b"the image's own");
        let file = to.0.join("bcw-not-copied-2.txt").display().to_string();
        assert!(said.contains(&format!("the 101 of them are listed in {file}\n")));
        assert!(
            to.read("bcw-not-copied-2.txt")
                .starts_with(b"not read: /f000: ")
        );
    }

    #[test]
    fn the_list_has_no_name_of_the_image_s_whether_that_was_copied_or_not() {
        let to = Scratch::new("list-name");
        let img = unreadable(101)
            .file_cut("BCW-not-copied.txt", b"unreadable", 0)
            .no_inode("bcw-not-copied-2.txt")
            .dir("d")
            .file("d/bcw-not-copied-3.txt", b"1");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(
            to.holds(),
            ["bcw-not-copied-3.txt", "d/", "d/bcw-not-copied-3.txt", "z"]
        );
        let file = to.0.join("bcw-not-copied-3.txt").display().to_string();
        assert!(said.contains(&format!("the 103 of them are listed in {file}\n")));

        let to = Scratch::new("list-no-name");
        let taken = (2..=MAX_FREE_NAMES).map(|n| format!("bcw-not-copied-{n}.txt"));
        let img = taken.fold(TestTree::new().no_inode("bcw-not-copied.txt"), |img, n| {
            img.no_inode(&n)
        });
        let (code, said) = exported(&img.no_inode("one more"), &to);
        assert_eq!(code, 6);
        assert_eq!(to.holds(), [""; 0]);
        assert!(said.contains("\nbcw: the list of them could not be written: "));
        assert!(said.contains(": bcw-not-copied.txt and 99 names like it are taken\n"));
    }

    #[test]
    fn skipped_links_do_not_hide_the_files_that_could_not_be_read() {
        let to = Scratch::new("links");
        let links = (0..150).fold(TestTree::new().dir("bin").dir("home"), |img, i| {
            img.bad_symlink(&format!("bin/l{i:03}"))
        });
        let img = links
            .file_cut("home/a", b"1", 0)
            .file_cut("home/b", b"2", 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        let end = summary(&said);
        assert_eq!(end[0], "summary: not copied, or not completely: 152");
        assert!(end[1].starts_with("not read: /home/a: "), "{said}");
        assert!(end[2].starts_with("not read: /home/b: "), "{said}");
        assert!(end[3].starts_with("skipped: /bin/l000: "), "{said}");
        assert_eq!(end[101], "... and 52 more");
        let text = String::from_utf8(to.read("bcw-not-copied.txt")).unwrap();
        let kinds: Vec<_> = text
            .lines()
            .map(|l| l.split(": ").next().unwrap())
            .collect();
        assert_eq!(kinds[..2], ["not read"; 2]);
        assert_eq!(kinds[2..], ["skipped"; 150]);
    }

    #[test]
    fn a_list_that_cannot_be_written_is_said_and_changes_no_code() {
        let to = Scratch::new("list-full");
        let full = disk_with(100, io::ErrorKind::StorageFull);
        let (code, said) = exported_by(&full, &unreadable(101), &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["z"]);
        let file = to.0.join("bcw-not-copied.txt").display().to_string();
        assert!(said.contains(&format!(
            "\nbcw: the list of them could not be written: {file}: "
        )));
    }

    #[test]
    fn a_skipped_kind_is_in_the_summary_and_no_error() {
        let to = Scratch::new("skipped");
        let img = TestTree::new().file("a", b"1").bad_symlink("l");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 0);
        let line = "skipped: /l: a symlink, which is not exported yet";
        assert_eq!(
            lines(&said),
            [
                line,
                "summary: not copied, or not completely: 1",
                line,
                "exported 1 files and 0 directories; skipped 1",
            ]
        );

        let to = Scratch::new("whole");
        let (code, said) = exported(&TestTree::new().file("a", b"1"), &to);
        assert_eq!(code, 0);
        assert_eq!(
            lines(&said),
            ["exported 1 files and 0 directories; skipped 0"]
        );
        assert_eq!(to.holds(), ["a"]);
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
