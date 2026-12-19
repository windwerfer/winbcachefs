//! Repository tooling for winbcachefs. Pure logic lives in the modules so it
//! can be unit-tested; `main.rs` only dispatches.

pub mod canary;
pub mod ci;
pub mod cli;
pub mod files;
pub mod floors;
pub mod git;
pub mod hygiene;
pub mod kit;
pub mod port;
pub mod progress;
pub mod reused;
pub mod roadmap;
pub mod scorecard;
pub mod unsafe_doc;
pub mod unsafe_scan;
pub mod verify;

/// Directory the repository root is found from: `xtask/`'s parent.
#[must_use]
pub fn repo_root() -> std::path::PathBuf {
    let manifest = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    manifest
        .parent()
        .map_or_else(|| manifest.to_path_buf(), std::path::Path::to_path_buf)
}
