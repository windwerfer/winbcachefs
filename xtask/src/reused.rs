//! `cargo xtask reused OLD NEW`: what upstream changed, between two of its
//! commits, in the files the Windows port compiles from `os/` (*reused*, from the
//! compiler's own list) or mirrors in files of its own (*followed*). For the
//! nightly canary and a pin bump: docs/agents/layout.md.

use crate::git::{git, rev_exists};
use crate::port::PORT_DIR;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write as _;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

const TARGET: &str = "x86_64-pc-windows-gnu";
const OURS: &str = "os/windows_user/";

/// Upstream files the port does not compile, each with ours that does its job.
pub const FOLLOWED: &[(&str, &str)] = &[
    ("fs/util/prompt/userspace.rs", "prompt.rs"),
    ("futex/user.rs", "futex.rs"),
    ("os/linux_user/blkdev.rs", "blkdev.rs"),
    ("os/linux_user/compress.rs", "compress.rs"),
    ("os/linux_user/keyring.rs", "keyring.rs"),
    ("os/linux_user/mod.rs", "mod.rs, sys.rs"),
    ("os/linux_user/module.rs", "module.rs"),
    ("os/linux_user/shim/src/wrapper.h", "shim_bindings.rs"),
    ("os/linux_user/stacktrace.rs", "stacktrace.rs"),
];

/// `a/../b` as `b`, the way the compiler writes a `#[path]` module.
fn normal(path: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for part in path.split('/') {
        match part {
            "." => {}
            ".." if parts.last().is_some_and(|p| *p != "..") => {
                parts.pop();
            }
            _ => parts.push(part),
        }
    }
    parts.join("/")
}

/// The upstream files under `os/` in the text of a `.d` file (its `FILE:` lines).
#[must_use]
pub fn reused(dep_info: &str) -> BTreeSet<String> {
    dep_info
        .lines()
        .filter_map(|l| l.strip_suffix(':'))
        .map(normal)
        .filter(|f| f.starts_with("os/") && !f.starts_with(OURS))
        .collect()
}

/// The newest `.d` file of the engine under `dir`.
fn newest_dep_info(dir: &Path) -> Option<(SystemTime, PathBuf)> {
    fs::read_dir(dir)
        .ok()?
        .filter_map(Result::ok)
        .filter_map(|e| {
            let path = e.path();
            if e.file_type().ok()?.is_dir() {
                return newest_dep_info(&path);
            }
            let name = e.file_name();
            let name = name.to_str()?;
            if !name.starts_with("bcachefs_kernel-") || path.extension()? != "d" {
                return None;
            }
            Some((e.metadata().ok()?.modified().ok()?, path))
        })
        .max()
}

#[derive(Default)]
struct Change {
    lines: String,
    commits: Vec<String>,
}

/// The changes to `files` from `old` to `new` in the clone, by file.
fn changes(
    clone: &Path,
    old: &str,
    new: &str,
    files: &BTreeSet<String>,
) -> Result<BTreeMap<String, Change>, String> {
    let range = format!("{old}..{new}");
    let paths = || files.iter().map(String::as_str);
    let mut out: BTreeMap<String, Change> = BTreeMap::new();

    let mut args = vec!["diff", "--numstat", "--no-renames", old, new, "--"];
    args.extend(paths());
    for line in git(clone, &args)?.lines() {
        if let [added, removed, file] = line.split('\t').collect::<Vec<_>>()[..] {
            out.entry(file.to_owned()).or_default().lines = format!("+{added} -{removed}");
        }
    }

    let mut args = vec![
        "log",
        "--format=%x1e%h %s",
        "--name-only",
        "--no-renames",
        &range,
        "--",
    ];
    args.extend(paths());
    for record in git(clone, &args)?.split('\x1e').skip(1) {
        let mut lines = record.lines();
        let subject = lines.next().unwrap_or_default();
        for file in lines.filter(|l| !l.is_empty()) {
            let change = out.entry(file.to_owned()).or_default();
            change.commits.push(subject.to_owned());
        }
    }
    Ok(out)
}

fn section(o: &mut String, title: &str, rows: &[(String, &Change)]) {
    let _ = writeln!(o, "\n#### {title}: {} changed\n", rows.len());
    for (name, change) in rows {
        let lines = if change.lines.is_empty() {
            "no lines in the end"
        } else {
            &change.lines
        };
        let _ = writeln!(o, "- {name}: {} commit(s), {lines}", change.commits.len());
        for subject in &change.commits {
            let _ = writeln!(o, "  - {subject}");
        }
    }
}

/// The report, as Markdown: every reused or followed file that changed in the
/// clone from `old` to `new`.
///
/// # Errors
/// When a commit is not in the clone, or git fails.
pub fn report(clone: &Path, old: &str, new: &str, dep_info: &str) -> Result<String, String> {
    for rev in [old, new] {
        if rev.starts_with('-') || !rev_exists(clone, rev) {
            return Err(format!(
                "reused: {} has no commit '{rev}'; fetch it there first",
                clone.display()
            ));
        }
    }
    let reused = reused(dep_info);
    if reused.is_empty() {
        return Err("reused: the dependency list names no file under os/".to_owned());
    }
    let mut files = reused.clone();
    files.extend(FOLLOWED.iter().map(|(theirs, _)| (*theirs).to_owned()));
    let changes = changes(clone, old, new, &files)?;

    let mut o = format!("### Upstream files the port depends on, {old}..{new}\n");
    let rows: Vec<_> = reused
        .iter()
        .filter_map(|f| Some((format!("`{f}`"), changes.get(f)?)))
        .collect();
    section(
        &mut o,
        &format!("Reused ({} files, compiled as they are)", reused.len()),
        &rows,
    );
    let rows: Vec<_> = FOLLOWED
        .iter()
        .filter_map(|(theirs, ours)| {
            let name = format!("`{theirs}` (ours: {OURS}{ours})");
            Some((name, changes.get(*theirs)?))
        })
        .collect();
    section(
        &mut o,
        &format!("Followed ({} files, mirrored by ours)", FOLLOWED.len()),
        &rows,
    );
    Ok(o)
}

/// The report for `root`'s clone, from the newest windows-gnu build in `target_dir`
/// (the clone's own when not given).
///
/// # Errors
/// Without such a build, and as [`report`].
pub fn run(root: &Path, target_dir: Option<&Path>, old: &str, new: &str) -> Result<String, String> {
    let clone = root.join(PORT_DIR);
    let build = target_dir
        .map_or_else(|| clone.join("target"), Path::to_path_buf)
        .join(TARGET);
    let (_, path) = newest_dep_info(&build).ok_or_else(|| {
        format!(
            "reused: no build of the engine in {}; run `cargo check --target {TARGET} -p bcachefs-kernel` in {PORT_DIR}/",
            build.display()
        )
    })?;
    let dep_info = fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    report(&clone, old, new, &dep_info)
}
