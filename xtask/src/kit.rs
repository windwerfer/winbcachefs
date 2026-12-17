//! The real-Windows kit's PowerShell, tested on every `cargo xtask verify`: runs
//! `scripts/real/harness/check.sh` (docs/real-windows-test.md, "How the kit is
//! tested here"), which exits 0 when it passed and 77 when it skipped, its
//! reason on the last line.

use std::path::Path;
use std::process::Command;

/// The harness, from the repository root.
pub const SCRIPT: &str = "scripts/real/harness/check.sh";

/// The harness's exit code for "skipped", as automake's test drivers use it.
pub const SKIPPED: i32 = 77;

/// Lines of a failed run's output shown in the verify report.
const SHOWN: usize = 20;

/// What one harness run says.
#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    /// Passed: its last line.
    Passed(String),
    /// Skipped: its last line, the reason.
    Skipped(String),
    /// Failed: the exit status and the end of its output.
    Failed(String),
}

fn last_line(output: &str) -> String {
    output
        .lines()
        .rev()
        .find(|l| !l.trim().is_empty())
        .unwrap_or("(no output)")
        .trim()
        .to_owned()
}

/// The outcome of a run that exited with `code` (`None`: killed by a signal)
/// after printing `stdout` and `stderr`.
#[must_use]
pub fn classify(code: Option<i32>, stdout: &str, stderr: &str) -> Outcome {
    match code {
        Some(0) => Outcome::Passed(last_line(stdout)),
        Some(SKIPPED) => Outcome::Skipped(last_line(stdout)),
        _ => {
            let lines: Vec<&str> = stdout.lines().chain(stderr.lines()).collect();
            let skip = lines.len().saturating_sub(SHOWN);
            let tail = lines.into_iter().skip(skip).collect::<Vec<_>>().join("\n");
            let status =
                code.map_or_else(|| "killed by a signal".to_owned(), |c| format!("exit {c}"));
            Outcome::Failed(format!("{SCRIPT}: {status}\n{tail}"))
        }
    }
}

/// Run the harness in `root`; `None` when `root` has no harness.
#[must_use]
pub fn run(root: &Path) -> Option<Outcome> {
    let script = root.join(SCRIPT);
    if !script.is_file() {
        return None;
    }
    Some(
        match Command::new("bash").arg(&script).current_dir(root).output() {
            Ok(out) => classify(
                out.status.code(),
                &String::from_utf8_lossy(&out.stdout),
                &String::from_utf8_lossy(&out.stderr),
            ),
            Err(e) => Outcome::Failed(format!("{SCRIPT}: cannot run bash: {e}")),
        },
    )
}
