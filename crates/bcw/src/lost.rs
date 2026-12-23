// SPDX-License-Identifier: GPL-2.0
//! What there is against a file, in words and as a name for what is kept of it.

use crate::doubt::{Evidence, Verdict};
use bcw_core::error::Error;

/// What there is against a file.
#[derive(Default)]
pub struct Lost {
    /// How many bytes could not be read: zeroes in what is exported.
    pub unread: u64,
    /// The first reason for that.
    pub why: Option<Error>,
    /// Why the rest cannot be trusted. Where in it is not known.
    pub evidence: Evidence,
}

impl Lost {
    pub fn verdict(&self) -> Option<Verdict> {
        if self.why.is_some() || self.evidence.damage.is_some() {
            Some(Verdict::Damaged)
        } else {
            let index = self.evidence.index.as_ref();
            index.map(|_| Verdict::Unverified)
        }
    }

    pub fn any(&self) -> bool {
        self.verdict().is_some()
    }

    /// All reasons.
    pub fn reasons(&self) -> String {
        let index = self.evidence.index.iter();
        let mut why: Vec<_> = self.why.iter().map(Error::to_string).collect();
        why.extend(self.evidence.damage.iter().map(|d| d.why.clone()));
        why.extend(index.map(|i| format!("the index that leads to it is damaged ({i})")));
        why.join("; ")
    }

    /// The report's line for the file, of which nothing is kept.
    pub fn skipped(&self) -> String {
        match self.verdict() {
            Some(Verdict::Damaged) => format!("damaged: {}", self.reasons()),
            _ => self.reasons(),
        }
    }

    /// And if what could be read of its @size bytes is in @part, beside where the
    /// file would be.
    pub fn kept(&self, size: u64, part: &str) -> String {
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
pub fn saved_name(name: &str, verdict: Verdict, n: u32) -> String {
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

#[cfg(test)]
mod tests {
    use super::*;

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
}
