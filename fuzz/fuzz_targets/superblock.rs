// SPDX-License-Identifier: GPL-2.0
//! Fuzzes the primary superblock: fields, layout, members and the other sections.
#![cfg_attr(feature = "libfuzzer", no_main)]

#[path = "common.rs"]
mod common;

#[cfg(feature = "libfuzzer")]
libfuzzer_sys::fuzz_target!(|data: &[u8]| common::one("superblock", data));

#[cfg(not(feature = "libfuzzer"))]
fn main() {
    common::replay("superblock");
}
