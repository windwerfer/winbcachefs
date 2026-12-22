// SPDX-License-Identifier: GPL-2.0
//! What a command could not give: each entry named on stderr as it is met,
//! all of them counted at the end, and which error the command ends with.

use crate::damage::Damage;
use crate::walk::host_shown;
use bcw_core::error::{Class, Error, Result};
use bcw_core::names::shorten;
use std::fmt::Display;
use std::io::Write;
use std::path::PathBuf;

/// The most lines that name an entry, of each kind: a hostile image can hold
/// any number of unreadable ones. The engine's own log is not counted: `fs/`
/// writes a line or more for each.
const MAX_NAMED: u64 = 100;

/// A power cut leaves the last write to the journal half done, and leaving it
/// out is right; a damaged one looks the same, so it is said and no error.
const TORN: &str = "note: the last changes before a crash or power cut were incomplete and are \
                    left out; this is the state just before them.";

/// The most bytes kept of what an export did not copy, for its summary: a
/// hostile image can have any number of long paths.
const MAX_KEPT: usize = 16 << 20;

pub struct Report<'a> {
    err: &'a mut dyn Write,
    unread: u64,
    unwritten: u64,
    skipped: u64,
    /// What is named, for a command that ends with a summary.
    kept: Option<Kept>,
}

#[derive(Default)]
struct Kept {
    entries: Vec<Named>,
    bytes: usize,
    /// All there were, also those past MAX_KEPT.
    all: usize,
}

/// An entry of the image, and what became of it.
struct Named {
    what: &'static str,
    path: String,
    why: String,
}

impl Kept {
    fn add(&mut self, named: Named) {
        self.all += 1;
        let bytes = self.bytes + size_of::<Named>() + named.path.len() + named.why.len();
        // once one is left out all after it are: the list says where it ends
        if bytes <= MAX_KEPT && self.entries.len() + 1 == self.all {
            self.bytes = bytes;
            self.entries.push(named);
        }
    }

    /// The whole list, a line each.
    fn text(&self) -> String {
        let lines = self.entries.iter();
        let mut text: String = lines.map(|e| format!("{}: {}\n", e.path, e.why)).collect();
        let more = self.all - self.entries.len();
        if more != 0 {
            text += &format!("... and {more} more: this list ends at {MAX_KEPT} bytes\n");
        }
        text
    }
}

impl<'a> Report<'a> {
    pub fn new(err: &'a mut dyn Write) -> Self {
        Report {
            err,
            unread: 0,
            unwritten: 0,
            skipped: 0,
            kept: None,
        }
    }

    /// Keep what is named from here on for summary().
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
        self.name("not read", self.unread, path, why);
    }

    /// @path of the image was not written to the host, or not whole.
    pub fn unwritten(&mut self, path: &str, why: impl Display) {
        self.unwritten += 1;
        self.name("not written", self.unwritten, path, why);
    }

    /// @path of the image is of a kind that is not exported: no error.
    pub fn skipped(&mut self, path: &str, why: impl Display) {
        self.skipped += 1;
        self.name("skipped", self.skipped, path, why);
    }

    fn name(&mut self, what: &'static str, nth: u64, path: &str, why: impl Display) {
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
            kept.add(named);
        }
    }

    fn say_named(&mut self, e: &Named) {
        let path = shorten(e.path.clone());
        self.say(format_args!("{}: {path}: {}", e.what, e.why));
    }

    /// All that was named since keep(), once more in one place: nobody reads
    /// the whole output of a long export. If it is more than MAX_NAMED, all of
    /// it goes to a file, which @write_list makes of its text.
    pub fn summary(&mut self, write_list: impl FnOnce(&str) -> Result<PathBuf>) {
        let Some(kept) = self.kept.take().filter(|k| k.all != 0) else {
            return;
        };
        self.say(format_args!(
            "summary: not copied, or not completely: {}",
            kept.all
        ));
        for e in kept.entries.iter().take(MAX_NAMED as usize) {
            self.say_named(e);
        }
        if kept.all <= MAX_NAMED as usize {
            return;
        }
        let named = kept.entries.len().min(MAX_NAMED as usize);
        self.say(format_args!("... and {} more", kept.all - named));
        match write_list(&kept.text()) {
            Ok(file) if kept.entries.len() < kept.all => self.say(format_args!(
                "the first {} of them are listed in {}",
                kept.entries.len(),
                host_shown(&file)
            )),
            Ok(file) => self.say(format_args!("all are listed in {}", host_shown(&file))),
            Err(why) => self.say(format_args!("the list of all could not be written: {why}")),
        }
    }

    /// Whether something of the image could not be read.
    pub fn any_unread(&self) -> bool {
        self.unread != 0
    }

    /// What reading @path gave; an entry the image does not give is noted, for
    /// the command to go on with the next one. Any other error ends it.
    pub fn past_unread(&mut self, path: &str, r: Result<()>) -> Result<()> {
        match r {
            Err(e) if e.class == Class::Read => {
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
        let mut errors = Vec::new();
        if self.any_unread() {
            errors.push(Error::new(
                Class::Read,
                format!(
                    "not read, in all: {}. What is in an unreadable directory is not counted.",
                    self.unread
                ),
            ));
        }
        if self.unwritten != 0 {
            errors.push(Error::new(
                Class::HostIo,
                format!("not written, or not whole, in all: {}.", self.unwritten),
            ));
        }
        if let Some(damage) = damage {
            errors.push(Error::new(Class::Read, damage.to_string()));
        }
        let class = match &done {
            Err(e) => e.class,
            Ok(()) if self.unwritten != 0 => Class::HostIo,
            Ok(()) => Class::Read,
        };
        errors.extend(done.err());
        let last = errors.pop();
        for e in errors {
            self.say(e);
        }
        last.map_or(Ok(()), |e| Err(Error::new(class, e.msg)))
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

    #[test]
    fn the_damage_is_said_last_whichever_code_wins() {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        report.unwritten("/f", "refused");
        let e = report
            .end(Ok(()), Some(Damage::of_btrees(&["inodes"])), false)
            .unwrap_err();
        assert_eq!(e.class, Class::HostIo);
        assert!(e.msg.starts_with("the image is damaged"));
        let said = String::from_utf8(err).unwrap();
        assert!(said.ends_with("bcw: not written, or not whole, in all: 1.\n"));
    }

    #[test]
    fn a_list_past_its_size_says_where_it_ends() {
        let mut err = Vec::new();
        let mut report = Report::new(&mut err);
        report.keep();
        let path = format!("/{}", "p".repeat(MAX_KEPT / 200));
        for _ in 0..300 {
            report.unread(&path, "EIO");
        }
        let mut text = String::new();
        report.summary(|t| {
            text = t.into();
            Ok("list".into())
        });
        let listed = text.lines().count() - 1;
        assert!((190..200).contains(&listed), "{listed}");
        assert!(text.len() <= MAX_KEPT + 100);
        let last = format!(
            "... and {} more: this list ends at 16777216 bytes",
            300 - listed
        );
        assert_eq!(text.lines().last(), Some(last.as_str()));
        let said = String::from_utf8(err).unwrap();
        let last = format!("bcw: the first {listed} of them are listed in list\n");
        assert!(said.ends_with(&last));
        assert!(said.len() < 250 * 1200, "{}", said.len());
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
        assert_eq!(report.past_unread("/f", full()), full());
        assert_eq!(report.end(Ok(()), None, false), Ok(()));
        assert!(err.is_empty());
    }
}
