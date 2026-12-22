// SPDX-License-Identifier: GPL-2.0
//! What every target shares: a seed image whose one on-disk structure (the
//! target's region) is overwritten with the input, then read whole through
//! bcw as a user would - `list -R` and `export` - and put back. fs/ parses
//! the region on its own path: the superblock at open, a btree node when its
//! btree is walked, the journal when an unclean image is opened, extents and
//! dirents as files and directories are read.
//!
//! The checksums inside a btree_node or journal region are made again first
//! (`bcw_fuzz`), except in one input of eight, by the input's own bytes.
//!
//! The seeds are made by `fuzz/seed.py` (with the Linux oracle) into
//! `$BCW_FUZZ_SEEDS` (seed.py prints it): `<target>.img` and
//! `<target>.region` ("offset length", bytes). Only bcw's own error exits
//! are clean; a panic aborts, which is the finding.

// each target uses one() or replay(), not both
#![allow(dead_code)]

use bcachefs_kernel::format::SbHead;
use bcachefs_kernel::sb::members_format::MemberErrorType;
use bcw::engine::Image;
use bcw_core::cli::Source;
use bcw_core::error::Class;
use std::ffi::OsString;
use std::fs::{File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::mem::offset_of;
use std::path::PathBuf;
use std::sync::atomic::Ordering::Relaxed;
use std::sync::{Mutex, OnceLock};

/// Bytes an export may write: a damaged inode can claim gigabytes of holes, and
/// writing their zeroes takes longer than an input may (libFuzzer's -timeout).
const MAX_OUTPUT: &str = "268435456";

struct Seed {
    image: PathBuf,
    out: PathBuf,
    offset: u64,
    original: Vec<u8>,
    /// The filesystem's block size, in bytes.
    block: usize,
    file: File,
}

fn seeds_dir() -> PathBuf {
    std::env::var_os("BCW_FUZZ_SEEDS")
        .map(PathBuf::from)
        .unwrap_or_else(|| fail("BCW_FUZZ_SEEDS is not set".to_string()))
}

fn fail(what: String) -> ! {
    eprintln!("bcw-fuzz: {what}; make the seeds with fuzz/seed.py");
    std::process::exit(2)
}

fn load(target: &str) -> Seed {
    let dir = seeds_dir();
    let region = std::fs::read_to_string(dir.join(format!("{target}.region")))
        .unwrap_or_else(|e| fail(format!("{target}.region: {e}")));
    let mut it = region.split_whitespace().map(str::parse::<u64>);
    let (Some(Ok(offset)), Some(Ok(len))) = (it.next(), it.next()) else {
        fail(format!("{target}.region: not \"offset length\""))
    };
    // a private copy: the seed itself is never written
    let work = std::env::temp_dir().join(format!("bcw-fuzz-{target}-{}", std::process::id()));
    std::fs::create_dir_all(&work).unwrap_or_else(|e| fail(format!("{}: {e}", work.display())));
    let image = work.join("image.img");
    std::fs::copy(dir.join(format!("{target}.img")), &image)
        .unwrap_or_else(|e| fail(format!("{target}.img: {e}")));
    let mut file = OpenOptions::new()
        .read(true)
        .write(true)
        .open(&image)
        .unwrap_or_else(|e| fail(format!("{}: {e}", image.display())));
    let mut sectors = [0u8; 2];
    file.seek(SeekFrom::Start(
        SB_OFFSET + offset_of!(SbHead, block_size) as u64,
    ))
    .and_then(|_| file.read_exact(&mut sectors))
    .unwrap_or_else(|e| fail(format!("{target}: superblock: {e}")));
    let block = usize::from(u16::from_le_bytes(sectors)) << 9;
    if block == 0 {
        fail(format!("{target}.img: a block size of 0"));
    }
    let mut original = vec![0u8; len as usize];
    file.seek(SeekFrom::Start(offset))
        .and_then(|_| file.read_exact(&mut original))
        .unwrap_or_else(|e| fail(format!("{target}: region {offset}+{len}: {e}")));
    Seed {
        out: work.join("export"),
        image,
        offset,
        original,
        block,
        file,
    }
}

fn seed(target: &'static str) -> &'static Mutex<Seed> {
    static SEED: OnceLock<Mutex<Seed>> = OnceLock::new();
    SEED.get_or_init(|| Mutex::new(load(target)))
}

fn put(s: &mut Seed, bytes: &[u8]) {
    s.file
        .seek(SeekFrom::Start(s.offset))
        .and_then(|_| s.file.write_all(bytes))
        .and_then(|_| s.file.flush())
        .unwrap_or_else(|e| fail(format!("{}: {e}", s.image.display())));
}

fn bcw(args: &[&std::ffi::OsStr]) -> i32 {
    let args: Vec<OsString> = args.iter().map(|a| a.to_os_string()).collect();
    bcw::run(&args, &mut std::io::sink(), &mut std::io::sink())
}

const SB_OFFSET: u64 = 4096;
// struct bch_sb, as bcachefs-test-images' lib/bti/superblock.py names it (CORPUS)
const SB_VERSION: usize = 16;
const SB_U64S: usize = 124;
const SB_FLAGS0: usize = 144;
const SB_FIELDS: usize = 752;
const CSUM_CRC32C_NONZERO: u8 = 1;

fn crc32c(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for &b in data {
        crc ^= b as u32;
        for _ in 0..8 {
            crc = if crc & 1 != 0 {
                (crc >> 1) ^ 0x82F6_3B78
            } else {
                crc >> 1
            };
        }
    }
    !crc
}

/// A superblock's crc32c_nonzero checksum made again (bcachefs-test-images'
/// lib/bti/superblock.py layout), so a mutation is judged by validate() and not only by the
/// checksum - which would send every read to the backup copy. Left alone if
/// its checksum type isn't crc32c_nonzero or its length runs past @sb.
fn fix_sb_checksum(sb: &mut [u8]) {
    let field = |at: usize, n: usize| sb.get(at..at + n).map(|b| b.to_vec());
    let (Some(flags0), Some(u64s)) = (field(SB_FLAGS0, 8), field(SB_U64S, 4)) else {
        return;
    };
    let csum_type = (flags0[0] >> 2) & 0x3f;
    let end = SB_FIELDS + u32::from_le_bytes([u64s[0], u64s[1], u64s[2], u64s[3]]) as usize * 8;
    if csum_type != CSUM_CRC32C_NONZERO || end > sb.len() {
        return;
    }
    let c = crc32c(&sb[SB_VERSION..end]);
    sb[..SB_VERSION].fill(0);
    sb[..4].copy_from_slice(&c.to_le_bytes());
}

/// What fs/ makes of the checksums of an image's region, reading it.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Check {
    Passed,
    Refused,
    NotOpened,
}

/// Opening reads the journal and every btree's root, and counts each checksum
/// error against the device it was read from.
fn check(s: &Seed) -> Check {
    let source = Source {
        image: s.image.clone(),
        passphrase_file: None,
    };
    let Ok(image) = Image::open(&source) else {
        return Check::NotOpened;
    };
    let errors: i64 = image
        .fs()
        .online_members()
        .map(|ca| ca.errors[MemberErrorType::checksum].load(Relaxed))
        .sum();
    if errors == 0 {
        Check::Passed
    } else {
        Check::Refused
    }
}

/// @data over the start of @target's region (the rest as it was), its
/// checksums made again.
fn region(target: &str, s: &Seed, data: &[u8]) -> Vec<u8> {
    let n = data.len().min(s.original.len());
    let mut region = s.original.clone();
    region[..n].copy_from_slice(&data[..n]);
    match target {
        "superblock" => fix_sb_checksum(&mut region),
        _ if bcw_fuzz::left_as_is(data) => {}
        "btree_node" => bcw_fuzz::repair_node(&mut region, s.block),
        "journal" => {
            if let Some(magic) = bcw_fuzz::journal_magic(&s.original) {
                bcw_fuzz::repair_journal(&mut region, s.block, magic);
            }
        }
        _ => {}
    }
    region
}

fn read_through_bcw(s: &Seed) {
    match std::fs::remove_dir_all(&s.out) {
        Err(e) if e.kind() != std::io::ErrorKind::NotFound => panic!("{}: {e}", s.out.display()),
        _ => {}
    }
    let (image, out) = (s.image.as_os_str(), s.out.as_os_str());
    for args in [
        vec!["list".as_ref(), "-R".as_ref(), image],
        vec![
            "export".as_ref(),
            "--max-output".as_ref(),
            MAX_OUTPUT.as_ref(),
            image,
            out,
        ],
    ] {
        let code = bcw(&args);
        assert!(
            code == 0 || Class::CODES.contains(&code),
            "bcw {args:?}: exit {code}"
        );
    }
}

/// @data as the target's region, the image given to @read, the region put
/// back.
fn with_region<T>(target: &'static str, data: &[u8], read: impl FnOnce(&Seed) -> T) -> T {
    let mut s = seed(target).lock().unwrap_or_else(|p| p.into_inner());
    let region = region(target, &s, data);
    put(&mut s, &region);
    let ret = read(&s);
    let original = std::mem::take(&mut s.original);
    put(&mut s, &original);
    s.original = original;
    ret
}

/// @data as the target's region, and the image read through bcw.
pub fn one(target: &'static str, data: &[u8]) {
    with_region(target, data, read_through_bcw)
}

/// The seed's own region bytes: libFuzzer's first input, and replay()'s.
pub fn original(target: &'static str) -> Vec<u8> {
    let s = seed(target).lock().unwrap_or_else(|p| p.into_inner());
    s.original.clone()
}

/// Without libFuzzer: @iterations seeded mutations of the region (bit flips,
/// overwritten bytes, zeroed tails), each read as one() reads it; and how many
/// of them fs/ found a wrong checksum in.
pub fn replay(target: &'static str) {
    let iterations: u64 = match std::env::args().nth(1) {
        None => 100,
        Some(a) => a.parse().unwrap_or_else(|_| {
            eprintln!("usage: {target} [iterations]: {a:?} is not a count");
            std::process::exit(2)
        }),
    };
    let base = original(target);
    let mut x: u64 = 0x5EED_F022 ^ target.len() as u64;
    let mut next = |m: u64| {
        x = x
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (x >> 33) % m.max(1)
    };
    let len = base.len() as u64;
    let read = |d: &[u8]| {
        with_region(target, d, |s| {
            // what a crash leaves behind, to give to the libFuzzer build
            let input = s.image.with_file_name("input");
            std::fs::write(&input, d).unwrap_or_else(|e| fail(format!("{}: {e}", input.display())));
            read_through_bcw(s);
            check(s)
        })
    };
    if read(&base) != Check::Passed {
        fail(format!("{target}: the seed itself has a wrong checksum"));
    }
    let (mut passed, mut refused, mut not_opened) = (0u64, 0u64, 0u64);
    for i in 0..iterations {
        let mut d = base.clone();
        match next(4) {
            0 => {
                for _ in 0..=next(32) {
                    let bit = next(len * 8);
                    d[(bit / 8) as usize] ^= 1 << (bit % 8);
                }
            }
            1 => {
                let at = next(len) as usize;
                let n = (next(64) as usize + 1).min(d.len() - at);
                for b in &mut d[at..at + n] {
                    *b = next(256) as u8;
                }
            }
            2 => {
                let at = next(len) as usize;
                d[at..].fill(0);
            }
            _ => {
                let at = next(len) as usize;
                d[at] = [0x00, 0xff, 0x7f, 0x80][next(4) as usize];
            }
        }
        match read(&d) {
            Check::Passed => passed += 1,
            Check::Refused => refused += 1,
            Check::NotOpened => not_opened += 1,
        }
        if (i + 1) % 25 == 0 {
            eprintln!("bcw-fuzz {target}: {} of {iterations}", i + 1);
        }
    }
    println!("bcw-fuzz {target}: {iterations} seeded mutations, every one a clean exit");
    println!(
        "bcw-fuzz {target}: {passed} without a checksum error, {refused} with one, {not_opened} not opened"
    );
}
