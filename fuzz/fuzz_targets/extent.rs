// SPDX-License-Identifier: GPL-2.0
//! Fuzzes the extents btree's root node: extent pointers, checksum and compression entries.
#![cfg_attr(feature = "libfuzzer", no_main)]

#[path = "common.rs"]
mod common;

#[cfg(feature = "libfuzzer")]
libfuzzer_sys::fuzz_target!(|data: &[u8]| common::one("extent", data));

#[cfg(not(feature = "libfuzzer"))]
fn main() {
    common::replay("extent");
}
