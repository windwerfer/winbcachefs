// SPDX-License-Identifier: GPL-2.0
//! Loom models of the grace periods of the Windows port's RCU: the port's own
//! `urcu_core.rs`, over loom's types. Tests only; how to run them, and what
//! they were shown to catch, is in `docs/development.md`.

#[cfg(test)]
mod sync {
    pub use loom::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, fence};
    pub use loom::sync::{Arc, Mutex, MutexGuard};
    pub use std::sync::PoisonError;

    pub fn backoff(_tries: &mut u32) {
        loom::thread::yield_now();
    }
}

#[cfg(test)]
#[path = "../../../bcachefs-tools/os/windows_user/urcu_core.rs"]
#[rustfmt::skip]
mod urcu_core;

#[cfg(test)]
mod models;
