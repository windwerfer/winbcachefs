//! Shared helpers for the integration tests: temp dirs and tiny git repos.
#![allow(dead_code, clippy::unwrap_used, clippy::expect_used, clippy::panic)]

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering};

static COUNTER: AtomicUsize = AtomicUsize::new(0);

pub struct TempDir(pub PathBuf);

impl TempDir {
    pub fn new(tag: &str) -> Self {
        let n = COUNTER.fetch_add(1, Ordering::SeqCst);
        let dir = std::env::temp_dir().join(format!("xtask-{tag}-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        Self(dir)
    }
    pub fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

pub fn write(root: &Path, rel: &str, text: &str) {
    let p = root.join(rel);
    fs::create_dir_all(p.parent().unwrap()).unwrap();
    fs::write(p, text).unwrap();
}

pub fn git(dir: &Path, args: &[&str]) -> String {
    let out = Command::new("git")
        .arg("-C")
        .arg(dir)
        .args([
            "-c",
            "commit.gpgsign=false",
            "-c",
            "protocol.file.allow=always",
        ])
        .args(args)
        .env("GIT_AUTHOR_NAME", "Thomas Grok Bot Barth")
        .env("GIT_AUTHOR_EMAIL", "windwerfer@gmail.com")
        .env("GIT_COMMITTER_NAME", "Thomas Grok Bot Barth")
        .env("GIT_COMMITTER_EMAIL", "windwerfer@gmail.com")
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "git {args:?} failed: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    String::from_utf8_lossy(&out.stdout).into_owned()
}

pub fn init_repo(dir: &Path) {
    git(dir, &["init", "-q"]);
}

pub fn commit_all(dir: &Path, msg: &str) {
    git(dir, &["add", "-A"]);
    git(dir, &["commit", "-q", "-m", msg]);
}

pub const SETTINGS: &str = "{\n  \"includeCoAuthoredBy\": false\n}\n";

/// A progress document that passes the status-line check.
pub const PROGRESS: &str = "# Doc\n\n> **Last reviewed:** 2026-12-05 · **Last updated:** 2026-12-05 · **Change:** minor (test)\n\nBody.\n\n## Revision history\n\n| Date | Change | Summary |\n|---|---|---|\n| 2026-12-05 | minor | test |\n";

/// A gap list with one gap, valid.
pub fn gaps_doc() -> String {
    format!(
        "{PROGRESS}\n## Summary\n\n| # | Gap |\n|---|---|\n| G1 | First |\n\n### G1. First\n- **Missing:** all of it.\n"
    )
}

/// One checklist file with one row referring to G1.
pub const CHECKLIST: &str = "area = \"core\"\ntitle = \"Core\"\norder = 1\n\n[[item]]\nid = \"CORE-1\"\ntarget = \"The thing\"\nstatus = \"missing\"\nphase = 0\ngap = \"G1\"\nnote = \"not started\"\n";

/// A repository that passes every hygiene gate.
pub fn good_repo(tag: &str) -> TempDir {
    let t = TempDir::new(tag);
    let r = t.path();
    for f in xtask_lib::hygiene::REQUIRED_FILES {
        write(r, f, "# placeholder\n");
    }
    for f in xtask_lib::progress::PROGRESS_DOCS {
        write(r, f, PROGRESS);
    }
    write(r, "docs/gaps.md", &gaps_doc());
    write(r, "scorecard/core.toml", CHECKLIST);
    xtask_lib::scorecard::run(r, false).unwrap();
    write(r, ".claude/settings.json", SETTINGS);
    write(r, "HANDOFF.md", "# HANDOFF: first\n\nDone.\n");
    write(
        r,
        "docs/agents/layout.md",
        "# Layout\n\nSee [decisions](decisions.md).\n",
    );
    init_repo(r);
    commit_all(r, "Add project files");
    t
}
