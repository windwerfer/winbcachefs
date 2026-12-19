// SPDX-License-Identifier: GPL-2.0
//! The ops file: one operation per line, words split by blanks, `#` starting
//! a comment line. Paths are absolute and `/`-separated; a byte outside
//! `!`..=`~`, and a backslash, is written `\xHH` (and `\\` is a backslash), as
//! scripts/corpus/trees.py's esc() writes manifest names.

use std::fmt;

/// An absolute path: its names, none of them empty, `.` or `..`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ImgPath(pub Vec<Vec<u8>>);

impl ImgPath {
    /// The directory @self is in and its own name; None for `/`.
    pub fn split_last(&self) -> Option<(ImgPath, &[u8])> {
        let (last, dir) = self.0.split_last()?;
        Some((ImgPath(dir.to_vec()), last))
    }
}

impl fmt::Display for ImgPath {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.0.is_empty() {
            return f.write_str("/");
        }
        for name in &self.0 {
            write!(f, "/{}", name.escape_ascii())?;
        }
        Ok(())
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Op {
    /// A new, empty subvolume at the path.
    Subvol(ImgPath),
    /// A snapshot of the subvolume whose root is @src, at @dst; read-only if @ro.
    Snapshot {
        src: ImgPath,
        dst: ImgPath,
        ro: bool,
    },
    Mkdir(ImgPath),
    /// An empty regular file of permissions @mode, its atime, mtime and ctime
    /// @mtime_ns nanoseconds after the epoch.
    Touch {
        path: ImgPath,
        mode: u16,
        mtime_ns: i64,
    },
    /// @from renamed to @to, replacing what is there; same directory or not,
    /// within one subvolume.
    Rename {
        from: ImgPath,
        to: ImgPath,
    },
    /// A file, or an empty directory, unlinked.
    Unlink(ImgPath),
}

#[derive(Debug, PartialEq, Eq)]
pub struct ParseError {
    pub line: usize,
    pub msg: String,
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "line {}: {}", self.line, self.msg)
    }
}

/// @s with its `\xHH` and `\\` escapes undone.
pub fn unescape(s: &str) -> Result<Vec<u8>, String> {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while let Some(&c) = b.get(i) {
        if c != b'\\' {
            out.push(c);
            i += 1;
            continue;
        }
        match b.get(i + 1) {
            Some(b'\\') => {
                out.push(b'\\');
                i += 2;
            }
            Some(b'x') => {
                let hex = b
                    .get(i + 2..i + 4)
                    .and_then(|h| std::str::from_utf8(h).ok())
                    .and_then(|h| u8::from_str_radix(h, 16).ok())
                    .ok_or_else(|| format!("{s}: a \\x not followed by two hex digits"))?;
                out.push(hex);
                i += 4;
            }
            _ => return Err(format!("{s}: an unknown escape")),
        }
    }
    Ok(out)
}

pub fn parse_path(s: &str) -> Result<ImgPath, String> {
    let rest = s
        .strip_prefix('/')
        .ok_or_else(|| format!("{s}: not an absolute path"))?;
    if rest.is_empty() {
        return Ok(ImgPath(Vec::new()));
    }
    let mut names = Vec::new();
    for part in rest.split('/') {
        let name = unescape(part)?;
        if name.is_empty() || name == b"." || name == b".." || name.contains(&b'/') {
            return Err(format!("{s}: an empty, `.`, `..` or `/` name"));
        }
        if name.contains(&0) {
            return Err(format!("{s}: a NUL byte in a name"));
        }
        names.push(name);
    }
    Ok(ImgPath(names))
}

fn parse_mode(s: &str) -> Result<u16, String> {
    u16::from_str_radix(s, 8)
        .ok()
        .filter(|m| *m <= 0o7777)
        .ok_or_else(|| format!("{s}: not permissions in octal (0..=7777)"))
}

fn parse_op(words: &[&str]) -> Result<Op, String> {
    let path = |i: usize| -> Result<ImgPath, String> {
        let p = parse_path(words.get(i).copied().unwrap_or_default())?;
        if p.0.is_empty() {
            return Err("`/` cannot be made, renamed or removed".into());
        }
        Ok(p)
    };
    let arity = |n: usize| -> Result<(), String> {
        if words.len() == n {
            Ok(())
        } else {
            Err(format!(
                "`{}` takes {} argument(s)",
                words.first().copied().unwrap_or_default(),
                n - 1
            ))
        }
    };
    match words.first().copied().unwrap_or_default() {
        "subvol" => arity(2).and_then(|()| Ok(Op::Subvol(path(1)?))),
        "mkdir" => arity(2).and_then(|()| Ok(Op::Mkdir(path(1)?))),
        "unlink" => arity(2).and_then(|()| Ok(Op::Unlink(path(1)?))),
        "rename" => arity(3).and_then(|()| {
            Ok(Op::Rename {
                from: path(1)?,
                to: path(2)?,
            })
        }),
        "touch" => {
            arity(4)?;
            let mtime = words.get(3).copied().unwrap_or_default();
            Ok(Op::Touch {
                path: path(1)?,
                mode: parse_mode(words.get(2).copied().unwrap_or_default())?,
                mtime_ns: mtime
                    .parse()
                    .map_err(|_| format!("{mtime}: not a time in nanoseconds"))?,
            })
        }
        "snapshot" => {
            let ro = match words.get(3).copied() {
                None => false,
                Some("ro") if words.len() == 4 => true,
                _ => return Err("`snapshot` takes SRC DST [ro]".into()),
            };
            let src = parse_path(words.get(1).copied().unwrap_or_default())?;
            Ok(Op::Snapshot {
                src,
                dst: path(2)?,
                ro,
            })
        }
        other => Err(format!("{other}: an unknown operation")),
    }
}

