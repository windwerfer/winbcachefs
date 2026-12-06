//! `cargo xtask ci`: the local gate, the same commands CI runs.

use std::process::Command;

/// One command of the gate.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Step {
    pub name: &'static str,
    pub program: &'static str,
    pub args: Vec<&'static str>,
}

/// The gate: fmt, clippy with warnings denied, tests, the copied-module
/// drift check (a stated skip without an applied `bcachefs-tools/`).
#[must_use]
pub fn steps() -> Vec<Step> {
    vec![
        Step {
            name: "fmt",
            program: "cargo",
            args: vec!["fmt", "--all", "--", "--check"],
        },
        Step {
            name: "clippy",
            program: "cargo",
            args: vec![
                "clippy",
                "--workspace",
                "--all-targets",
                "--locked",
                "--",
                "-D",
                "warnings",
            ],
        },
        Step {
            name: "test",
            program: "cargo",
            args: vec!["test", "--workspace", "--locked"],
        },
        Step {
            name: "drift",
            program: "cargo",
            args: vec!["xtask", "drift"],
        },
    ]
}

/// Run `steps` in order through `runner`, stopping at the first failure.
/// Returns the names of the steps that passed.
///
/// # Errors
/// The first failing step's error, prefixed with what had passed.
pub fn run_steps(
    steps: &[Step],
    runner: &mut dyn FnMut(&Step) -> Result<(), String>,
) -> Result<Vec<&'static str>, String> {
    let mut passed = Vec::new();
    for step in steps {
        eprintln!(
            "\n==> {}: {} {}",
            step.name,
            step.program,
            step.args.join(" ")
        );
        runner(step).map_err(|e| format!("{} (passed so far: {})", e, passed.join(", ")))?;
        passed.push(step.name);
    }
    Ok(passed)
}

/// Run one step as a child process.
///
/// # Errors
/// When the program cannot start or exits non-zero.
pub fn exec(step: &Step) -> Result<(), String> {
    let status = Command::new(step.program)
        .args(&step.args)
        .status()
        .map_err(|e| format!("{}: cannot start {}: {e}", step.name, step.program))?;
    if status.success() {
        Ok(())
    } else {
        Err(format!("{} failed ({status})", step.name))
    }
}
