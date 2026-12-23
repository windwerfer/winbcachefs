// SPDX-License-Identifier: GPL-2.0
//! What a command could not give: each entry named on stderr as it is met,
//! all of them counted at the end, and which error the command ends with.

use crate::damage::Damage;
use crate::ending::Ending;
use bcw_core::error::{Class, Error, Result};
use bcw_core::names::shorten;
use std::fmt::Display;
use std::io::Write;

/// The most lines that name an entry, of each kind: a hostile image can hold
/// any number of unreadable ones. The engine's own log is not counted: `fs/`
/// writes a line or more for each.
const MAX_NAMED: u64 = 100;

/// A power cut leaves the last write to the journal half done, and leaving it
/// out is right; a damaged one looks the same, so it is said and no error.
const TORN: &str = "note: the last changes before a crash or power cut were incomplete and are \
                    left out; this is the state just before them.";

/// The most bytes kept of what an export did not copy, for its list: a
/// hostile image can have any number of long paths.
const MAX_KEPT: usize = 16 << 20;

pub struct Report<'a> {
    err: &'a mut dyn Write,
    unread: u64,
    /// Those of them that are directories, and files of which a part was kept.
    folders: u64,
    parts: u64,
    unwritten: u64,
    unsupported: u64,
    /// What is named, for a command that ends with a list.
    kept: Option<Kept>,
    /// How an export ended, for its last words.
    ending: Option<Ending>,
}

/// What was lost comes before what is not supported, which is no error, and
/// MAX_KEPT is not used up by that first.
#[derive(Default)]
struct Kept {
    lost: Group,
    unsupported: Group,
    bytes: usize,
}

/// The first entries of a kind.
#[derive(Default)]
struct Group {
    entries: Vec<Named>,
    /// All there were, also those past MAX_KEPT.
    all: usize,
}

/// An entry of the image, and what became of it.
struct Named {
    what: &'static str,
    path: String,
    why: String,
}

impl Named {
    fn bytes(&self) -> usize {
        size_of::<Named>() + self.path.len() + self.why.len()
    }
}

impl Kept {
    fn add_lost(&mut self, named: Named) {
        while self.bytes + named.bytes() > MAX_KEPT {
            let Some(last) = self.unsupported.entries.pop() else {
                break;
            };
            self.bytes -= last.bytes();
        }
        self.lost.add(named, &mut self.bytes);
    }

    fn add_unsupported(&mut self, named: Named) {
        self.unsupported.add(named, &mut self.bytes);
    }

    fn all(&self) -> usize {
        self.lost.all + self.unsupported.all
    }

    /// What is kept, in the order of the list.
    fn entries(&self) -> impl Iterator<Item = &Named> {
        self.lost.entries.iter().chain(&self.unsupported.entries)
    }

    /// The list, a line each, after @stopped, if the export did not come to
    /// its end.
    fn text(&self, stopped: Option<&str>) -> String {
        let mut text = stopped.map_or(String::new(), |s| format!("{s}\n"));
        for e in self.entries() {
            text += &format!("{}: {}: {}\n", e.what, e.path, e.why);
        }
        let more = self.all() - self.entries().count();
        if more != 0 {
            text += &format!(
                "... and {more} more ({} not read or not written, {} not supported): \
                 this list ends at {MAX_KEPT} bytes\n",
                self.lost.left_out(),
                self.unsupported.left_out()
            );
        }
        text
    }
}

impl Group {
    /// Once one is left out all after it are: the list says where it ends.
    fn add(&mut self, named: Named, bytes: &mut usize) {
        let with = *bytes + named.bytes();
        if with <= MAX_KEPT && self.left_out() == 0 {
            *bytes = with;
            self.entries.push(named);
        }
        self.all += 1;
    }

    fn left_out(&self) -> usize {
        self.all - self.entries.len()
    }
}

impl<'a> Report<'a> {
    pub fn new(err: &'a mut dyn Write) -> Self {
        Report {
            err,
            unread: 0,
            folders: 0,
            parts: 0,
            unwritten: 0,
            unsupported: 0,
            kept: None,
            ending: None,
        }
    }

    /// Keep what is named from here on for ended().
    pub fn keep(&mut self) {
        self.kept = Some(Kept::default());
    }

    /// @line on stderr. With stderr gone there is nobody to tell.
    pub fn say(&mut self, line: impl Display) {
        let _ = writeln!(self.err, "bcw: {line}");
    }

    /// @path of the image cannot be read, or not whole.
    pub fn unread(&mut self, path: &str, why: impl Display) {
        self.unread += 1;
        self.name("not read", self.unread, path, why, Kept::add_lost);
    }

    /// @path of the image is damaged, and a part of it was kept.
    pub fn unread_in_part(&mut self, path: &str, why: impl Display) {
        self.parts += 1;
        self.unread(path, why);
    }

