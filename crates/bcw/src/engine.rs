// SPDX-License-Identifier: GPL-2.0
//! The image, through bcachefs's own `fs/`: opened read-only and without
//! changes (no write is ever issued, the journal replays in memory), as
//! upstream's `list` and `fusemount` open one. Names are bytes throughout.

use bcachefs_kernel::c;
use bcachefs_kernel::data::{
    extents::ReadFlags,
    read::{self, Rbio},
};
use bcachefs_kernel::errcode::BchError;
use bcachefs_kernel::format::{DegradedAction, ErrorAction};
use bcachefs_kernel::fs::{Fs, OpenFs};
use bcachefs_kernel::opts::Opts;
use bcachefs_kernel::os::bio::{BioBox, BioSubmit, Buffer, io_buf};
use bcachefs_kernel::os::workqueue::Queue;
use bcachefs_kernel::posix::inode::{self, InodeUnpacked};
use bcachefs_kernel::posix::{dirent, str_hash};
use bcachefs_kernel::snapshots::subvolume::SubvolInum;
use bcachefs_kernel::util::Printbuf;
use bcachefs_kernel::util::alloc::Flags;
use bcachefs_kernel::util::os_str::{OsStr, OsStrExt};
use bcachefs_kernel::util::sleep::Sleep;
use bcachefs_kernel::util::task::{Join, WaitSync, waiter};
use bcw_core::error::{Class, Error, Result};
use std::ffi::CString;
use std::path::Path;
use std::sync::Once;

/// The root directory: inode 4096 of subvolume 1.
pub const ROOT: SubvolInum = SubvolInum {
    subvol: 1,
    inum: 4096,
};

/// The most one read asks for: as upstream's tools.
const MAX_IO: u64 = 1 << 20;

fn engine_error(class: Class, what: &str, e: &BchError) -> Error {
    Error::new(class, format!("{what}: {e}"))
}

/// The process's part of opening a filesystem, once: the shrinker thread, and
/// this thread's task and RCU registration (upstream's shrinkers_init()).
fn process_init() {
    static INIT: Once = Once::new();
    INIT.call_once(bcachefs_kernel::os::shrinker::linux_shrinkers_init);
}

fn device(image: &Path) -> Result<CString> {
    let s = image.to_str().ok_or_else(|| {
        Error::new(
            Class::Usage,
            format!("{}: the image path must be Unicode", image.display()),
        )
    })?;
    CString::new(s).map_err(|_| Error::new(Class::Usage, "an image path with a NUL byte"))
}

/// What a missing or unreadable image file looks like, before fs/ says it
/// differently: a host error, not a damaged filesystem.
fn check_readable(image: &Path) -> Result<()> {
    std::fs::File::open(image)
        .map(drop)
        .map_err(|e| Error::new(Class::HostIo, format!("{}: {e}", image.display())))
}

fn read_only_opts() -> Opts {
    let mut o = Opts::default();
    o.set_noexcl(true);
    o.set_nochanges(true);
    o.set_read_only(true);
    o.set_degraded(DegradedAction::very);
    o.set_errors(ErrorAction::continue_);
    o
}

pub struct Image {
    fs: OpenFs,
}

impl Image {
    /// @image opened read-only, its journal replayed in memory.
    pub fn open(image: &Path) -> Result<Image> {
        Self::open_with(image, read_only_opts())
    }

    /// @image's superblock and members only: no btree read, no version check,
    /// as upstream's show-super opens one.
    pub fn open_super(image: &Path) -> Result<Image> {
        let mut o = read_only_opts();
        o.set_nostart(true);
        o.set_no_version_check(true);
        Self::open_with(image, o)
    }

    fn open_with(image: &Path, mut opts: Opts) -> Result<Image> {
        check_readable(image)?;
        let dev = device(image)?;
        process_init();
        let fs = OpenFs::open([dev.as_c_str()].into_iter(), &mut opts, None).map_err(|e| {
            engine_error(Class::Open, &format!("{}: not opened", image.display()), &e)
        })?;
        Ok(Image { fs })
    }

    pub fn fs(&self) -> &Fs {
        &self.fs
    }

    /// The superblock, as upstream's show-super prints it above the member
    /// list: the default fields, ext and errors.
    pub fn super_text(&self) -> Result<String> {
        use bcachefs_kernel::sb::{SbFieldType, io};
        let fs = self.fs();
        let mut buf = Printbuf::new();
        buf.set_human_readable(true);
        buf.tabstop_push(44);
        let fields = SbFieldType::ext.bit() | SbFieldType::errors.bit();
        let mut printed = false;
        for ca in fs.online_members() {
            let sb = {
                let lock = fs.sb_lock();
                let Some(sb) = fs.dev_sb(&lock, &ca) else {
                    continue;
                };
                io::SbBuf::from_sb(sb.sb())
            };
            io::sb_to_text(&mut buf, Some(fs), sb.sb().as_unvalidated(), false, fields);
            printed = true;
        }
        if !printed {
            return Err(Error::new(
                Class::Read,
                "no device of the filesystem is online",
            ));
        }
        Ok(buf.to_string())
    }

    pub fn inode(&self, inum: SubvolInum) -> Result<InodeUnpacked> {
        inode::find_by_inum(self.fs(), inum).map_err(|e| {
            engine_error(
                Class::Read,
                &format!("inode {}:{}", inum.subvol, inum.inum),
                &e,
            )
        })
    }

