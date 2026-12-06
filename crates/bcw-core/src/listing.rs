// SPDX-License-Identifier: GPL-2.0
//! One line per entry, the format `bcw list` prints and the corpus tests
//! compare: type, permissions, size, mtime, escaped path, and a symlink's
//! escaped target.
//!
//! `d 0755 0 1733480000.000000000 dir`
//! `f 0644 12 1733480000.123456789 dir/file.txt`
//! `l 0777 7 1733480000.000000000 link -> file.txt`

use crate::names::escape;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Dir,
    File,
    Symlink,
    Char,
    Block,
    Fifo,
    Socket,
}

impl Kind {
    /// From a POSIX mode's S_IFMT bits.
    pub fn from_mode(mode: u32) -> Option<Kind> {
        Some(match mode & 0o170000 {
            0o040000 => Kind::Dir,
            0o100000 => Kind::File,
            0o120000 => Kind::Symlink,
            0o020000 => Kind::Char,
            0o060000 => Kind::Block,
            0o010000 => Kind::Fifo,
            0o140000 => Kind::Socket,
            _ => return None,
        })
    }

    pub fn letter(self) -> char {
        match self {
            Kind::Dir => 'd',
            Kind::File => 'f',
            Kind::Symlink => 'l',
            Kind::Char => 'c',
            Kind::Block => 'b',
            Kind::Fifo => 'p',
            Kind::Socket => 's',
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Entry {
    pub path: Vec<u8>,
    pub kind: Kind,
    /// The permission bits: mode & 0o7777
    pub perm: u32,
    pub size: u64,
    pub mtime_sec: i64,
    pub mtime_nsec: u32,
    pub target: Option<Vec<u8>>,
}

impl Entry {
    pub fn line(&self) -> String {
        let mut s = format!(
            "{} {:04o} {} {}.{:09} {}",
            self.kind.letter(),
            self.perm & 0o7777,
            self.size,
            self.mtime_sec,
            self.mtime_nsec,
            escape(&self.path)
        );
        if let Some(t) = &self.target {
            s.push_str(" -> ");
            s.push_str(&escape(t));
        }
        s
    }
}

/// @dir/@name, as a listing path: no leading slash at the root.
pub fn join(dir: &[u8], name: &[u8]) -> Vec<u8> {
    if dir.is_empty() {
        return name.to_vec();
    }
    let mut p = dir.to_vec();
    p.push(b'/');
    p.extend_from_slice(name);
    p
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kinds_from_modes() {
        assert_eq!(Kind::from_mode(0o040755), Some(Kind::Dir));
        assert_eq!(Kind::from_mode(0o100644), Some(Kind::File));
        assert_eq!(Kind::from_mode(0o120777), Some(Kind::Symlink));
        assert_eq!(Kind::from_mode(0o020600), Some(Kind::Char));
        assert_eq!(Kind::from_mode(0o060600), Some(Kind::Block));
        assert_eq!(Kind::from_mode(0o010600), Some(Kind::Fifo));
        assert_eq!(Kind::from_mode(0o140600), Some(Kind::Socket));
        assert_eq!(Kind::from_mode(0o000644), None);
        let letters: String = [
            Kind::Dir,
            Kind::File,
            Kind::Symlink,
            Kind::Char,
            Kind::Block,
            Kind::Fifo,
            Kind::Socket,
        ]
        .iter()
        .map(|k| k.letter())
        .collect();
        assert_eq!(letters, "dflcbps");
    }

    #[test]
    fn lines() {
        let mut e = Entry {
            path: b"dir/f\xffile".to_vec(),
            kind: Kind::File,
            perm: 0o100644,
            size: 12,
            mtime_sec: 1733480000,
            mtime_nsec: 5,
            target: None,
        };
        assert_eq!(e.line(), "f 0644 12 1733480000.000000005 dir/f\\xffile");
        e.kind = Kind::Symlink;
        e.target = Some(b"../x y".to_vec());
        assert_eq!(
            e.line(),
            "l 0644 12 1733480000.000000005 dir/f\\xffile -> ../x y"
        );
    }

    #[test]
    fn joins() {
        assert_eq!(join(b"", b"a"), b"a");
        assert_eq!(join(b"a", b"b"), b"a/b");
    }
}
