//! Argument parsing and dispatch for `cargo xtask`.

use crate::{canary, ci, drift, port, repo_root, scorecard, unsafe_scan, verify};
use std::fs::OpenOptions;
use std::io::Write as _;
use std::path::{Path, PathBuf};

const USAGE: &str = "usage: cargo xtask <command>\n  \
ci                                  fmt, clippy -D warnings, tests, drift\n  \
drift [--require] [--tree DIR]      windows_user's copied modules still equal linux_user's\n  \
canary-record FILE                  write a canary run's result (artifact) into row CANARY-1\n  \
verify [--phase N] [--range A..B]   repository hygiene gates\n  \
scorecard [--check]                 regenerate docs/scorecard.md (or check it is current)\n  \
unsafe-report [--base REF] [--dir DIR]...  report unsafe sites (never fails)\n  \
port-status                         is bcachefs-tools/ present? (writes $GITHUB_OUTPUT)";

/// Run the command in `args` against the real repository root.
///
/// # Errors
/// A usage error or the failure of the command.
pub fn run(args: &[String]) -> Result<(), String> {
    run_in(&repo_root(), args)
}

/// Run the command in `args` against `root`.
///
/// # Errors
/// A usage error or the failure of the command.
pub fn run_in(root: &Path, args: &[String]) -> Result<(), String> {
    let rest = args.get(1..).unwrap_or_default();
    match args.first().map(String::as_str) {
        Some("ci") => ci::run_steps(&ci::steps(), &mut ci::exec).map(|_| ()),
        Some("verify") => cmd_verify(root, rest),
        Some("scorecard") => cmd_scorecard(root, rest),
        Some("drift") => cmd_drift(root, rest),
        Some("canary-record") => match rest {
            [file] => canary::record(root, Path::new(file)).map(|o| {
                println!(
                    "canary-record: {} {}: {}",
                    canary::ROW,
                    o.date,
                    if o.green() { "green" } else { "red" }
                );
            }),
            _ => Err(format!("usage: cargo xtask canary-record FILE\n{USAGE}")),
        },
        Some("unsafe-report") => cmd_unsafe(root, rest),
        Some("port-status") => {
            let out = std::env::var_os("GITHUB_OUTPUT").map(PathBuf::from);
            port::report(root, out.as_deref()).map(|_| ())
        }
        _ => Err(USAGE.to_owned()),
    }
}

/// The value after `flag`, or an error when it is missing.
fn flag_value<'a>(args: &'a [String], i: usize, flag: &str) -> Result<&'a str, String> {
    args.get(i + 1)
        .map(String::as_str)
        .ok_or_else(|| format!("{flag} needs a value\n{USAGE}"))
}

/// Parse `verify` options.
///
/// # Errors
/// On an unknown flag, a missing value or a non-numeric phase.
pub fn parse_verify(args: &[String]) -> Result<verify::Opts, String> {
    let mut opts = verify::Opts::default();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--phase" => {
                let v = flag_value(args, i, "--phase")?;
                opts.phase = v.parse().map_err(|_| format!("bad phase '{v}'"))?;
                i += 2;
            }
            "--range" => {
                opts.range = Some(flag_value(args, i, "--range")?.to_owned());
                i += 2;
            }
            other => return Err(format!("unknown option '{other}'\n{USAGE}")),
        }
    }
    Ok(opts)
}

fn cmd_scorecard(root: &Path, args: &[String]) -> Result<(), String> {
    let check = match args {
        [] => false,
        [flag] if flag == "--check" => true,
        _ => return Err(format!("usage: cargo xtask scorecard [--check]\n{USAGE}")),
    };
    scorecard::run(root, check)?;
    println!("scorecard: {}", if check { "current" } else { "written" });
    Ok(())
}

fn cmd_drift(root: &Path, args: &[String]) -> Result<(), String> {
    let mut tree = root.join("bcachefs-tools");
    let mut require = false;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--require" => require = true,
            "--tree" => {
                tree = PathBuf::from(flag_value(args, i, "--tree")?);
                i += 1;
            }
            other => return Err(format!("unknown option '{other}'\n{USAGE}")),
        }
        i += 1;
    }
    for n in drift::run(&tree, require)? {
        println!("drift: {n}");
    }
    Ok(())
}