    /// @path of the image was not written to the host, or not whole.
    pub fn unwritten(&mut self, path: &str, why: impl Display) {
        self.unwritten += 1;
        self.name("not written", self.unwritten, path, why, Kept::add_lost);
    }

    /// @path of the image is of a kind that is not exported: no error.
    pub fn unsupported(&mut self, path: &str, why: impl Display) {
        self.unsupported += 1;
        self.name(
            "not supported",
            self.unsupported,
            path,
            why,
            Kept::add_unsupported,
        );
    }

    fn name(
        &mut self,
        what: &'static str,
        nth: u64,
        path: &str,
        why: impl Display,
        add: fn(&mut Kept, Named),
    ) {
        let named = Named {
            what,
            path: path.to_owned(),
            why: why.to_string(),
        };
        if nth <= MAX_NAMED {
            self.say_named(&named);
        } else if nth == MAX_NAMED + 1 {
            self.say(format_args!("{what}: more, only counted from here on"));
        }
        if let Some(kept) = &mut self.kept {
            add(kept, named);
        }
    }

    fn say_named(&mut self, e: &Named) {
        let path = shorten(e.path.clone());
        self.say(format_args!("{}: {path}: {}", e.what, e.why));
    }

    /// An export came to its end, or to the path @stopped, with @copied files.
    /// If something was lost, all that was named since keep() goes to a list,
    /// which @write_list makes of its text; it gives the list's name.
    pub fn ended(
        &mut self,
        copied: u64,
        rescue: bool,
        stopped: Option<String>,
        write_list: impl FnOnce(&str) -> Result<String>,
    ) {
        let kept = self.kept.take().unwrap_or_default();
        let list = (kept.lost.all != 0).then(|| {
            let stop = stopped.as_ref().map(|path| {
                format!("The export stopped at {path}: what comes after it is not listed.")
            });
            write_list(&kept.text(stop.as_deref())).map_err(|e| e.msg)
        });
        self.ending = Some(Ending {
            copied,
            unsupported: self.unsupported,
            damaged: self.unread - self.folders,
            parts: self.parts,
            folders: self.folders,
            unwritten: self.unwritten,
            list,
            stopped: stopped.map(shorten),
            rescue,
        });
    }

    /// Whether something of the image could not be read.
    pub fn any_unread(&self) -> bool {
        self.unread != 0
    }

    /// What reading @path gave; an entry the image does not give is noted, for
    /// the command to go on with the next one. Any other error ends it.
    pub fn past_unread(&mut self, path: &str, r: Result<()>, folder: bool) -> Result<()> {
        match r {
            Err(e) if e.class == Class::Read => {
                self.folders += u64::from(folder);
                match self.kept {
                    Some(_) => self.unread(path, format_args!("unreadable: {e}")),
                    None => self.unread(path, e),
                }
                Ok(())
            }
            r => r,
        }
    }

