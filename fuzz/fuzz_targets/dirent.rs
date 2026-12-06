// SPDX-License-Identifier: GPL-2.0
//! Fuzzes the dirents btree's root node: names, hashes and targets.
#![cfg_attr(feature = "libfuzzer", no_main)]

#[path = "common.rs"]
mod common;

#[cfg(feature = "libfuzzer")]
libfuzzer_sys::fuzz_target!(|data: &[u8]| common::one("dirent", data));

#[cfg(not(feature = "libfuzzer"))]
fn main() {
    common::replay("dirent");
}