fn cmd_verify(root: &Path, args: &[String]) -> Result<(), String> {
    let opts = parse_verify(args)?;
    let report = verify::run(root, &opts)?;
    for n in &report.notes {
        println!("verify: {n}");
    }
    for f in &report.failures {
        eprintln!("verify: FAIL {f}");
    }
    if report.failures.is_empty() {
        println!("verify: ok");
        Ok(())
    } else {
        Err(format!("{} hygiene check(s) failed", report.failures.len()))
    }
}

/// Options of `unsafe-report`.
#[derive(Debug, Default, PartialEq, Eq)]
pub struct UnsafeOpts {
    pub base: Option<String>,
    pub dirs: Vec<String>,
}

/// Parse `unsafe-report` options.
///
/// # Errors
/// On an unknown flag or a missing value.
pub fn parse_unsafe(args: &[String]) -> Result<UnsafeOpts, String> {
    let mut opts = UnsafeOpts::default();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--base" => opts.base = Some(flag_value(args, i, "--base")?.to_owned()),
            "--dir" => opts.dirs.push(flag_value(args, i, "--dir")?.to_owned()),
            other => return Err(format!("unknown option '{other}'\n{USAGE}")),
        }
        i += 2;
    }
    Ok(opts)
}

type Scan = (
    Vec<unsafe_scan::Site>,
    Option<Vec<unsafe_scan::Site>>,
    Vec<String>,
);

/// Scan the directories that exist; returns head sites, optional baseline, scanned names.
fn collect(root: &Path, opts: &UnsafeOpts) -> Result<Scan, String> {
    let dirs: Vec<String> = if opts.dirs.is_empty() {
        unsafe_scan::DEFAULT_DIRS
            .iter()
            .map(|d| (*d).to_owned())
            .collect()
    } else {
        opts.dirs.clone()
    };
    let (mut head, mut base, mut scanned) = (
        Vec::new(),
        opts.base.as_ref().map(|_| Vec::new()),
        Vec::new(),
    );
    for dir in dirs {
        if !root.join(&dir).is_dir() {
            println!("unsafe-report: {dir} does not exist, skipped");
            continue;
        }
        head.extend(unsafe_scan::scan_dir(root, &dir)?);
        scanned.push(dir.clone());
        if let (Some(rev), Some(acc)) = (opts.base.as_deref(), base.as_mut()) {
            match unsafe_scan::scan_base(root, rev, &dir) {
                Some(sites) => acc.extend(sites),
                None => {
                    println!("unsafe-report: no baseline for {dir} at {rev}");
                    base = None;
                }
            }
        }
    }
    Ok((head, base, scanned))
}

fn cmd_unsafe(root: &Path, args: &[String]) -> Result<(), String> {
    let summary = std::env::var_os("GITHUB_STEP_SUMMARY").map(PathBuf::from);
    unsafe_report(root, args, summary.as_deref()).map(|_| ())
}

/// Print the unsafe report; append the Markdown summary to `summary` when given.
///
/// # Errors
/// On bad options or unreadable files. Finding unsafe code is never an error.
pub fn unsafe_report(
    root: &Path,
    args: &[String],
    summary: Option<&Path>,
) -> Result<String, String> {
    let opts = parse_unsafe(args)?;
    let (head, base, scanned) = collect(root, &opts)?;
    for s in &head {
        println!("{}:{}  {} lines  {}", s.file, s.line, s.lines, s.snippet);
    }
    println!("TOTAL {}", unsafe_scan::total_lines(&head));
    if let Some(b) = &base {
        for s in unsafe_scan::new_sites(&head, b) {
            println!("{}", unsafe_scan::annotation(s));
        }
    }
    let text = unsafe_scan::render_summary(&head, base.as_deref(), &scanned);
    if let Some(path) = summary {
        append(path, &text)?;
    }
    Ok(text)
}

fn append(path: &Path, text: &str) -> Result<(), String> {
    let mut f = OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .map_err(|e| format!("cannot open {}: {e}", path.display()))?;
    f.write_all(text.as_bytes())
        .map_err(|e| format!("cannot write {}: {e}", path.display()))
}
