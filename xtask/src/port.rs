//! Is the bcachefs-tools port tree present? CI jobs for the port run only
//! when it is, and say so loudly when they do not.

use std::fs::OpenOptions;
use std::io::Write as _;
use std::path::Path;

/// Where the port lives (a submodule of the fork branch, see docs/agents/layout.md).
pub const PORT_DIR: &str = "bcachefs-tools";

/// Whether the port is present, and a one-line reason.
#[must_use]
pub fn status(root: &Path) -> (bool, String) {
    if root.join(PORT_DIR).join("Cargo.toml").is_file() {
        (true, format!("{PORT_DIR}/Cargo.toml found"))
    } else {
        (
            false,
            format!(
                "{PORT_DIR}/ is not present; add the fork as a submodule \
                 (docs/agents/layout.md). No port checks are faked."
            ),
        )
    }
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
