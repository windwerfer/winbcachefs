// SPDX-License-Identifier: GPL-2.0
//! What a command could not give: each entry named on stderr as it is met,
//! all of them counted at the end, and which error the command ends with.

use crate::damage::Damage;
use bcw_core::error::{Class, Error, Result};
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

pub struct Report<'a> {
    err: &'a mut dyn Write,
    unread: u64,
    unwritten: u64,
}

impl<'a> Report<'a> {
    pub fn new(err: &'a mut dyn Write) -> Self {
        Report {
            err,
            unread: 0,
            unwritten: 0,
        }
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

    fn name(&mut self, what: &str, nth: u64, path: &str, why: impl Display) {
        if nth <= MAX_NAMED {
            self.say(format_args!("{what}: {path}: {why}"));
        } else if nth == MAX_NAMED + 1 {
            self.say(format_args!("{what}: more, only counted from here on"));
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
                self.unread(path, e);
                Ok(())
            }
            r => r,
        }
    }

    /// The end of a command that came to @done on an image with @damage, or
    /// whose newest changes were left out (@torn). All there is to say is said,
    /// but for the last, which is its error.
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
        if let Some(damage) = damage {
            errors.push(Error::new(Class::Read, damage.to_string()));
        }
        if self.unwritten != 0 {
            errors.push(Error::new(
                Class::HostIo,
                format!("not written, or not whole, in all: {}.", self.unwritten),
            ));
        }
        errors.extend(done.err());
        let last = errors.pop();
        for e in errors {
            self.say(e);
        }
        last.map_or(Ok(()), Err)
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