    /// @name in directory @dir, if it is there.
    pub fn lookup(
        &self,
        dir: SubvolInum,
        dir_u: &InodeUnpacked,
        name: &[u8],
    ) -> Result<Option<SubvolInum>> {
        let fs = self.fs();
        let hash = str_hash::hash_info_init(fs, dir_u)
            .map_err(|e| engine_error(Class::Read, "a directory's hash", &e))?;
        match dirent::lookup(fs, dir, &hash, OsStr::from_bytes(name)) {
            Ok(i) => Ok(Some(i)),
            Err(e) if e.matches(c::ENOENT) => Ok(None),
            Err(e) => Err(engine_error(Class::Read, "a lookup", &e)),
        }
    }

    /// The names in directory @dir, without `.` and `..`, in byte order.
    pub fn readdir(&self, dir: SubvolInum, dir_u: &InodeUnpacked) -> Result<Vec<Vec<u8>>> {
        let fs = self.fs();
        let mut hash = str_hash::hash_info_init(fs, dir_u)
            .map_err(|e| engine_error(Class::Read, "a directory's hash", &e))?;
        let mut names = Vec::new();
        dirent::readdir(
            fs,
            dir,
            &mut hash,
            // 0 and 1 are `.` and `..`, which readdir's caller adds
            Names {
                pos: 2,
                names: &mut names,
            },
        )
        .map_err(|e| engine_error(Class::Read, "reading a directory", &e))?;
        names.sort();
        Ok(names)
    }

    /// @len bytes of the file from @offset, a multiple of the block size;
    /// holes as zeroes.
    fn read_aligned(
        &self,
        inum: SubvolInum,
        bi: &InodeUnpacked,
        offset: u64,
        len: usize,
    ) -> Result<Vec<u8>> {
        let fs = self.fs();
        let mut buf = io_buf(len, Flags::empty())
            .map_err(|_| Error::new(Class::Read, format!("no memory for a read of {len} bytes")))?;
        let opts = bcachefs_kernel::posix::inode_opts::get_inode(fs, bi);
        let bio = BioBox::new(Buffer::nr_vecs(&&mut *buf), c::req_op_REQ_OP_READ, |b| {
            let into = &mut *buf;
            Rbio::new(
                opts,
                inum.subvol as u32,
                None,
                b.init_from(move |bio| Ok(Buffer::fill(bio, into))),
            )
        });
        let mut b = bio.map_err(|e| engine_error(Class::Read, "setting up a read", &e))?;
        b.bio_mut().set_opf(c::req_op_REQ_OP_READ | c::REQ_SYNC);
        b.bio_mut().set_sector(offset >> 9);

        let flags = ReadFlags::retry_if_stale | ReadFlags::user_mapped;
        let mut join = Join::new();
        let wait = join
            .spawn(
                Queue::system_dfl(),
                fs.tasks(),
                move || async move { read::read(fs, b.erased(), inum, flags).await },
                waiter::Sync::current(),
            )
            .map_err(|e| Error::new(Class::Read, format!("starting a read: {e}")))?;
        match wait.wait_sync(Sleep::UNINTERRUPTIBLE) {
            Some(Ok(())) => {}
            Some(Err(e)) => return Err(engine_error(Class::Read, "reading file data", &e)),
            None => {
                return Err(Error::new(
                    Class::Read,
                    "a read's task ended without a result",
                ));
            }
        }
        Ok(buf[..len].to_vec())
    }

    /// The whole file, in pieces of at most 1 MiB, to @sink.
    pub fn read_file(
        &self,
        inum: SubvolInum,
        bi: &InodeUnpacked,
        sink: &mut dyn FnMut(&[u8]) -> Result<()>,
    ) -> Result<()> {
        let block = self.fs().block_bytes().max(512);
        let size = bi.bi_size;
        let mut off = 0;
        while off < size {
            let want = (size - off).min(MAX_IO);
            let len = want.next_multiple_of(block);
            let data = self.read_aligned(inum, bi, off, len as usize)?;
            sink(&data[..want as usize])?;
            off += want;
        }
        Ok(())
    }

    /// A symlink's target: its data up to the first NUL, as fusemount's
    /// readlink().
    pub fn readlink(&self, inum: SubvolInum, bi: &InodeUnpacked) -> Result<Vec<u8>> {
        let mut out = Vec::new();
        self.read_file(inum, bi, &mut |d| {
            out.extend_from_slice(d);
            Ok(())
        })?;
        let end = out.iter().position(|&b| b == 0).unwrap_or(out.len());
        out.truncate(end);
        Ok(out)
    }

    /// Seconds and nanoseconds of @t, an inode time in the filesystem's units.
    pub fn time(&self, t: u64) -> (i64, u32) {
        let ts = self.fs().time_to_timespec(t as i64);
        (ts.tv_sec, ts.tv_nsec as u32)
    }
}

struct Names<'a> {
    pos: u64,
    names: &'a mut Vec<Vec<u8>>,
}

impl dirent::DirEmit for Names<'_> {
    fn pos(&self) -> u64 {
        self.pos
    }

    fn set_pos(&mut self, pos: u64) {
        self.pos = pos;
    }

    fn emit(&mut self, name: &[u8], _pos: u64, _ino: u64, _d_type: u32) -> bool {
        self.names.push(name.to_vec());
        true
    }
}