/// The ops in @text, in order.
pub fn parse(text: &str) -> Result<Vec<Op>, ParseError> {
    let mut ops = Vec::new();
    for (i, line) in text.lines().enumerate() {
        let words: Vec<&str> = line.split_ascii_whitespace().collect();
        if words.first().is_none_or(|w| w.starts_with('#')) {
            continue;
        }
        let op = parse_op(&words).map_err(|msg| ParseError { line: i + 1, msg })?;
        ops.push(op);
    }
    Ok(ops)
}

#[cfg(test)]
mod tests {
    #![allow(clippy::unwrap_used)]
    use super::*;

    fn p(names: &[&[u8]]) -> ImgPath {
        ImgPath(names.iter().map(|n| n.to_vec()).collect())
    }

    #[test]
    fn unescape_undoes_trees_esc() {
        assert_eq!(unescape("a\\x20b\\\\c\\xff").unwrap(), b"a b\\c\xff");
        assert!(unescape("a\\x2").is_err());
        assert!(unescape("a\\xzz").is_err());
        assert!(unescape("a\\n").is_err());
        assert!(unescape("a\\").is_err());
    }

    #[test]
    fn paths_are_absolute_with_plain_names() {
        assert_eq!(parse_path("/").unwrap(), p(&[]));
        assert_eq!(
            parse_path("/a/b\\x2fc").unwrap_err(),
            "/a/b\\x2fc: an empty, `.`, `..` or `/` name"
        );
        assert_eq!(parse_path("/a/b").unwrap(), p(&[b"a", b"b"]));
        for bad in ["a", "", "/a//b", "/a/", "/./a", "/a/..", "/a\\x00"] {
            assert!(parse_path(bad).is_err(), "{bad}");
        }
        assert_eq!(p(&[b"a", b"b c"]).to_string(), "/a/b c");
        assert_eq!(p(&[]).to_string(), "/");
    }

    #[test]
    fn every_op_parses() {
        let text = "# a comment\n\n\
            subvol /vol\n\
            snapshot / /snaps/s1 ro\n\
            snapshot /vol /vol/x/s\n\
            mkdir /vol/x\n\
            touch /vol/x/e 0644 1700000000123456789\n\
            rename /.stage/a.v2 /base/a\n\
            unlink /base/b\n";
        let ops = parse(text).unwrap();
        assert_eq!(
            ops,
            vec![
                Op::Subvol(p(&[b"vol"])),
                Op::Snapshot {
                    src: p(&[]),
                    dst: p(&[b"snaps", b"s1"]),
                    ro: true
                },
                Op::Snapshot {
                    src: p(&[b"vol"]),
                    dst: p(&[b"vol", b"x", b"s"]),
                    ro: false
                },
                Op::Mkdir(p(&[b"vol", b"x"])),
                Op::Touch {
                    path: p(&[b"vol", b"x", b"e"]),
                    mode: 0o644,
                    mtime_ns: 1_700_000_000_123_456_789
                },
                Op::Rename {
                    from: p(&[b".stage", b"a.v2"]),
                    to: p(&[b"base", b"a"])
                },
                Op::Unlink(p(&[b"base", b"b"])),
            ]
        );
    }

    #[test]
    fn bad_lines_name_their_line() {
        for (text, line) in [
            ("frob /a", 1),
            ("mkdir /a\nmkdir", 2),
            ("mkdir /a /b", 1),
            ("unlink /", 1),
            ("snapshot / /s rw", 1),
            ("snapshot / /s ro x", 1),
            ("snapshot / /", 1),
            ("touch /f 0644", 1),
            ("touch /f 0999 0", 1),
            ("touch /f 17777 0", 1),
            ("touch /f 0644 soon", 1),
            ("rename /a", 1),
        ] {
            assert_eq!(parse(text).unwrap_err().line, line, "{text}");
        }
    }

    #[test]
    fn split_last_gives_the_directory() {
        let ab = p(&[b"a", b"b"]);
        let (dir, name) = ab.split_last().unwrap();
        assert_eq!((dir, name), (p(&[b"a"]), &b"b"[..]));
        assert!(p(&[]).split_last().is_none());
    }
}
