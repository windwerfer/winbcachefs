// SPDX-License-Identifier: GPL-2.0
//! `export`: the tree below a directory of the image, written to the host.

use crate::doubt::{Evidence, Verdict};
use crate::ending::Good;
use crate::report::Report;
use crate::rescue::{Stepped, salvage};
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
    /// Save what can be read of the files not known to be good, and leave out the
    /// others, which an export before gave.
    pub rescue: bool,
    /// Those too.
    pub all: bool,
}

impl How {
    /// Whether the good files are wanted.
    fn good(&self) -> bool {
        !self.rescue || self.all
    }
}

/// The tree below @path, into @dir. Every name is checked before anything is
/// written: a name Windows cannot hold stops the export whole, unmangled.
/// Symlinks and special files are not written yet (phase 2), and each one is
/// said. What cannot be read is noted in @report, and the rest is exported; at
/// the end all that is not there, or not whole, goes to a list.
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
    let doubted = doubted_above(img, path, report);
    let mut export = Export {
        img,
        create,
        at: path,
        dir,
        how,
        names,
        doubted,
        files: Good::default(),
    };
    let mut stopped = None;
    let done = plan.iter().try_for_each(|e| {
        let done = export.entry(e, report);
        if done.is_err() {
            stopped = Some(below(path, &e.path));
        }
        done
    });
    report.ended(export.files, how.rescue, stopped, |text| {
        // also those that could not be read: @text names them as not there
        let (names, _) = img.readdir(top, &top_u);
        write_list(create, dir, &names, text)
    });
    done
}

/// The directory @path, as the first of an Export's @doubted, if the image
/// cannot be trusted on where it is or what it holds.
fn doubted_above(img: &dyn Tree, path: &[Vec<u8>], report: &mut Report<'_>) -> HashSet<Vec<u8>> {
    let bad = |n: usize| resolve(img, &path[..n]).is_ok_and(|(dir, _)| img.doubtful_names(dir));
    if !(0..=path.len()).any(bad) {
        return HashSet::new();
    }
    report.unread_folder(&shown(path), DOUBTFUL_NAMES);
    HashSet::from([Vec::new()])
}

const DOUBTFUL_NAMES: &str =
    "what the image says of the names in it is damaged: some may be missing";

/// The directory that holds @path.
fn parent(path: &[u8]) -> &[u8] {
    let end = path.iter().rposition(|&b| b == b'/');
    &path[..end.unwrap_or(0)]
}