    /// The end of a command that came to @done on an image with @damage, or
    /// whose newest changes were left out (@torn). All there is to say is said,
    /// but for the last, which is its error; its class is that of @done, else
    /// of what was not written, else of what was not read.
    pub fn end(&mut self, done: Result<()>, damage: Option<Damage>, torn: bool) -> Result<()> {
        if damage.is_none() && torn {
            self.say(TORN);
        }
        let class = match &done {
            Err(e) => Some(e.class),
            Ok(()) if self.unwritten != 0 => Some(Class::HostIo),
            Ok(()) if self.any_unread() || damage.is_some() => Some(Class::Read),
            Ok(()) => None,
        };
        let known = damage.as_ref().is_some_and(Damage::of_the_image);
        let damage = damage.map(|d| d.to_string());
        let mut words = Vec::new();
        if let Some(ending) = self.ending.take() {
            words.extend(damage);
            let why = done.err().map_or(String::new(), |e| e.msg);
            words.push(ending.text(known, &why));
        } else {
            if self.any_unread() {
                words.push(format!(
                    "not read, in all: {}. What is in an unreadable directory is not counted.",
                    self.unread
                ));
            }
            words.extend(damage);
            words.extend(done.err().map(|e| e.msg));
        }
        let last = match class {
            Some(_) => words.pop(),
            None => None,
        };
        for w in words {
            self.say(w);
        }
        class.map_or(Ok(()), |c| Err(Error::new(c, last.unwrap_or_default())))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn end(done: Result<()>, damage: bool, unread: bool) -> (Result<()>, String) {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        if unread {
            report.unread("/f", "EIO");
        }
        let r = report.end(
            done,
            damage.then(|| Damage::of_btrees(&["snapshots"])),
            false,
        );
        (r, String::from_utf8_lossy(&err).into_owned())
    }

    #[test]
    fn a_damaged_image_never_ends_well() {
        assert_eq!(end(Ok(()), false, false), (Ok(()), String::new()));
        let (r, said) = end(Ok(()), true, false);
        let e = r.unwrap_err();
        assert_eq!(e.class, Class::Read);
        assert!(e.msg.ends_with("(Damaged: btrees: snapshots)"), "{}", e.msg);
        assert!(said.is_empty(), "run() says the error");

        let missing = || Error::new(Class::NotFound, "/a: no such file or directory");
        let (r, said) = end(Err(missing()), true, false);
        assert_eq!(r, Err(missing()));
        assert!(said.starts_with("bcw: the image is damaged"));
    }

    /// An export's list, and all it said, that met what @met notes.
    fn listed(met: impl FnOnce(&mut Report<'_>)) -> (String, String) {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        report.keep();
        met(&mut report);
        let mut text = String::new();
        report.ended(3, false, None, |t| {
            text = t.into();
            Ok("list".into())
        });
        report.end(Ok(()), None, false).unwrap_err();
        (text, String::from_utf8(err).unwrap())
    }

    #[test]
    fn r3_an_export_s_own_words_come_last_whichever_code_wins() {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        report.keep();
        report.unwritten("/f", "refused");
        report.ended(3, false, None, |_| Ok("list".into()));
        let e = report
            .end(Ok(()), Some(Damage::of_btrees(&["inodes"])), false)
            .unwrap_err();
        assert_eq!(e.class, Class::HostIo);
        assert_eq!(
            e.msg,
            "Export finished, but the image is damaged.\n  3 files copied\n  \
             1 problem with writing to the target (list: list)\nSome files may be damaged."
        );
        let said = String::from_utf8(err).unwrap();
        assert!(said.ends_with("(Damaged: btrees: inodes)\n"));
    }

    #[test]
    fn a_list_past_its_size_says_where_it_ends() {
        let path = format!("/{}", "p".repeat(MAX_KEPT / 200));
        let (text, said) = listed(|report| (0..300).for_each(|_| report.unread(&path, "EIO")));
        let listed = text.lines().count() - 1;
        assert!((190..200).contains(&listed), "{listed}");
        assert!(text.len() <= MAX_KEPT + 100);
        let last = format!(
            "... and {0} more ({0} not read or not written, 0 not supported): \
             this list ends at 16777216 bytes",
            300 - listed
        );
        assert_eq!(text.lines().last(), Some(last.as_str()));
        assert!(said.len() < 150 * 1200, "{}", said.len());
    }

    #[test]
    fn what_is_not_supported_takes_no_place_in_the_list_from_what_was_lost() {
        let path = |of: &str| format!("/{of}{}", "p".repeat(MAX_KEPT / 200));
        let (text, _) = listed(|report| {
            for _ in 0..300 {
                report.unsupported(&path("link"), "a symlink");
            }
            for _ in 0..50 {
                report.unread(&path("lost"), "EIO");
                report.unwritten(&path("lost"), "refused");
            }
            report.unsupported("/short", "a symlink");
        });
        let kinds: Vec<_> = text
            .lines()
            .map(|l| l.split(": ").next().unwrap())
            .collect();
        let lost = ["not read", "not written"].repeat(50);
        assert_eq!(kinds[..100], lost);
        let links = kinds.len() - 101;
        assert!((90..100).contains(&links), "{links}");
        assert!(
            kinds[100..100 + links]
                .iter()
                .all(|k| *k == "not supported")
        );
        assert!(text.len() <= MAX_KEPT + 200);
        let last = format!(
            "... and {0} more (0 not read or not written, {0} not supported): \
             this list ends at 16777216 bytes",
            301 - links
        );
        assert_eq!(text.lines().last(), Some(last.as_str()));
    }

    #[test]
    fn what_was_not_read_is_counted_before_the_damage_is_said() {
        let (r, said) = end(Ok(()), true, true);
        assert!(r.unwrap_err().msg.starts_with("the image is damaged"));
        assert!(said.starts_with("bcw: not read: /f: EIO\nbcw: not read, in all: 1."));
        assert_eq!(said.lines().count(), 2);
    }

    #[test]
    fn changes_left_out_as_after_a_power_cut_are_a_note() {
        for (damage, torn, noted) in [
            (false, true, true),
            (false, false, false),
            (true, true, false),
        ] {
            let mut err = Vec::new();
            let damage = damage.then(|| Damage::of_btrees(&["inodes"]));
            let good = damage.is_none();
            let r = Report::new(&mut err).end(Ok(()), damage, torn);
            assert_eq!(r.is_ok(), good);
            let said = String::from_utf8(err).unwrap();
            assert_eq!(said.starts_with("bcw: note: the last changes"), noted);
            assert_eq!(said.lines().count(), usize::from(noted), "{said}");
        }
    }

    #[test]
    fn only_what_the_image_does_not_give_is_gone_past() {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        let full = || Err(Error::new(Class::HostIo, "standard output: full"));
        assert_eq!(report.past_unread("/f", full(), false), full());
        assert_eq!(report.end(Ok(()), None, false), Ok(()));
        assert!(err.is_empty());
    }
}
