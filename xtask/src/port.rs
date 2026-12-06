//! Is the port present? The port is a patch series (`patches/`) on a pinned
//! upstream commit (`UPSTREAM`); CI port jobs run only when both exist, and
//! say so loudly when they do not. See docs/agents/layout.md.

use std::fs::{self, OpenOptions};
use std::io::Write as _;
use std::path::Path;

/// The gitignored upstream clone the patches are applied to.
pub const PORT_DIR: &str = "bcachefs-tools";

/// File recording the pinned upstream commit.
pub const UPSTREAM_FILE: &str = "UPSTREAM";

/// Directory of `git format-patch` output.
pub const PATCH_DIR: &str = "patches";

/// The pin recorded in `UPSTREAM`.
#[derive(Debug, PartialEq, Eq)]
pub struct Upstream {
    pub sha: String,
    pub url: String,
}

/// Parse `UPSTREAM`: `key=value` lines, `#` comments; `sha` (40 hex) and `url` are required.
///
/// # Errors
/// When a required key is missing or malformed.
pub fn parse_upstream(text: &str) -> Result<Upstream, String> {
    let (mut sha, mut url) = (None, None);
    for line in text.lines().map(str::trim) {
        match line.split_once('=') {
            Some(("sha", v)) => sha = Some(v.trim().to_owned()),
            Some(("url", v)) => url = Some(v.trim().to_owned()),
            _ => {}
        }
    }
    let sha = sha.ok_or("UPSTREAM has no sha= line")?;
    if sha.len() != 40 || !sha.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(format!("UPSTREAM sha= must be 40 hex digits, got {sha:?}"));
    }
    let url = url.ok_or("UPSTREAM has no url= line")?;
    if url.is_empty() {
        return Err("UPSTREAM url= is empty".to_owned());
    }
    Ok(Upstream { sha, url })
}

/// Number of `*.patch` files in `patches/`.
#[must_use]
pub fn patch_count(root: &Path) -> usize {
    fs::read_dir(root.join(PATCH_DIR)).map_or(0, |d| {
        d.filter_map(Result::ok)
            .filter(|e| e.path().extension().is_some_and(|x| x == "patch"))
            .count()
    })
}

/// Whether the port is present, and a one-line reason.
#[must_use]
pub fn status(root: &Path) -> (bool, String) {
    let pin = match fs::read_to_string(root.join(UPSTREAM_FILE)) {
        Ok(t) => parse_upstream(&t),
        Err(e) => Err(format!("cannot read {UPSTREAM_FILE}: {e}")),
    };
    let pin = match pin {
        Ok(p) => p,
        Err(e) => return (false, format!("{e}. No port checks are faked.")),
    };
    let n = patch_count(root);
    if n == 0 {
        return (
            false,
            format!("{PATCH_DIR}/ has no *.patch files. No port checks are faked."),
        );
    }
    (
        true,
        format!(
            "{n} patch(es) on upstream {} (scripts/apply-patches.sh builds {PORT_DIR}/)",
            &pin.sha[..7]
        ),
    )
}

/// Lines for stdout / `$GITHUB_OUTPUT`.
#[must_use]
pub fn output_line(present: bool) -> String {
    format!("port={present}")
}

/// Print the status and, when `github_output` is given, append `port=...` to it.
///
/// # Errors
/// When the output file cannot be written.
pub fn report(root: &Path, github_output: Option<&Path>) -> Result<bool, String> {
    let (present, reason) = status(root);
    println!("{}", output_line(present));
    println!("{reason}");
    if let Some(path) = github_output {
        let mut f = OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)
            .map_err(|e| format!("cannot open {}: {e}", path.display()))?;
        writeln!(f, "{}", output_line(present))
            .map_err(|e| format!("cannot write {}: {e}", path.display()))?;
    }
    Ok(present)
}
