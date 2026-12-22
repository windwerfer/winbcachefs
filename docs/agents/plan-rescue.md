# Plan: `bcw export --rescue`

What was found out before building it (2026-12-22), for the [decision](decisions.md) "damaged files are copied only on
request, in two steps". Paths are in `bcachefs-tools/`, pin 66f0d49 with our patches; read in the code unless it says "tried".

**a) In what pieces a file can be read.** `read()` (`fs/data/read.rs`) goes on past an extent that fails, but gives one error
for the whole read and does not say which part is good. So a failed piece must be read again in parts. The smallest part:

- data with a checksum, or compressed (`ExtentCrcUnpacked::is_encoded()`): the extent, at most `encoded_extent_max`
  (256 KiB by default). `fragment_of()` always reads and checks it whole, so asking for less fails too;
- neither (`--data_checksum=none`): the block, as only the device can refuse it.

`bcw` can look at the extents btree itself (`for_each_in_subvolume_max()` is public) and cut there. That costs about two reads
per extent; halving down to the block would read each bad extent 127 times. The cuts are only a hint: whether a part
is good, its own read says. A hole, a reservation and an unwritten extent read as zeroes *without* an error, an unreadable
place is always an error; a lost key is a hole (c).

**b) Data with a wrong checksum: yes, without a change in `fs/`,** with limits. `fragment_read_done()` copies the data into
the reader's buffer, decrypted, and only then returns the checksum error; upstream's `BCHFS_IOC_PREAD_RAW` lives on that
(`fs/vfs/direct.rs`, `dio_task()`). So: read one extent alone, and at `data_read_csum_err` take the buffer. An extent marked as
poisoned needs `ReadFlags::no_poison_check` besides. The option `no_data_io` is no way: it reads nothing.

- Encrypted: decrypted all the same (a stream cipher: a wrong bit stays one wrong bit). The key is still needed.
- Compressed: decompressed if that works. If not, the buffer stays as it was and nothing says so (`decompress()` there
  returns `Ok` when the checksum was wrong already), so `bcw` has to fill it with a pattern first and look.
- Never given: data in the key itself (`read_inline()` fails before it copies). With several copies: the last one tried.

**c) A lost extents key: yes, countable.** The sizes of the file's `Allocation` keys, as its subvolume sees them, against
`bi_sectors`: one walk over keys that were just read. Only on an image known to be damaged, as an old `i_sectors` error
must not turn a healthy file into a damaged one, and not with `i_sectors_dirty`. It says how much is missing, not where.
Small, so built, in a commit of its own.

**d) What others do.** [rsync](https://download.samba.org/pub/rsync/rsync.1) deletes a partial file unless `--partial` asks for it
(exit 23, "Partial transfer due to error"). [ddrescue](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html) keeps every
byte at its position, has zeroes in a new file where nothing was read, reports the total error size, and reads large pieces first.
[robocopy](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy) ends with 8 or more; `/z` is for
interrupted copies, not for damage. [btrfs](https://btrfs.readthedocs.io/en/latest/btrfs-man5.html) `rescue=ignoredatacsums` is separate
from its other rescue modes; [btrfs restore](https://btrfs.readthedocs.io/en/latest/btrfs-restore.html) `-i` goes on past errors.
So we do: large pieces first, then parts; zeroes in place, sparse; the file's date kept; no file if nothing of it could be read.
