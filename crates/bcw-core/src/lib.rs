// SPDX-License-Identifier: GPL-2.0
//! The parts of the winbcachefs image reader (`bcw`) that need no
//! filesystem: lossless name escaping, which names Windows cannot hold, the
//! command line, exit codes, and the listing format. The `bcw` crate binds
//! them to bcachefs's `fs/`; keeping them here lets them build and be tested
//! without the port tree.

pub mod cli;
pub mod error;
pub mod listing;
pub mod names;
pub mod winname;
