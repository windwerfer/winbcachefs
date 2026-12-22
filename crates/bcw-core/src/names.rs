// SPDX-License-Identifier: GPL-2.0
//! bcachefs names are bytes. Shown to a user they are escaped losslessly:
//! printable UTF-8 as itself, `\` as `\\`, and every other byte (invalid
//! UTF-8, control characters, whitespace other than a space) as `\xHH`.
//! `unescape` reverses it, so a name `list` prints can be passed back to
//! `cat`.

use std::path::Path;

/// The lossless, printable form of @name.
pub fn escape(name: &[u8]) -> String {
    let mut out = String::with_capacity(name.len());
    for chunk in name.utf8_chunks() {
        for c in chunk.valid().chars() {
            if c == '\\' {
                out.push_str("\\\\");
            } else if c.is_control() || (c.is_whitespace() && c != ' ') {
                let mut buf = [0u8; 4];
                for b in c.encode_utf8(&mut buf).bytes() {
                    out.push_str(&format!("\\x{b:02x}"));
                }
            } else {
                out.push(c);
            }
        }
        for b in chunk.invalid() {
            out.push_str(&format!("\\x{b:02x}"));
        }
    }
    out
}

/// @path of the host as escape() shows a name, a file name the image chose may
/// be in it. On Windows `\` separates names and is in none: it stays as it is.
pub fn escape_host(path: &Path) -> String {
    let bytes = path.as_os_str().as_encoded_bytes();
    if cfg!(windows) {
        let names: Vec<_> = bytes.split(|&b| b == b'\\').map(escape).collect();
        names.join("\\")
    } else {
        escape(bytes)
    }
}

/// The most characters shorten() leaves of a path, besides the note.
const MAX_SHOWN: usize = 1024;

/// @path, escaped, for a message: one of a hostile image can have megabytes,
/// so the middle of a long one is left out.
pub fn shorten(path: String) -> String {
    let chars = path.chars().count();
    if chars <= MAX_SHOWN {
        return path;
    }
    let at = |n: usize| path.char_indices().nth(n).map_or(path.len(), |(i, _)| i);
    let left_out = chars - MAX_SHOWN;
    format!(
        "{}[... {left_out} characters ...]{}",
        &path[..at(MAX_SHOWN / 2)],
        &path[at(MAX_SHOWN / 2 + left_out)..]
    )
}

/// The bytes @s names, as escape() wrote them.
pub fn unescape(s: &str) -> Result<Vec<u8>, String> {
    let mut out = Vec::with_capacity(s.len());
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i] != b'\\' {
            out.push(b[i]);
            i += 1;
            continue;
        }
        match b.get(i + 1) {
            Some(b'\\') => {
                out.push(b'\\');
                i += 2;
            }
            Some(b'x') => {
                let hex = s
                    .get(i + 2..i + 4)
                    .ok_or_else(|| format!("`\\x` needs two hex digits in {s:?}"))?;
                let v = u8::from_str_radix(hex, 16)
                    .map_err(|_| format!("`\\x{hex}` is not a hex byte in {s:?}"))?;
                out.push(v);
                i += 4;
            }
            _ => {
                return Err(format!(
                    "a lone `\\` in {s:?}: write `\\\\` for a backslash"
                ));
            }
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn printable_names_are_themselves() {
        assert_eq!(escape(b"hello world.txt"), "hello world.txt");
        assert_eq!(escape("café ☕".as_bytes()), "café ☕");
    }

    #[test]
    fn everything_else_is_escaped() {
        assert_eq!(escape(b"a\\b"), "a\\\\b");
        assert_eq!(escape(b"tab\there\n"), "tab\\x09here\\x0a");
        assert_eq!(escape(b"bad\xff\xfeutf8"), "bad\\xff\\xfeutf8");
        assert_eq!(escape(b"\x7f"), "\\x7f");
        // a C1 control character, valid UTF-8 but not printable
        assert_eq!(escape("x\u{85}".as_bytes()), "x\\xc2\\x85");
    }

    #[test]
    fn a_host_path_holds_no_control_characters() {
        let sep = std::path::MAIN_SEPARATOR;
        let path: std::path::PathBuf = ["out", "a\u{9b}31m\u{7f}\u{e9}"].iter().collect();
        assert_eq!(
            escape_host(&path),
            format!("out{sep}a\\xc2\\x9b31m\\x7f\u{e9}")
        );
    }

    #[test]
    fn a_long_path_loses_its_middle() {
        let whole = "\u{e9}".repeat(1024);
        assert_eq!(shorten(whole.clone()), whole);
        let long = format!("/{}{}z", "a".repeat(511), "\u{e9}".repeat(100_000));
        let short = shorten(long);
        assert_eq!(
            short,
            format!(
                "/{}[... 99489 characters ...]{}z",
                "a".repeat(511),
                "\u{e9}".repeat(511)
            )
        );
    }

    #[test]
    fn round_trips() {
        let names: [&[u8]; 6] = [
            b"plain",
            b"back\\slash",
            b"\xff\x00\x01",
            "ünï cødé".as_bytes(),
            b"x\\xff literal",
            b"",
        ];
        for n in names {
            assert_eq!(unescape(&escape(n)).as_deref(), Ok(n), "{n:?}");
        }
        for b in 0..=255u8 {
            assert_eq!(unescape(&escape(&[b])), Ok(vec![b]));
        }
    }

    #[test]
    fn unescape_rejects_bad_escapes() {
        assert!(unescape("a\\").is_err());
        assert!(unescape("a\\q").is_err());
        assert!(unescape("a\\x4").is_err());
        assert!(unescape("a\\xzz").is_err());
        assert_eq!(unescape("a\\x41"), Ok(b"aA".to_vec()));
    }
}
