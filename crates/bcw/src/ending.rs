// SPDX-License-Identifier: GPL-2.0
//! The last words of an export: short, with numbers instead of names. Each
//! entry was named when it was met, and is in the list.

/// What an export came to.
#[derive(Default)]
pub struct Ending {
    pub copied: u64,
    /// Symlinks and special files.
    pub unsupported: u64,
    /// Files that the image does not give, or not whole.
    pub damaged: u64,
    /// Those of them of which a part was kept.
    pub parts: u64,
    /// Directories that could not be read to their end.
    pub folders: u64,
    /// What the target did not take, or not as it should.
    pub unwritten: u64,
    /// The name of the list of all that is not there, or why there is none.
    pub list: Option<Result<String, String>>,
    /// Where it stopped early.
    pub stopped: Option<String>,
    pub rescue: bool,
}

/// @n of something: @one, or @many.
fn count(n: u64, one: &str, many: &str) -> String {
    format!("{n} {}", if n == 1 { one } else { many })
}

impl Ending {
    fn any_lost(&self) -> bool {
        self.damaged + self.folders + self.unwritten != 0
    }

    /// It in words, of an image that is known to be @damaged or not. @why is
    /// what stopped it.
    pub fn text(&self, damaged: bool, why: &str) -> String {
        let copied = count(self.copied, "file copied", "files copied");
        let mut text = match &self.stopped {
            Some(path) => {
                format!("Export stopped at {path}: {why}. What comes after it was not copied.")
            }
            None if damaged => "Export finished, but the image is damaged.".into(),
            None if self.any_lost() => "Export finished with errors.".into(),
            None => format!("Export finished. {copied}."),
        };
        let whole = self.stopped.is_none() && !damaged && !self.any_lost();
        if !whole && self.copied != 0 {
            text += &format!("\n  {copied}");
        }
        self.lost(&mut text);
        if self.unsupported != 0 {
            text += "\n  ";
            text += &count(
                self.unsupported,
                "symlink or special file left out: not supported yet",
                "symlinks or special files left out: not supported yet",
            );
        }
        if damaged {
            text += match self.damaged {
                0 => "\nSome files may be damaged.",
                _ => "\nOther files may be damaged too.",
            };
        }
        let skipped = self.damaged - self.parts;
        if skipped != 0 && !self.rescue {
            let files = if skipped == 1 { "file" } else { "files" };
            text += &format!(
                "\nTo save what can be read of the skipped {files}, run it again with --rescue."
            );
        }
        text
    }

    /// A line for each kind of what is not there, or not whole; the list with
    /// the first of them.
    fn lost(&self, text: &mut String) {
        let mut list = match &self.list {
            Some(Ok(name)) => format!(" (list: {name})"),
            Some(Err(why)) => format!(" (the list of them could not be written: {why})"),
            None => String::new(),
        };
        for (n, one, many) in [
            (
                self.parts,
                "damaged file saved in part, as NAME.incomplete",
                "damaged files saved in part, as NAME.incomplete",
            ),
            (
                self.damaged - self.parts,
                "damaged file skipped",
                "damaged files skipped",
            ),
            (
                self.folders,
                "damaged folder: what is missing in it is not known",
                "damaged folders: what is missing in them is not known",
            ),
            (
                self.unwritten,
                "problem with writing to the target",
                "problems with writing to the target",
            ),
        ] {
            if n != 0 {
                *text += &format!("\n  {}{}", count(n, one, many), std::mem::take(&mut list));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn listed() -> Option<Result<String, String>> {
        Some(Ok("bcw-skipped.txt".into()))
    }

    #[test]
    fn r1_r3_a_damaged_image_ends_with_numbers_and_what_to_do() {
        let end = Ending {
            copied: 1195,
            damaged: 5,
            list: listed(),
            ..Ending::default()
        };
        assert_eq!(
            end.text(true, ""),
            "Export finished, but the image is damaged.\n  \
             1195 files copied\n  \
             5 damaged files skipped (list: bcw-skipped.txt)\n\
             Other files may be damaged too.\n\
             To save what can be read of the skipped files, run it again with --rescue."
        );
        let one = Ending {
            copied: 1,
            damaged: 1,
            ..end
        };
        assert_eq!(
            one.text(false, ""),
            "Export finished with errors.\n  \
             1 file copied\n  \
             1 damaged file skipped (list: bcw-skipped.txt)\n\
             To save what can be read of the skipped file, run it again with --rescue."
        );
    }

    #[test]
    fn r4_a_rescue_tells_the_parts_from_what_is_lost() {
        let end = Ending {
            damaged: 7,
            parts: 5,
            list: listed(),
            rescue: true,
            ..Ending::default()
        };
        assert_eq!(
            end.text(true, ""),
            "Export finished, but the image is damaged.\n  \
             5 damaged files saved in part, as NAME.incomplete (list: bcw-skipped.txt)\n  \
             2 damaged files skipped\n\
             Other files may be damaged too."
        );
    }

    #[test]
    fn r1_damage_is_said_though_no_file_shows_it() {
        let end = Ending {
            copied: 2,
            ..Ending::default()
        };
        assert_eq!(
            end.text(true, ""),
            "Export finished, but the image is damaged.\n  2 files copied\n\
             Some files may be damaged."
        );
    }

    #[test]
    fn an_intact_image_ends_with_one_line() {
        let mut end = Ending {
            copied: 1200,
            ..Ending::default()
        };
        assert_eq!(end.text(false, ""), "Export finished. 1200 files copied.");
        end.unsupported = 1;
        assert_eq!(
            end.text(false, ""),
            "Export finished. 1200 files copied.\n  \
             1 symlink or special file left out: not supported yet"
        );
    }

    #[test]
    fn an_export_that_stopped_says_where_first() {
        let end = Ending {
            copied: 3,
            folders: 1,
            unwritten: 2,
            list: Some(Err("full".into())),
            stopped: Some("/c".into()),
            ..Ending::default()
        };
        assert_eq!(
            end.text(false, "out/c: no space"),
            "Export stopped at /c: out/c: no space. What comes after it was not copied.\n  \
             3 files copied\n  \
             1 damaged folder: what is missing in it is not known (the list of them could not be \
             written: full)\n  \
             2 problems with writing to the target"
        );
    }
}
