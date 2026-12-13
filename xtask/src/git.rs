//! Thin wrappers over the `git` command line (no git libraries).

use std::path::Path;
use std::process::Command;

/// A commit as far as the hygiene checks care.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Commit {
    pub sha: String,
    pub author: String,
    /// Committer time, Unix seconds.
    pub time: i64,
    pub message: String,
}

/// Run `git -C root args...` and return stdout.
///
/// # Errors
/// When git cannot start or exits non-zero (stderr is included).
pub fn git(root: &Path, args: &[&str]) -> Result<String, String> {
    let out = Command::new("git")
        .arg("-C")
        .arg(root)
        .args(args)
        .env("GIT_PAGER", "cat")
        .output()
        .map_err(|e| format!("cannot start git: {e}"))?;
    if !out.status.success() {
        return Err(format!(
            "git {} failed: {}",
            args.join(" "),
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }
    Ok(String::from_utf8_lossy(&out.stdout).into_owned())
}

/// True when `rev` names a commit that exists in the repository at `root`.
#[must_use]
pub fn rev_exists(root: &Path, rev: &str) -> bool {
    git(
        root,
        &[
            "rev-parse",
            "--verify",
            "--quiet",
            &format!("{rev}^{{commit}}"),
        ],
    )
    .is_ok()
}

/// Paths of all tracked files (a submodule shows up as its directory).
///
/// # Errors
/// When `git ls-files` fails (for example outside a repository).
pub fn tracked_files(root: &Path) -> Result<Vec<String>, String> {
    let out = git(root, &["ls-files", "-z"])?;
    Ok(out
        .split('\0')
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .collect())
}

/// Parse the output of `git log --format=%H%x1f%an <%ae>%x1f%ct%x1f%B%x1e`.
#[must_use]
pub fn parse_log(raw: &str) -> Vec<Commit> {
    raw.split('\x1e')
        .filter_map(|rec| {
            let rec = rec.trim_start_matches('\n');
            let mut parts = rec.splitn(4, '\x1f');
            let sha = parts.next()?.trim();
            let author = parts.next()?.trim();
            let time = parts.next()?.trim().parse().ok()?;
            let message = parts.next()?.trim_end();
            if sha.is_empty() {
                return None;
            }
            Some(Commit {
                sha: sha.to_owned(),
                author: author.to_owned(),
                time,
                message: message.to_owned(),
            })
        })
        .collect()
}

/// Commits in `range`; without one, the last commit only.
///
/// # Errors
/// When git fails, for example on an unknown revision.
pub fn commits(root: &Path, range: Option<&str>) -> Result<Vec<Commit>, String> {
    let fmt = "--format=%H%x1f%an <%ae>%x1f%ct%x1f%B%x1e";
    let raw = match range {
        Some(r) => git(root, &["log", fmt, r])?,
        None => git(root, &["log", fmt, "-1"])?,
    };
    Ok(parse_log(&raw))
}
