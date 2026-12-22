// SPDX-License-Identifier: GPL-2.0
//! What can be read of a file around the places that cannot.

use crate::walk::{File, Tree};
use std::ops::Range;

/// @range of @file, whose read failed, read again in parts: its data, zeroes
/// where nothing could be read, and how many bytes those are. The parts are
/// halved down to where the image says they may be cut, so the reads are at
/// most twice as many as such parts, and each byte is asked for once for every
/// halving.
pub fn salvage(img: &dyn Tree, file: File<'_>, range: Range<u64>) -> (Vec<u8>, u64) {
    let mut bounds = img.cuts(file, range.clone());
    bounds.retain(|c| range.contains(c));
    bounds.extend([range.start, range.end]);
    bounds.sort_unstable();
    bounds.dedup();
    let mut parts = Parts {
        img,
        file,
        data: vec![0; (range.end - range.start) as usize],
        missing: 0,
        bounds,
    };
    parts.halves(0, parts.bounds.len() - 1);
    (parts.data, parts.missing)
}

struct Parts<'a> {
    img: &'a dyn Tree,
    file: File<'a>,
    /// Where the parts start, and the end of the last.
    bounds: Vec<u64>,
    data: Vec<u8>,
    missing: u64,
}

impl Parts<'_> {
    /// The parts from bound @from to bound @to, which could not be read at once.
    fn halves(&mut self, from: usize, to: usize) {
        if to - from < 2 {
            self.missing += self.bounds[to] - self.bounds[from];
            return;
        }
        let middle = from.midpoint(to);
        self.read(from, middle);
        self.read(middle, to);
    }

    fn read(&mut self, from: usize, to: usize) {
        let (first, start, end) = (self.bounds[0], self.bounds[from], self.bounds[to]);
        match self.img.read(self.file, start..end) {
            Ok(data) => {
                self.data[(start - first) as usize..(end - first) as usize].copy_from_slice(&data)
            }
            Err(_) => self.halves(from, to),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::test_tree::{PIECE, TestTree};
    use crate::walk::resolve;

    const EXTENT: usize = PIECE / 8;

    /// What salvage() gives of a file of @data with the extents @bad: its data,
    /// what is missing, and how many reads it took.
    fn salvaged(data: &[u8], bad: &[usize]) -> (Vec<u8>, u64, u64) {
        let img = TestTree::new().file_bad("f", data, EXTENT, bad);
        let (inum, bi) = resolve(&img, &[b"f".to_vec()]).unwrap();
        let (got, missing) = salvage(&img, (inum, &bi), 0..data.len() as u64);
        (got, missing, img.reads())
    }

    #[test]
    fn only_the_bad_extents_are_missing_wherever_they_are() {
        let data: Vec<u8> = (0..PIECE - 100).map(|i| (i % 251) as u8 + 1).collect();
        for bad in [
            &[0][..],
            &[3],
            &[7],
            &[0, 7],
            &[1, 2, 5],
            &[0, 1, 2, 3, 4, 5, 6, 7],
        ] {
            let mut want = data.clone();
            for b in bad {
                let end = want.len().min((b + 1) * EXTENT);
                want[b * EXTENT..end].fill(0);
            }
            let zeroes = want.iter().filter(|&&b| b == 0).count() as u64;
            let (got, missing, _) = salvaged(&data, bad);
            assert_eq!(missing, zeroes, "{bad:?}");
            assert!(got == want, "{bad:?}");
        }
    }

    #[test]
    fn thousands_of_bad_places_take_no_more_than_two_reads_each() {
        let data = vec![7; 4096 * EXTENT];
        let every_other: Vec<_> = (0..4096).step_by(2).collect();
        let (_, missing, reads) = salvaged(&data, &every_other);
        assert_eq!(missing, data.len() as u64 / 2);
        assert!(reads <= 2 * 4096, "{reads}");
    }

    #[test]
    fn cuts_that_make_no_sense_change_nothing() {
        let data = vec![7; 3 * EXTENT];
        let img = TestTree::new().file_bad("f", &data, EXTENT, &[1]).cut_at(&[
            u64::MAX,
            1024,
            0,
            1024,
            512,
            9999,
        ]);
        let (inum, bi) = resolve(&img, &[b"f".to_vec()]).unwrap();
        let (got, missing) = salvage(&img, (inum, &bi), 0..data.len() as u64);
        assert_eq!((got.len(), missing), (data.len(), EXTENT as u64));
    }
}
