// SPDX-License-Identifier: GPL-2.0
//! The command line. A path inside an image is given as `list` prints it:
//! `/`-separated, with `\xHH` and `\\` escapes, so any byte name can be
//! named from a Windows command line.

use crate::error::{Class, Error, Result};
use crate::names::unescape;
use std::ffi::OsString;
use std::path::PathBuf;

pub const USAGE: &str = "\
usage: bcw <command> <image> [args]

Reads a bcachefs image file, read-only.

  bcw show-super <image>              the superblock
  bcw list [-R] <image> [path]        a directory's entries (-R: the whole tree below it)
  bcw cat <image> <path>              a file's contents, to stdout
  bcw export <image> <dir> [path]     the tree below path (default: all), into dir
  bcw version

An image on several files is given as a list, separated as in PATH (`;` on
Windows, `:` elsewhere). Paths inside the image are /-separated; write a byte as \\xHH and a backslash as \\\\.
Exit codes: 0 ok, 2 usage, 3 host I/O, 4 image refused, 5 not found, 6 read error,
7 a name Windows cannot hold (export).";

#[derive(Debug, PartialEq, Eq)]
pub enum Command {
    ShowSuper {
        image: PathBuf,
    },
    List {
        image: PathBuf,
        path: Vec<Vec<u8>>,
        recursive: bool,
    },
    Cat {
        image: PathBuf,
        path: Vec<Vec<u8>>,
    },
    Export {
        image: PathBuf,
        dir: PathBuf,
        path: Vec<Vec<u8>>,
    },
    Version,
    Help,
}

fn usage(msg: impl std::fmt::Display) -> Error {
    Error::new(Class::Usage, format!("{msg}\n{USAGE}"))
}

/// The components of @arg, a path inside the image.
pub fn image_path(arg: &OsString) -> Result<Vec<Vec<u8>>> {
    let s = arg
        .to_str()
        .ok_or_else(|| usage(format!("{arg:?} is not Unicode: escape its bytes as \\xHH")))?;
    let bytes = unescape(s).map_err(usage)?;
    let mut out = Vec::new();
    for c in bytes.split(|&b| b == b'/') {
        match c {
            b"" | b"." => {}
            b".." => return Err(usage("`..` is not supported in a path inside the image")),
            c => out.push(c.to_vec()),
        }
    }
    Ok(out)
}

/// The command @args (without the program name) asks for.
pub fn parse(args: &[OsString]) -> Result<Command> {
    let Some((cmd, rest)) = args.split_first() else {
        return Ok(Command::Help);
    };
    let cmd = cmd.to_str().unwrap_or("");
    let mut recursive = false;
    let rest: Vec<&OsString> = rest
        .iter()
        .filter(|a| {
            let r = cmd == "list" && (a.as_os_str() == "-R" || a.as_os_str() == "--recursive");
            recursive |= r;
            !r
        })
        .collect();
    if let Some(flag) = rest
        .iter()
        .find(|a| a.to_str().is_some_and(|s| s.starts_with('-')))
    {
        return Err(usage(format!("unknown option {flag:?}")));
    }
    let n = rest.len();
    let image = || PathBuf::from(rest[0]);
    let path = |i: usize| rest.get(i).map_or(Ok(Vec::new()), |a| image_path(a));
    match (cmd, n) {
        ("show-super", 1) => Ok(Command::ShowSuper { image: image() }),
        ("list", 1 | 2) => Ok(Command::List {
            image: image(),
            path: path(1)?,
            recursive,
        }),
        ("cat", 2) => Ok(Command::Cat {
            image: image(),
            path: path(1)?,
        }),
        ("export", 2 | 3) => Ok(Command::Export {
            image: image(),
            dir: PathBuf::from(rest[1]),
            path: path(2)?,
        }),
        ("version" | "--version", 0) => Ok(Command::Version),
        ("help" | "--help" | "-h", _) => Ok(Command::Help),
        ("show-super" | "list" | "cat" | "export" | "version", _) => {
            Err(usage(format!("wrong number of arguments for {cmd}")))
        }
        _ => Err(usage(format!("unknown command {cmd:?}"))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(a: &[&str]) -> Vec<OsString> {
        a.iter().map(OsString::from).collect()
    }

    fn parsed(a: &[&str]) -> Result<Command> {
        parse(&args(a))
    }

    #[test]
    fn commands() {
        assert_eq!(parsed(&[]), Ok(Command::Help));
        assert_eq!(parsed(&["--help"]), Ok(Command::Help));
        assert_eq!(parsed(&["version"]), Ok(Command::Version));
        assert_eq!(
            parsed(&["show-super", "a.img"]),
            Ok(Command::ShowSuper {
                image: "a.img".into()
            })
        );
        assert_eq!(
            parsed(&["list", "-R", "a.img", "/d/e"]),
            Ok(Command::List {
                image: "a.img".into(),
                path: vec![b"d".to_vec(), b"e".to_vec()],
                recursive: true
            })
        );
        assert_eq!(
            parsed(&["list", "a.img"]),
            Ok(Command::List {
                image: "a.img".into(),
                path: vec![],
                recursive: false
            })
        );
        assert_eq!(
            parsed(&["cat", "a.img", "x/\\xff\\\\y"]),
            Ok(Command::Cat {
                image: "a.img".into(),
                path: vec![b"x".to_vec(), b"\xff\\y".to_vec()]
            })
        );
        assert_eq!(
            parsed(&["export", "a.img", "out"]),
            Ok(Command::Export {
                image: "a.img".into(),
                dir: "out".into(),
                path: vec![]
            })
        );
    }

    #[test]
    fn mistakes_are_usage_errors() {
        for a in [
            &["nope"][..],
            &["cat", "a.img"],
            &["show-super"],
            &["list", "-x", "a.img"],
            &["cat", "-R", "a.img", "p"],
            &["cat", "a.img", "a/../b"],
            &["cat", "a.img", "bad\\q"],
            &["version", "x"],
        ] {
            let e = parsed(a).unwrap_err();
            assert_eq!(e.class, Class::Usage, "{a:?}");
            assert!(e.msg.contains("usage: bcw"));
        }
    }

    #[test]
    fn paths() {
        assert_eq!(image_path(&"/".into()), Ok(vec![]));
        assert_eq!(
            image_path(&"./a//b/".into()),
            Ok(vec![b"a".to_vec(), b"b".to_vec()])
        );
    }
}