/// @text in a new file in @dir, under a name that is none of @names, those the
/// image has there; a file that is there is left alone. The name.
fn write_list(create: &Create<'_>, dir: &Path, names: &[Vec<u8>], text: &str) -> Result<String> {
    let names: HashSet<_> = names.iter().map(|n| folded(n)).collect();
    for n in 1..=MAX_FREE_NAMES {
        let name = match n {
            1 => "bcw-skipped.txt".into(),
            n => format!("bcw-skipped-{n}.txt"),
        };
        if names.contains(&name) {
            continue;
        }
        let path = dir.join(&name);
        let said = |e| host(host_shown(&path), &e);
        let out = match create(&path) {
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            out => out.map_err(said)?,
        };
        return match written(out, |out| out.write(text.as_bytes())) {
            Ok(_) => Ok(name),
            Err(e) => Err(said(removed(&path, e))),
        };
    }
    Err(Error::new(
        Class::HostIo,
        format!(
            "{}: bcw-skipped.txt and {} names like it are taken",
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
    use io::ErrorKind::{AlreadyExists, ReadOnlyFilesystem};
    is_full(e) || matches!(e.kind(), AlreadyExists | ReadOnlyFilesystem)
}

fn is_full(e: &io::Error) -> bool {
    use io::ErrorKind::{QuotaExceeded, StorageFull};
    matches!(e.kind(), QuotaExceeded | StorageFull)
}

/// What there is against a file.
#[derive(Default)]
struct Lost {
    /// How many bytes could not be read: zeroes in what is exported.
    unread: u64,
    /// The first reason for that.
    why: Option<Error>,
    /// Why the rest cannot be trusted. Where in it is not known.
    evidence: Evidence,
}

impl Lost {
    fn verdict(&self) -> Option<Verdict> {
        if self.why.is_some() || self.evidence.damage.is_some() {
            Some(Verdict::Damaged)
        } else {
            let index = self.evidence.index.as_ref();
            index.map(|_| Verdict::Unverified)
        }
    }

    fn any(&self) -> bool {
        self.verdict().is_some()
    }

    /// All reasons.
    fn reasons(&self) -> String {
        let index = self.evidence.index.iter();
        let mut why: Vec<_> = self.why.iter().map(Error::to_string).collect();
        why.extend(self.evidence.damage.iter().map(|d| d.why.clone()));
        why.extend(index.map(|i| format!("the index that leads to it is damaged ({i})")));
        why.join("; ")
    }

    /// The report's line for the file, of which nothing is kept.
    fn skipped(&self) -> String {
        match self.verdict() {
            Some(Verdict::Damaged) => format!("damaged: {}", self.reasons()),
            _ => self.reasons(),
        }
    }

    /// And if what could be read of its @size bytes is in @part, beside where the
    /// file would be.
    fn kept(&self, size: u64, part: &str) -> String {
        let why = self.skipped();
        let certain = self.evidence.damage.is_none() && self.evidence.index.is_none();
        if certain {
            return format!(
                "{why}; {} of its {size} bytes are missing, the rest is in {part}, with zeroes in \
                 their place",
                self.unread
            );
        }
        let gone = self.evidence.damage.as_ref().map_or(0, |d| d.missing);
        let missing = match size.min(self.unread.saturating_add(gone)) {
            0 => String::new(),
            n => format!("up to {n} of its {size} bytes are missing, nobody can say where; "),
        };
        let may = match self.verdict() {
            Some(Verdict::Unverified) => "it is probably fine",
            _ => "some of it may be wrong or at a wrong place",
        };
        format!("{why}; {missing}what was read is in {part}, and {may}")
    }
}

/// The name of a file called @name that is saved though it is not known to be
/// good; the @n-th to be tried. What cannot be verified still opens by its last
/// ending: `photo.unverified.jpg`, but `.bashrc.unverified`.
fn saved_name(name: &str, verdict: Verdict, n: u32) -> String {
    let nth = if n == 1 {
        String::new()
    } else {
        format!("-{n}")
    };
    if verdict == Verdict::Damaged {
        return format!("{name}.incomplete{nth}");
    }
    let dots = name.len() - name.trim_start_matches('.').len();
    let ending = name[dots..].rfind('.').map(|at| dots + at);
    let ending = ending.filter(|at| at + 1 < name.len());
    let (stem, ending) = name.split_at(ending.unwrap_or(name.len()));
    format!("{stem}.unverified{nth}{ending}")
}

/// A name for a part of a file, and as it is told.
struct Place {
    path: PathBuf,
    told: String,
}

/// Why a file was not exported whole.
enum Failed {
    /// It is not known to be good: why, and whether what could be read is kept.
    Bad(Verdict, bool, String),
    /// The host does not take it.
    Host(io::Error),
    /// It is good, and good files are not wanted.
    LeftOut,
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
    /// The directories whose names cannot be trusted, and all below them.
    doubted: HashSet<Vec<u8>>,
    files: Good,
}

impl Export<'_> {
    /// @e exported, skipped, or noted in @report; an error ends the export.
    fn entry(&mut self, e: &Entry, report: &mut Report<'_>) -> Result<()> {
        let to = host_path(self.dir, &e.path)?;
        let written = match e.kind {
            Kind::Dir => {
                self.names_of(e, report);
                // else only what a file needs is made
                match self.how.good() {
                    true => std::fs::create_dir(&to),
                    false => Ok(()),
                }
            }
            Kind::File => match self.file(e, &to, report) {
                Ok(()) => {
                    self.files.copied += 1;
                    Ok(())
                }
                Err(Failed::LeftOut) => {
                    self.files.left_out += 1;
                    Ok(())
                }
                Err(Failed::Host(e)) => Err(e),
                Err(Failed::Bad(verdict, kept, why)) => {
                    report.bad_file(&below(self.at, &e.path), verdict, kept, why);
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
                // it can be a file, if its inode is damaged
                let mut lost = Lost::default();
                if let Some(verdict) = self.suspect(e, &mut lost) {
                    report.bad_file(&below(self.at, &e.path), verdict, false, lost.skipped());
                    return Ok(());
                }
                if !self.how.good() {
                    return Ok(());
                }
                report.unsupported(
                    &below(self.at, &e.path),
                    match k {
                        Kind::Symlink => "a symlink",
                        _ => "a special file",
                    },
                );
                Ok(())
            }
        };
        match written {
            Err(why) if ends_the_export(&why) => {
                let mut e = host(host_shown(&to), &why);
                if why.kind() == io::ErrorKind::AlreadyExists {
                    e.msg += "; nothing is overwritten, so export into an empty folder";
                }
                Err(e)
            }
            Err(why) => {
                report.unwritten(&below(self.at, &e.path), host(host_shown(&to), &why));
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    /// Whether the names in directory @e can be trusted, for what is below it.
    fn names_of(&mut self, e: &Entry, report: &mut Report<'_>) {
        let above = self.doubted.contains(parent(&e.path));
        // a file's inode can say that it is a directory: an empty one then
        let file = || {
            let empty = self.img.readdir(e.inum, &e.inode).0.is_empty();
            empty && self.img.evidence((e.inum, &e.inode)).of_the_inode()
        };
        if !above && (self.img.doubtful_names(e.inum) || file()) {
            report.unread_folder(&below(self.at, &e.path), DOUBTFUL_NAMES);
        } else if !above {
            return;
        }
        self.doubted.insert(e.path.clone());
    }

    /// Whether something but its reads is against @e; what to @lost.
    fn suspect(&self, e: &Entry, lost: &mut Lost) -> Option<Verdict> {
        lost.evidence = self.img.evidence((e.inum, &e.inode));
        if self.doubted.contains(parent(&e.path)) {
            lost.evidence.index.get_or_insert("names".into());
        }
        lost.verdict()
    }

    /// The file @e at @to. A small one is read first, and written at once under
    /// its name, without the time a rename takes. Any other has a name that says
    /// it is a part until it is whole; it keeps that if bcw is killed, or if
    /// something is missing and what there is was asked for. Otherwise nothing is
    /// left of it.
    fn file(
        &self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let file = (e.inum, &e.inode);
        if e.inode.bi_size <= self.img.piece() {
            let mut data = Vec::new();
            let read = self.img.read_file(file, &mut |d| {
                data.extend_from_slice(d);
                Ok(())
            });
            let mut lost = Lost {
                why: read.err(),
                ..Lost::default()
            };
            self.suspect(e, &mut lost);
            match lost.any() {
                false if !self.how.good() => return Err(Failed::LeftOut),
                false => {
                    let out = (self.create)(to).map_err(Failed::Host)?;
                    let f = written(out, |out| out.write(&data));
                    let f = f.map_err(|e| Failed::Host(removed(to, e)))?;
                    self.set_time(e, &f, to, report);
                    return Ok(());
                }
                true if !self.how.rescue => return Err(bad(&lost, |why| why)),
                true => {}
            }
        }
        if !self.how.good() {
            if !self.to_rescue(e).map_err(Failed::Host)? {
                return Err(Failed::LeftOut);
            }
            let dir = to.parent().unwrap_or(self.dir);
            std::fs::create_dir_all(dir).map_err(Failed::Host)?;
        }
        match self.part_file(e, to).map_err(Failed::Host)? {
            Some((at, out)) => self.in_pieces(e, to, (at, out), report),
            None => self.at_once(e, to, report),
        }
    }

    /// Whether @e is not known to be good. Read only if nothing else says so.
    fn to_rescue(&self, e: &Entry) -> io::Result<bool> {
        let mut lost = Lost::default();
        if self.suspect(e, &mut lost).is_none() {
            self.copy(e, false, &mut lost, &mut Nowhere)?;
        }
        Ok(lost.any())
    }

    /// The file @e to @out, the new file at @at, which gets the name @to if
    /// nothing is missing.
    fn in_pieces(
        &self,
        e: &Entry,
        to: &Path,
        (place, out): (Place, Box<dyn Out>),
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let (size, at) = (e.inode.bi_size, &place.path);
        let mut lost = Lost::default();
        let worthless = |lost: &Lost| match self.how.rescue {
            true => lost.why.is_some() && lost.unread == size,
            false => lost.any(),
        };
        let f = written(out, |out| {
            self.copy(e, self.how.rescue, &mut lost, out)?;
            // finish() sets the length, which can fill a disk without sparse files
            match worthless(&lost) {
                true => Err(io::ErrorKind::InvalidData.into()),
                false => Ok(()),
            }
        });
        let f = match f {
            Ok(f) => f,
            Err(_) if worthless(&lost) => return Err(bad(&lost, |why| gone(at, why))),
            Err(why) if is_full(&why) && (lost.any() || self.suspect(e, &mut lost).is_some()) => {
                let no_room = |lost: String| {
                    format!(
                        "{lost}; its size of {size} bytes may be wrong too, and has no room in \
                         the target ({why})"
                    )
                };
                return Err(bad(&lost, |why| gone(at, no_room(why))));
            }
            Err(why) => return Err(Failed::Host(removed(at, why))),
        };
        if let Some(verdict) = lost.verdict() {
            self.set_time(e, &f, at, report);
            drop(f);
            let place = self.unverified(e, to, place, verdict);
            return Err(Failed::Bad(verdict, true, lost.kept(size, &place.told)));
        }
        self.set_time(e, &f, to, report);
        drop(f);
        named(at, to).map_err(|why| Failed::Unnamed(why, at.clone()))
    }

    /// The file @e at @to, as it can have no other name. It is read once before
    /// it is made: a damaged one is not kept.
    fn at_once(
        &self,
        e: &Entry,
        to: &Path,
        report: &mut Report<'_>,
    ) -> std::result::Result<(), Failed> {
        let whole = |out: &mut dyn Out| {
            let mut lost = Lost::default();
            self.copy(e, false, &mut lost, out).map(|()| lost)
        };
        let not_kept = |why: String| match self.how.rescue {
            true => {
                format!("{why}; what could be read was not kept, as no NAME.incomplete can be made")
            }
            false => why,
        };
        let lost = whole(&mut Nowhere).map_err(Failed::Host)?;
        if lost.any() {
            return Err(bad(&lost, not_kept));
        }
        let out = (self.create)(to).map_err(Failed::Host)?;
        let mut lost = Lost::default();
        let f = written(out, |out| {
            lost = whole(out)?;
            match lost.any() {
                true => Err(io::ErrorKind::InvalidData.into()),
                false => Ok(()),
            }
        });
        match f {
            Ok(f) => {
                self.set_time(e, &f, to, report);
                Ok(())
            }
            Err(_) if lost.any() => Err(bad(&lost, |why| gone(to, not_kept(why)))),
            Err(why) => Err(Failed::Host(removed(to, why))),
        }
    }

    /// @e to @out, up to the first place that cannot be read, or with @rescue
    /// all that can be; what is wrong with it to @lost.
    fn copy(&self, e: &Entry, rescue: bool, lost: &mut Lost, out: &mut dyn Out) -> io::Result<()> {
        let file = (e.inum, &e.inode);
        let mut stepped = Stepped::default();
        for range in pieces(e.inode.bi_size, self.img.piece()) {
            match self.img.read(file, range.clone()) {
                Ok(data) => out.write(&data)?,
                Err(why) if rescue => {
                    let (data, missing) = salvage(self.img, file, range, &mut stepped);
                    if missing != 0 {
                        lost.unread += missing;
                        lost.why.get_or_insert(why);
                    }
                    out.write(&data)?;
                }
                Err(why) => {
                    lost.why = Some(why);
                    return Ok(());
                }
            }
        }
        self.suspect(e, lost);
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
                host_shown(to)
            )),
        }
    }

    /// The names beside @to for what is saved of @e, but for those that an entry
    /// of the image has.
    fn places(&self, e: &Entry, to: &Path, verdict: Verdict) -> impl Iterator<Item = Place> {
        let dir = to.parent().unwrap_or(self.dir).to_path_buf();
        // an Entry's name is UTF-8: host_path() has looked
        let name = to.file_name().unwrap_or_default().to_string_lossy();
        let name = name.into_owned();
        let above = parent(&e.path);
        (1..=MAX_FREE_NAMES).filter_map(move |n| {
            let this = saved_name(&name, verdict, n);
            let taken = self.names.contains(&folded(&join(above, this.as_bytes())));
            (!taken).then(|| {
                let shown = host_shown(Path::new(&this));
                let first = host_shown(Path::new(&saved_name(&name, verdict, 1)));
                Place {
                    path: dir.join(&this),
                    told: match n {
                        1 => shown,
                        _ => format!("{shown} ({first} is taken)"),
                    },
                }
            })
        })
    }

    /// Where the file @e is, all of it written to @part, once it has the name for
    /// @verdict. If that cannot be given it keeps the one it has.
    fn unverified(&self, e: &Entry, to: &Path, part: Place, verdict: Verdict) -> Place {
        if verdict == Verdict::Damaged {
            return part;
        }
        for place in self.places(e, to, verdict) {
            match named(&part.path, &place.path) {
                Ok(()) => return place,
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
                Err(_) => break,
            }
        }
        part
    }

    /// A new file for the parts of @e beside @to, under a name no entry of the
    /// image has. None if there can be none, as when @to's is as long as a name
    /// can be. An error if @to is taken, before all of @e is read for nothing.
    fn part_file(&self, e: &Entry, to: &Path) -> io::Result<Option<(Place, Box<dyn Out>)>> {
        // the good file of an export before does no harm: @to is not made
        if self.how.good() {
            free(to)?;
        }
        for place in self.places(e, to, Verdict::Damaged) {
            match (self.create)(&place.path) {
                Ok(out) => return Ok(Some((place, out))),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
                Err(_) => return Ok(None),
            }
        }
        Ok(None)
    }
}

/// Nothing of a file is exported; @say adds to why.
fn bad(lost: &Lost, say: impl FnOnce(String) -> String) -> Failed {
    // only what has a verdict comes here
    let verdict = lost.verdict().unwrap_or(Verdict::Damaged);
    Failed::Bad(verdict, false, say(lost.skipped()))
}

/// Where a file goes that is only looked at.
struct Nowhere;

impl Out for Nowhere {
    fn write(&mut self, _: &[u8]) -> io::Result<()> {
        Ok(())
    }

    fn finish(self: Box<Self>) -> io::Result<File> {
        Err(io::ErrorKind::Unsupported.into())
    }
}

/// @out, all of it written by @write; closed if that fails, so that it can be
/// removed.
fn written(
    mut out: Box<dyn Out>,
    write: impl FnOnce(&mut dyn Out) -> io::Result<()>,
) -> io::Result<File> {
    write(&mut *out)?;
    out.finish()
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
        all: false,
    };
    const RESCUE: How = How {
        rescue: true,
        all: true,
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

    /// @said a line each, without the `bcw: ` that all but the last words have.
    fn lines(said: &str) -> Vec<&str> {
        said.lines()
            .map(|l| l.strip_prefix("bcw: ").unwrap_or(l))
            .collect()
    }

    const AGAIN: &str =
        "To save what can be read of the skipped files, run it again with --rescue.";

    /// The list in @to.
    fn list(to: &Scratch) -> Vec<String> {
        let text = String::from_utf8(to.read("bcw-skipped.txt")).unwrap();
        text.lines().map(str::to_owned).collect()
    }

    #[test]
    fn r2_r3_a_damaged_file_is_skipped_and_named() {
        let to = Scratch::new("unreadable");
        let img = TestTree::new()
            .dir("d")
            .file("d/a", b"one")
            .file_cut("d/b", b"two", 0)
            .file("d/c", b"three")
            .file("z", b"four");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bcw-skipped.txt", "d/", "d/a", "d/c", "z"]);
        assert_eq!(to.read("d/c"), b"three");
        assert_eq!(
            list(&to),
            ["not read: /d/b: damaged: reading file data: EIO"]
        );
        let lines = lines(&said);
        assert_eq!(
            lines,
            [
                "not read: /d/b: damaged: reading file data: EIO",
                "Export finished with errors.",
                "  3 files copied",
                "  1 damaged file skipped",
                "  (list: bcw-skipped.txt)",
                "To save what can be read of the skipped file, run it again with --rescue.",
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
        assert_eq!(
            to.holds(),
            ["bad/", "bad/early", "bcw-skipped.txt", "good/", "good/f"]
        );
        assert!(
            said.starts_with("bcw: not read: /a: unreadable: inode 1:"),
            "{said}"
        );
        assert!(said.contains("\nbcw: not read: /bad: unreadable: reading a directory: EIO\n"));
        assert!(said.contains(
            "\n  1 damaged file skipped\n  \
             1 folder that may hold more files than were found\n  (list: bcw-skipped.txt)\n"
        ));
    }

    /// @len bytes, none of them zero.
    fn data(len: usize) -> Vec<u8> {
        (0..len).map(|i| (i % 251) as u8 + 1).collect()
    }

    #[test]
    fn r2_nothing_of_a_damaged_file_is_copied_unless_asked_for() {
        let img = TestTree::new()
            .file_cut("large", &data(3 * PIECE), 2 * PIECE)
            .file_bad("small", &data(PIECE), 512, &[7])
            .file("z", b"good");
        let to = Scratch::new("damaged");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bcw-skipped.txt", "z"]);
        assert_eq!(
            lines(&said),
            [
                "not read: /large: damaged: reading file data: EIO",
                "not read: /small: damaged: reading file data: EIO",
                "Export finished with errors.",
                "  1 file copied",
                "  2 damaged files skipped",
                "  (list: bcw-skipped.txt)",
                AGAIN,
            ]
        );
    }

    #[test]
    fn r4_r6_a_rescued_file_has_all_that_can_be_read_at_its_place() {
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
            assert_eq!(to.holds(), ["bcw-skipped.txt", "f.incomplete", "g", "h"]);
            assert!(to.read("f.incomplete") == want, "{name}");
            assert!(to.read("h") == whole, "{name}");
            let part = to.0.join("f.incomplete");
            let line = format!(
                "not read: /f: damaged: reading file data: EIO; {missing} of its {len} bytes are \
                 missing, the rest is in f.incomplete, with zeroes in their place"
            );
            assert_eq!(list(&to), [&*line]);
            assert_eq!(
                lines(&said),
                [
                    &*line,
                    "Export finished with errors.",
                    "  2 files copied",
                    "  1 damaged file saved as NAME.incomplete, as far as it can be read",
                    "  (list: bcw-skipped.txt)",
                ]
            );
            let time = std::fs::metadata(part).unwrap().modified().unwrap();
            assert_eq!(time, UNIX_EPOCH + Duration::from_secs(1));
        }
    }

    #[test]
    fn r4_a_rescue_tells_the_files_of_which_nothing_is_left() {
        let to = Scratch::new("nothing");
        let img = TestTree::new()
            .file_cut("a", &data(3 * PIECE), 0)
            .file_cut("b", b"small", 0)
            .file_bad("c", &data(PIECE), 1024, &[2]);
        let (code, said) = rescued(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bcw-skipped.txt", "c.incomplete"]);
        assert!(said.contains("/a: damaged: reading file data: EIO\n"));
        assert!(said.ends_with(
            "\n  1 damaged file saved as NAME.incomplete, as far as it can be read\n  \
             2 damaged files skipped\n  (list: bcw-skipped.txt)\n"
        ));
    }

    #[test]
    fn r2_r4_a_file_whose_extents_are_wrong_is_damaged_though_all_of_it_was_read() {
        for (len, bad, gone, up_to) in [
            (PIECE, &[][..], 1024, 1024),
            (100, &[], 1 << 20, 100),
            (3 * PIECE, &[], 1024, 1024),
            (3 * PIECE, &[], 0, 0),
            (3 * PIECE, &[2, 3], 1024, 2048),
            (3 * PIECE, &[], 9 * PIECE as u64, 3 * PIECE),
        ] {
            let whole = data(len);
            let img = TestTree::new()
                .file_bad("f", &whole, 512, bad)
                .doubtful("f", gone)
                .file("g", &whole);
            let to = Scratch::new("doubt");
            let (code, said) = exported(&img, &to);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["bcw-skipped.txt", "g"]);
            assert!(said.contains("  1 damaged file skipped"), "{said}");

            let to = Scratch::new("doubt-rescue");
            let (code, said) = rescued(&img, &to);
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["bcw-skipped.txt", "f.incomplete", "g"]);
            let mut want = whole.clone();
            bad.iter().for_each(|b| want[b * 512..][..512].fill(0));
            assert!(to.read("f.incomplete") == want);
            let missing =
                format!("up to {up_to} of its {len} bytes are missing, nobody can say where; ");
            let missing = if up_to == 0 { "" } else { &missing };
            let line = format!(
                "its extents are wrong; {missing}what was read is in f.incomplete, and some of it \
                 may be wrong or at a wrong place\n"
            );
            assert!(said.contains(&line), "{said}");
        }
    }

    /// create(), but that a file's length cannot be set.
    fn no_room_at_the_end(path: &Path) -> io::Result<Box<dyn Out>> {
        struct Full(Box<dyn Out>);
        impl Out for Full {
            fn write(&mut self, data: &[u8]) -> io::Result<()> {
                self.0.write(data)
            }

            fn finish(self: Box<Self>) -> io::Result<File> {
                Err(io::ErrorKind::StorageFull.into())
            }
        }
        match path.extension().is_some_and(|e| e == "incomplete") {
            true => Ok(Box::new(Full(create(path)?))),
            false => create(path),
        }
    }

    #[test]
    fn a_damaged_file_with_a_size_the_disk_has_no_room_for_does_not_end_the_export() {
        let img = TestTree::new()
            .file_cut("a", &data(3 * PIECE), 0)
            .file_cut("b", &data(3 * PIECE), PIECE)
            .file("c", &data(3 * PIECE))
            .doubtful("c", 0)
            .file("z", b"1");
        let to = Scratch::new("no-room");
        let (code, said) =
            ended(|report| export(&img, &no_room_at_the_end, &[], &to.0, RESCUE, report));
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bcw-skipped.txt", "z"]);
        let lines = lines(&said);
        assert_eq!(lines[0], "not read: /a: damaged: reading file data: EIO");
        for (line, name) in lines[1..3].iter().zip(["b", "c"]) {
            assert!(line.starts_with(&format!("not read: /{name}: damaged: ")));
            assert!(line.contains("; its size of 12288 bytes may be wrong too, and has no room"));
        }
        assert_eq!(lines[5], "  3 damaged files skipped");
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
        assert_eq!(said, "bcw: Export finished. 3 files copied.\n");
    }

    #[test]
    fn r1_r2_nothing_below_a_directory_with_doubtful_names_is_trusted() {
        let img = TestTree::new()
            .file("a", b"1")
            .dir("d")
            .doubtful_dir("d")
            .file("d/b", b"2")
            .dir("d/e")
            .file("d/e/c", &data(3 * PIECE))
            .dir("f")
            .file("f/g", b"4");
        let to = Scratch::new("names");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(
            to.holds(),
            ["a", "bcw-skipped.txt", "d/", "d/e/", "f/", "f/g"]
        );
        assert_eq!(said.matches("bcw: not read: ").count(), 1, "{said}");
        for file in ["/d/b", "/d/e/c"] {
            let line = format!(
                "bcw: not verified: {file}: the index that leads to it is damaged (names)\n"
            );
            assert!(said.contains(&line), "{said}");
        }
        assert!(said.contains(
            "\n  2 files copied\n  2 files skipped that cannot be verified: they are \
             probably fine, but the index that leads to them is damaged\n  \
             1 folder that may hold more files than were found\n  (list: bcw-skipped.txt)\n"
        ));
        let to = Scratch::new("names-rescue");
        rescued(&img, &to);
        assert_eq!(to.read("d/b.unverified"), b"2");
        assert!(to.read("d/e/c.unverified") == data(3 * PIECE));

        for (img, at) in [
            (&img, "d/e"),
            (
                &TestTree::new().dir("d").file("d/b", b"2").doubtful_dir(""),
                "d",
            ),
        ] {
            let path: Vec<_> = at.split('/').map(|c| c.as_bytes().to_vec()).collect();
            let to = Scratch::new("names-above");
            let (code, said) = ended(|report| export(img, &create, &path, &to.0, WHOLE, report));
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["bcw-skipped.txt"]);
        }
    }

    #[test]
    fn r1_a_file_that_its_damaged_inode_makes_something_else_is_named() {
        let to = Scratch::new("kind");
        let img = TestTree::new()
            .bad_symlink("a")
            .doubtful("a", 0)
            .bad_symlink("b")
            .dir("d")
            .doubtful("d", 0)
            .dir("e")
            .doubtful("e", 0)
            .file("e/f", b"1")
            .file("g", b"1");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        let lines = lines(&said);
        assert_eq!(lines[0], "not read: /a: damaged: its extents are wrong");
        assert_eq!(lines[1], "not supported: /b: a symlink");
        assert_eq!(lines[2], format!("not read: /d: {DOUBTFUL_NAMES}"));
        assert_eq!(lines[3], "Export finished with errors.");
        assert_eq!(to.holds(), ["bcw-skipped.txt", "d/", "e/", "e/f", "g"]);
    }

    #[test]
    fn what_cannot_be_verified_keeps_its_ending() {
        for (name, first, second) in [
            (
                "photo.jpg",
                "photo.unverified.jpg",
                "photo.unverified-2.jpg",
            ),
            ("README", "README.unverified", "README.unverified-2"),
            (".bashrc", ".bashrc.unverified", ".bashrc.unverified-2"),
            (".a.b", ".a.unverified.b", ".a.unverified-2.b"),
            ("..x", "..x.unverified", "..x.unverified-2"),
            ("a.tar.gz", "a.tar.unverified.gz", "a.tar.unverified-2.gz"),
            ("a.", "a..unverified", "a..unverified-2"),
            (
                "\u{e9}.\u{fc}",
                "\u{e9}.unverified.\u{fc}",
                "\u{e9}.unverified-2.\u{fc}",
            ),
        ] {
            assert_eq!(saved_name(name, Verdict::Unverified, 1), first);
            assert_eq!(saved_name(name, Verdict::Unverified, 2), second);
        }
        assert_eq!(saved_name("a.b", Verdict::Damaged, 1), "a.b.incomplete");
        assert_eq!(saved_name("a.b", Verdict::Damaged, 2), "a.b.incomplete-2");
    }

    #[test]
    fn r7_a_file_that_cannot_be_verified_takes_no_name() {
        let to = Scratch::new("unverified-names");
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("a.unverified.x"), b"mine").unwrap();
        let img = TestTree::new()
            .file("a.x", b"1")
            .unverified("a.x")
            .file("b.x", &data(3 * PIECE))
            .unverified("b.x")
            .file("B.Unverified.X", b"the image's own");
        let (code, said) = rescued(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(
            to.holds(),
            [
                "B.Unverified.X",
                "a.unverified-2.x",
                "a.unverified.x",
                "b.unverified-2.x",
                "bcw-skipped.txt"
            ]
        );
        assert_eq!(to.read("a.unverified.x"), b"mine");
        assert_eq!(to.read("a.unverified-2.x"), b"1");
        assert!(said.contains(
            "what was read is in a.unverified-2.x (a.unverified.x is taken), and it is probably"
        ));
    }

    #[test]
    fn a_file_that_cannot_be_verified_is_told_from_a_damaged_one() {
        let img = TestTree::new()
            .file("a", b"1")
            .unverified("a")
            .file_cut("b", &data(3 * PIECE), PIECE)
            .unverified("b")
            .file("c", &data(3 * PIECE))
            .unverified("c");
        let to = Scratch::new("unverified");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["bcw-skipped.txt"]);
        const INDEX: &str = "the index that leads to it is damaged (inodes)";
        assert_eq!(
            list(&to),
            [
                "not read: /b: damaged: reading file data: EIO".into(),
                format!("not verified: /a: {INDEX}"),
                format!("not verified: /c: {INDEX}"),
            ]
        );
        assert!(said.contains(
            "\n  1 damaged file skipped\n  2 files skipped that cannot be verified: they are "
        ));

        let to = Scratch::new("unverified-rescue");
        let (_, said) = rescued(&img, &to);
        assert_eq!(
            to.holds(),
            [
                "a.unverified",
                "b.incomplete",
                "bcw-skipped.txt",
                "c.unverified"
            ]
        );
        assert!(to.read("c.unverified") == data(3 * PIECE));
        assert!(said.contains(&format!(
            "bcw: not verified: /c: {INDEX}; what was read is in c.unverified, and it is probably \
             fine\n"
        )));
        assert!(said.contains(&format!(
            "EIO; {INDEX}; up to {} of its {} bytes are missing, nobody can say where; ",
            2 * PIECE,
            3 * PIECE
        )));
    }

    #[test]
    fn r4_r7_a_rescue_goes_into_the_folder_of_the_export_before() {
        const ONLY: How = How {
            all: false,
            ..RESCUE
        };
        let large = data(3 * PIECE);
        let img = TestTree::new()
            .file("a", b"1")
            .file_cut("b", b"two", 0)
            .bad_symlink("l")
            .dir("d")
            .file("d/good", &large)
            .file_bad("d/bad", &large, 512, &[3])
            .file_cut("d/none", &large, 0)
            .file("d/maybe.x", b"2")
            .unverified("d/maybe.x")
            .dir("e")
            .file("e/good", b"1");
        for before in [0, 1, 2] {
            let to = Scratch::new("only");
            if before > 0 {
                exported(&img, &to);
            }
            let rescue = || ended(|report| export(&img, &create, &[], &to.0, ONLY, report));
            if before == 2 {
                rescue();
            }
            let held = to.holds();
            let (code, said) = rescue();
            assert_eq!(code, 6, "{said}");
            let mut new = to.holds();
            new.retain(|p| !held.contains(p));
            let want: &[&str] = match before {
                0 => &[
                    "bcw-skipped.txt",
                    "d/",
                    "d/bad.incomplete",
                    "d/maybe.unverified.x",
                ],
                1 => &[
                    "bcw-skipped-2.txt",
                    "d/bad.incomplete",
                    "d/maybe.unverified.x",
                ],
                _ => &[
                    "bcw-skipped-3.txt",
                    "d/bad.incomplete-2",
                    "d/maybe.unverified-2.x",
                ],
            };
            assert_eq!(new, want);
            assert_eq!(
                said.contains("is in d/bad.incomplete-2 (")
                    || said.contains("bad.incomplete is taken)"),
                before == 2,
                "{said}"
            );
            let mut want = large.clone();
            want[3 * 512..4 * 512].fill(0);
            assert!(to.read("d/bad.incomplete") == want);
            assert!(said.contains(
                "\n  1 damaged file saved as NAME.incomplete, as far as it can be read\n  \
                 2 damaged files skipped\n  1 file saved with .unverified in its name: "
            ));
            assert!(
                said.contains("\n  3 good files left out: --rescue --all copies them too\n"),
                "{said}"
            );
            assert!(!said.contains("not supported"), "{said}");
        }
    }

    #[test]
    fn r7_a_rescued_part_takes_no_name_of_the_image_s_or_of_a_file_that_is_there() {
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
                "bcw-skipped.txt",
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
        assert_eq!(to.holds().len(), 4);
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
        assert_eq!(
            lines[1..],
            [
                "Export finished with errors.",
                "  1 problem with writing to the target",
                "  (list: bcw-skipped.txt)"
            ]
        );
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
            let how = How {
                max_output,
                rescue,
                all: rescue,
            };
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
            assert_eq!(to.holds(), ["a", "bcw-skipped.txt", "c"]);
            assert!(said.contains(
                "bcw: not read: /b: left out because of its size: it claims 1152921504606846976 \
                 bytes, more than the output limit of 1000\n"
            ));
            assert!(
                said.contains(&format!("\n  {unread} damaged file")),
                "{said}"
            );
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
    fn r6_a_part_that_cannot_have_a_name_is_not_kept() {
        let long = "x".repeat(255);
        let img = TestTree::new()
            .file_cut(&long, &[7; 2 * PIECE], PIECE)
            .file(&"y".repeat(255), &[7; 2 * PIECE])
            .file_bad(&"z".repeat(255), &[7; PIECE], 512, &[1]);
        for (how, end) in [
            (WHOLE, ": damaged: reading file data: EIO\n"),
            (
                RESCUE,
                "EIO; what could be read was not kept, as no NAME.incomplete can be made\n",
            ),
        ] {
            let to = Scratch::new("long");
            let made = RefCell::default();
            let make = while_somebody_makes(&made, None);
            let (code, said) = ended(|report| export(&img, &make, &[], &to.0, how, report));
            assert_eq!(code, 6, "{said}");
            assert_eq!(to.holds(), ["bcw-skipped.txt", &"y".repeat(255)]);
            assert_eq!(said.matches(end).count(), 2, "{said}");
            // R6: not even for a moment
            assert_eq!(
                *made.borrow(),
                ["y".repeat(255).as_str(), "bcw-skipped.txt"]
            );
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
            let c = to.0.join("c").display().to_string();
            let lines = lines(&said);
            assert!(lines[0].starts_with("not read: /b: "), "{said}");
            assert!(lines[1].starts_with(&format!("Export stopped at /c: {c}: ")));
            assert!(lines[1].ends_with(". What comes after it was not copied."));
            assert_eq!(lines[2], "  1 file copied");
            assert!(
                lines[4].starts_with("  (the list of them could not be written: "),
                "{said}"
            );
            assert_eq!(lines[3], "  1 damaged file skipped");
            assert_eq!(lines.len(), 6);
        }
    }

    #[test]
    fn an_export_that_stopped_says_so_with_nothing_else_to_name() {
        let to = Scratch::new("stopped");
        let img = TestTree::new().dir("d").file("d/a", &[1; PIECE]);
        let full = disk_with(0, io::ErrorKind::StorageFull);
        let (code, said) = exported_by(&full, &img, &to);
        assert_eq!(code, 3, "{said}");
        assert!(said.starts_with("bcw: Export stopped at /d/a: "), "{said}");
        assert_eq!(said.lines().count(), 1);
        assert_eq!(to.holds(), ["d/"]);
    }

    #[test]
    fn the_list_of_an_export_that_stopped_says_that_it_ends_there() {
        let to = Scratch::new("stopped-list");
        std::fs::create_dir(&to.0).unwrap();
        std::fs::write(to.0.join("y"), b"mine").unwrap();
        let img = unreadable(101).file("y", b"1").file_cut("yy", b"2", 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 3, "{said}");
        let text = list(&to);
        assert_eq!(
            text[0],
            "The export stopped at /y: what comes after it is not listed."
        );
        assert_eq!(text.len(), 102);
        assert!(text[101].starts_with("not read: /f100: "));
        assert!(said.contains("\nbcw: Export stopped at /y: "));
        assert!(said.contains("; nothing is overwritten, so export into an empty folder. What"));
        assert!(!said.contains("yy"));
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
        assert_eq!(to.holds(), ["a", "bcw-skipped.txt"]);
        let lines = lines(&said);
        assert!(lines[1].starts_with("not written: /\u{e9}"), "{said}");
        assert_eq!(
            lines[2..],
            [
                "Export finished with errors.",
                "  1 file copied",
                "  1 damaged file skipped",
                "  1 problem with writing to the target",
                "  (list: bcw-skipped.txt)",
                "To save what can be read of the skipped file, run it again with --rescue.",
            ]
        );
    }

    /// @n files that cannot be read, and one that can.
    fn unreadable(n: usize) -> TestTree {
        (0..n).fold(TestTree::new().file("z", b"last"), |img, i| {
            img.file_cut(&format!("f{i:03}"), b"x", 0)
        })
    }

    #[test]
    fn r3_all_failures_are_in_the_list_and_the_first_hundred_said() {
        for n in [1, 100, 101] {
            let to = Scratch::new("many");
            let (code, said) = exported(&unreadable(n), &to);
            assert_eq!(code, 6);
            assert_eq!(to.holds(), ["bcw-skipped.txt", "z"]);
            let (said, list) = (lines(&said), list(&to));
            assert_eq!(list.len(), n);
            assert_eq!(
                list[n - 1],
                format!("not read: /f{:03}: damaged: reading file data: EIO", n - 1)
            );
            assert_eq!(said[..n.min(100)], list[..n.min(100)]);
            // past the first hundred one line says that there are more
            let more = "not read: more, only counted from here on";
            assert_eq!(said.contains(&more), n > 100);
            assert_eq!(said.len(), n.min(101) + 5);
        }
    }

    #[test]
    fn the_list_overwrites_no_file() {
        let to = Scratch::new("list-taken");
        let img = unreadable(101).file("bcw-skipped.txt", b"the image's own");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(to.read("bcw-skipped.txt"), b"the image's own");
        assert!(said.contains("\n  101 damaged files skipped\n  (list: bcw-skipped-2.txt)\n"));
        assert!(
            to.read("bcw-skipped-2.txt")
                .starts_with(b"not read: /f000: ")
        );
    }

    #[test]
    fn the_list_has_no_name_of_the_image_s_whether_that_was_copied_or_not() {
        let to = Scratch::new("list-name");
        let img = unreadable(101)
            .file_cut("BCW-skipped.txt", b"unreadable", 0)
            .no_inode("bcw-skipped-2.txt")
            .dir("d")
            .file("d/bcw-skipped-3.txt", b"1");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6);
        assert_eq!(
            to.holds(),
            ["bcw-skipped-3.txt", "d/", "d/bcw-skipped-3.txt", "z"]
        );
        assert!(said.contains("\n  103 damaged files skipped\n  (list: bcw-skipped-3.txt)\n"));

        let to = Scratch::new("list-no-name");
        let taken = (2..=MAX_FREE_NAMES).map(|n| format!("bcw-skipped-{n}.txt"));
        let img = taken.fold(TestTree::new().no_inode("bcw-skipped.txt"), |img, n| {
            img.no_inode(&n)
        });
        let (code, said) = exported(&img.no_inode("one more"), &to);
        assert_eq!(code, 6);
        assert_eq!(to.holds(), [""; 0]);
        assert!(said.contains("\n  (the list of them could not be written: "));
        assert!(said.contains(": bcw-skipped.txt and 99 names like it are taken)\n"));
    }

    #[test]
    fn r3_links_do_not_hide_the_files_that_could_not_be_read() {
        let to = Scratch::new("links");
        let links = (0..150).fold(TestTree::new().dir("bin").dir("home"), |img, i| {
            img.bad_symlink(&format!("bin/l{i:03}"))
        });
        let img = links
            .file_cut("home/a", b"1", 0)
            .file_cut("home/b", b"2", 0);
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 6, "{said}");
        let list = list(&to);
        assert!(list[0].starts_with("not read: /home/a: "), "{said}");
        assert!(list[1].starts_with("not read: /home/b: "), "{said}");
        assert_eq!(list[2], "not supported: /bin/l000: a symlink");
        assert_eq!(list.len(), 152);
        assert!(said.contains(
            "\n  2 damaged files skipped\n  \
             150 symlinks or special files left out: not supported yet\n  \
             (list: bcw-skipped.txt)\n"
        ));
    }

    #[test]
    fn a_list_that_cannot_be_written_is_said_and_changes_no_code() {
        let to = Scratch::new("list-full");
        let full = disk_with(100, io::ErrorKind::StorageFull);
        let (code, said) = exported_by(&full, &unreadable(101), &to);
        assert_eq!(code, 6, "{said}");
        assert_eq!(to.holds(), ["z"]);
        let file = to.0.join("bcw-skipped.txt").display().to_string();
        assert!(said.contains(&format!(
            "\n  101 damaged files skipped\n  (the list of them could not be written: {file}: "
        )));
    }

    #[test]
    fn a_kind_that_is_not_supported_is_counted_and_no_error() {
        let to = Scratch::new("skipped");
        let img = TestTree::new().file("a", b"1").bad_symlink("l");
        let (code, said) = exported(&img, &to);
        assert_eq!(code, 0);
        assert_eq!(
            lines(&said),
            [
                "not supported: /l: a symlink",
                "Export finished. 1 file copied.",
                "  1 symlink or special file left out: not supported yet",
            ]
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
