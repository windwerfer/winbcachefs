// SPDX-License-Identifier: GPL-2.0
//! Fuzzes the inodes btree's root node: bset headers, packed keys, the key format.
#![cfg_attr(feature = "libfuzzer", no_main)]

#[path = "common.rs"]
mod common;

#[cfg(feature = "libfuzzer")]
libfuzzer_sys::fuzz_target!(|data: &[u8]| common::one("btree_node", data));

#[cfg(not(feature = "libfuzzer"))]
fn main() {
    common::replay("btree_node");
}
