//! Argument parsing and dispatch for `cargo xtask`.

use crate::{
    canary, ci, files, port, repo_root, reused, roadmap, scorecard, unsafe_doc, unsafe_scan, verify,
};
use std::path::{Path, PathBuf};

const USAGE: &str = "usage: cargo xtask <command>\n  \
ci                                  fmt, clippy -D warnings, tests\n  \
canary-record FILE                  write a canary run's result (artifact) into row CANARY-1\n  \
verify [--phase N] [--range A..B]   repository hygiene gates\n  \
scorecard [--check]                 regenerate docs/scorecard.md (or check it is current)\n  \
roadmap [--check]                   regenerate ROADMAP.md's stage-gate table (or check it)\n  \
reused OLD NEW                      upstream's changes to the files the port reuses or follows\n  \
unsafe-report [--base-dir DIR] [--dir DIR]...  report unsafe sites (never fails)\n  \
unsafe-report --write | --check     regenerate docs/unsafe.md (or check it is current)\n  \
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
        Some("scorecard") => cmd_generated("scorecard", rest, |check| scorecard::run(root, check)),
        Some("roadmap") => cmd_generated("roadmap", rest, |check| roadmap::run(root, check)),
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
        Some("reused") => match rest {
            [old, new] => cmd_reused(root, old, new),
            _ => Err(format!("usage: cargo xtask reused OLD NEW\n{USAGE}")),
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

/// A command that generates a file, or with `--check` says whether it is current.
fn cmd_generated(
    name: &str,
    args: &[String],
    generate: impl Fn(bool) -> Result<(), String>,
) -> Result<(), String> {
    let check = match args {
        [] => false,
        [flag] if flag == "--check" => true,
        _ => return Err(format!("usage: cargo xtask {name} [--check]\n{USAGE}")),
    };
    generate(check)?;
    println!("{name}: {}", if check { "current" } else { "written" });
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
    pub base: Option<PathBuf>,
    pub dirs: Vec<String>,
    /// `--write` (false) or `--check` (true): the generated `docs/unsafe.md`.
    pub doc: Option<bool>,
}

/// Parse `unsafe-report` options.
///
/// # Errors
/// On an unknown flag or a missing value, or `--write`/`--check` with any
/// other option.
pub fn parse_unsafe(args: &[String]) -> Result<UnsafeOpts, String> {
    if let [flag] = args
        && (flag == "--write" || flag == "--check")
    {
        return Ok(UnsafeOpts {
            doc: Some(flag == "--check"),
            ..UnsafeOpts::default()
        });
    }
    let mut opts = UnsafeOpts::default();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--base-dir" => opts.base = Some(flag_value(args, i, "--base-dir")?.into()),
            "--dir" => opts.dirs.push(flag_value(args, i, "--dir")?.to_owned()),
            "--write" | "--check" => {
                return Err(format!("{} takes no other option\n{USAGE}", args[i]));
            }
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
    if let Some(b) = opts.base.as_deref().filter(|b| !b.is_dir()) {
        return Err(format!(
            "unsafe-report: --base-dir {} is not a directory (a checkout of the base, scripts/unsafe-report.sh)",
            b.display()
        ));
    }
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
        if let (Some(base_root), Some(acc)) = (opts.base.as_deref(), base.as_mut()) {
            acc.extend(unsafe_scan::scan_base(base_root, &dir)?);
        }
        scanned.push(dir);
    }
    Ok((head, base, scanned))
}

fn cmd_reused(root: &Path, old: &str, new: &str) -> Result<(), String> {
    let target_dir = std::env::var_os("CARGO_TARGET_DIR").map(PathBuf::from);
    let text = reused::run(root, target_dir.as_deref(), old, new)?;
    print!("{text}");
    match std::env::var_os("GITHUB_STEP_SUMMARY") {
        Some(summary) => files::append(Path::new(&summary), &text),
        None => Ok(()),
    }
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
    if let Some(check) = opts.doc {
        let sites = unsafe_doc::run(root, check)?;
        let state = if check { "current" } else { "written" };
        let text = format!("{}: {state} ({} sites)\n", unsafe_doc::FILE, sites.len());
        print!("{text}");
        return Ok(text);
    }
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
        files::append(path, &text)?;
    }
    Ok(text)
}
