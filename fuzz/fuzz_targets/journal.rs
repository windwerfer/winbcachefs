// SPDX-License-Identifier: GPL-2.0
//! Fuzzes the newest journal bucket of an unclean image: jset headers and entries, replayed in memory.
#![cfg_attr(feature = "libfuzzer", no_main)]

#[path = "common.rs"]
mod common;

#[cfg(feature = "libfuzzer")]
libfuzzer_sys::fuzz_target!(|data: &[u8]| common::one("journal", data));

#[cfg(not(feature = "libfuzzer"))]
fn main() {
    common::replay("journal");
}
