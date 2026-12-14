//! Writing the files xtask generates or adds to.

use std::fs::{self, OpenOptions};
use std::io::{ErrorKind, Write as _};
use std::path::Path;

/// Write `text` to `name` under `root`, or with `check` only compare them.
///
/// # Errors
/// When the file cannot be read or written, or (with `check`) is stale or missing;
/// `command` is what regenerates it.
pub fn write_or_check(
    root: &Path,
    name: &str,
    text: &str,
    check: bool,
    command: &str,
) -> Result<(), String> {
    let path = root.join(name);
    let have = match fs::read_to_string(&path) {
        Ok(have) => have,
        Err(e) if e.kind() == ErrorKind::NotFound => String::new(),
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    if have == text {
        return Ok(());
    }
    if check {
        return Err(format!("{name} is stale: run `{command}` and commit it"));
    }
    fs::write(&path, text).map_err(|e| format!("{}: {e}", path.display()))
}

/// Append `text` to the file at `path`, as GitHub's `$GITHUB_*` files want it.
///
/// # Errors
/// When the file cannot be opened or written.
pub fn append(path: &Path, text: &str) -> Result<(), String> {
    let mut f = OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .map_err(|e| format!("cannot open {}: {e}", path.display()))?;
    f.write_all(text.as_bytes())
        .map_err(|e| format!("cannot write {}: {e}", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_generated_file_is_stale_until_written() {
        let dir = std::env::temp_dir().join(format!("xtask-files-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let run = |text, check| write_or_check(&dir, "out.md", text, check, "cargo xtask gen");
        assert!(run("a\n", true).unwrap_err().contains("cargo xtask gen"));
        run("a\n", false).unwrap();
        run("a\n", true).unwrap();
        assert!(run("b\n", true).is_err());
        append(&dir.join("out.md"), "b\n").unwrap();
        run("a\nb\n", true).unwrap();
        fs::remove_dir_all(&dir).unwrap();
    }
}
