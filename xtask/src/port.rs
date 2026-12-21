//! Is the port present? The port is a patch series (`patches/`) on a pinned
//! upstream commit (`UPSTREAM`); CI port jobs run only when both exist, and
//! say so loudly when they do not. See docs/agents/layout.md. `CORPUS` pins the
//! test-image repository the same way.

use crate::files;
use std::fs;
use std::path::Path;

/// The gitignored upstream clone the patches are applied to.
pub const PORT_DIR: &str = "bcachefs-tools";

/// File recording the pinned upstream commit.
pub const UPSTREAM_FILE: &str = "UPSTREAM";

/// Directory of `git format-patch` output.
pub const PATCH_DIR: &str = "patches";

/// File recording the pinned bcachefs-test-images commit (decision 2026-12-21).
pub const CORPUS_FILE: &str = "CORPUS";

/// The pin recorded in `UPSTREAM` or `CORPUS`.
#[derive(Debug, PartialEq, Eq)]
pub struct Upstream {
    pub sha: String,
    pub url: String,
}

/// Parse the pin file `file`: `key=value` lines, `#` comments; `sha` (40 hex) and `url` are
/// required; `short`, when given, must start `sha`, and `date` must be `YYYY-MM-DD`.
///
/// # Errors
/// When a required key is missing or a key is malformed.
pub fn parse_pin(file: &str, text: &str) -> Result<Upstream, String> {
    let (mut sha, mut url, mut short, mut date) = (None, None, None, None);
    for line in text.lines().map(str::trim) {
        match line.split_once('=') {
            Some(("sha", v)) => sha = Some(v.trim().to_owned()),
            Some(("url", v)) => url = Some(v.trim().to_owned()),
            Some(("short", v)) => short = Some(v.trim().to_owned()),
            Some(("date", v)) => date = Some(v.trim().to_owned()),
            _ => {}
        }
    }
    let sha = sha.ok_or_else(|| format!("{file} has no sha= line"))?;
    if sha.len() != 40 || !sha.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(format!("{file} sha= must be 40 hex digits, got {sha:?}"));
    }
    let url = url.ok_or_else(|| format!("{file} has no url= line"))?;
    if url.is_empty() {
        return Err(format!("{file} url= is empty"));
    }
    if let Some(short) = short
        && (short.len() < 7 || !sha.starts_with(&short))
    {
        return Err(format!(
            "{file} short={short} is not the start of sha={sha}"
        ));
    }
    if let Some(date) = date
        && !is_date(&date)
    {
        return Err(format!("{file} date={date} is not YYYY-MM-DD"));
    }
    Ok(Upstream { sha, url })
}

fn is_date(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() == 10
        && b.iter().enumerate().all(|(i, c)| {
            if i == 4 || i == 7 {
                *c == b'-'
            } else {
                c.is_ascii_digit()
            }
        })
}

/// Parse `UPSTREAM` (see `parse_pin`).
///
/// # Errors
/// When a required key is missing or a key is malformed.
pub fn parse_upstream(text: &str) -> Result<Upstream, String> {
    parse_pin(UPSTREAM_FILE, text)
}

/// The bcachefs-test-images pin in `CORPUS` (see `parse_pin`); `cargo xtask verify` fails without it.
///
/// # Errors
/// When `CORPUS` cannot be read, or `parse_pin` refuses it.
pub fn corpus_pin(root: &Path) -> Result<Upstream, String> {
    let text = fs::read_to_string(root.join(CORPUS_FILE))
        .map_err(|e| format!("cannot read {CORPUS_FILE}: {e}"))?;
    parse_pin(CORPUS_FILE, &text)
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
        files::append(path, &format!("{}\n", output_line(present)))?;
    }
    Ok(present)
}
