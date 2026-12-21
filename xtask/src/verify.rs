//! `cargo xtask verify`: repository hygiene gates run after every session.

use crate::{floors, git, hygiene, kit, port, progress, roadmap, scorecard, unsafe_doc};
use std::fs;
use std::path::Path;

/// Options of `verify`.
#[derive(Debug, Default, Clone)]
pub struct Opts {
    pub phase: u32,
    pub range: Option<String>,
}

/// Failures stop the gate; notes are information for the manager.
#[derive(Debug, Default)]
pub struct Report {
    pub failures: Vec<String>,
    pub notes: Vec<String>,
}

impl Report {
    fn fail(&mut self, msg: impl Into<String>) {
        self.failures.push(msg.into());
    }
    fn note(&mut self, msg: impl Into<String>) {
        self.notes.push(msg.into());
    }
}

fn read(root: &Path, rel: &str) -> Option<String> {
    fs::read_to_string(root.join(rel)).ok()
}

fn check_docs(root: &Path, report: &mut Report) {
    for f in hygiene::missing_files(root, hygiene::REQUIRED_FILES) {
        report.fail(format!("missing required file: {f}"));
    }
    if let Some(s) = read(root, ".claude/settings.json")
        && let Err(e) = hygiene::check_settings(&s)
    {
        report.fail(e);
    }
    match read(root, "HANDOFF.md").map(|t| hygiene::check_handoff(&t)) {
        Some(Ok(h)) => {
            report.note(format!("HANDOFF top section: {}", h.title));
            if h.need_manager {
                report.note("HANDOFF top section asks for NEED_MANAGER: pause the loop");
            }
        }
        Some(Err(e)) => report.fail(e),
        None => {}
    }
    let sonar = read(root, "sonar-project.properties").unwrap_or_default();
    if let Err(e) = hygiene::sonar_scope_ok(root.join(".gitmodules").is_file(), &sonar) {
        report.fail(e);
    }
}

/// Progress docs carry a dated status line; the gap list is consistent; the
/// scorecard checklists are valid, refer only to real gaps, and the generated
/// `docs/scorecard.md` and ROADMAP stage-gate table are current.
fn check_progress(root: &Path, report: &mut Report) {
    for f in progress::PROGRESS_DOCS {
        if let Some(text) = read(root, f) {
            for p in progress::progress_doc_problems(&text, progress::keeps_history(f)) {
                report.fail(format!("{f}: {p}"));
            }
        } else {
            report.fail(format!("missing progress doc: {f}"));
        }
    }
    let gaps = read(root, "docs/gaps.md").unwrap_or_default();
    for p in progress::gaps_problems(&gaps) {
        report.fail(format!("docs/gaps.md: {p}"));
    }
    match scorecard::load(root) {
        Err(e) => report.fail(format!("scorecard: {e}")),
        Ok(lists) => {
            for p in scorecard::validate(&lists) {
                report.fail(format!("scorecard: {p}"));
            }
            let (_, gap_ids) = progress::gap_ids(&gaps);
            for p in scorecard::unknown_gaps(&lists, &gap_ids) {
                report.fail(format!("scorecard: {p}"));
            }
            let rows: usize = lists.iter().map(|l| l.item.len()).sum();
            report.note(format!("scorecard: {rows} rows in {} areas", lists.len()));
        }
    }
    if let Err(e) = scorecard::run(root, true) {
        report.fail(format!("scorecard: {e}"));
    }
    if let Err(e) = roadmap::run(root, true) {
        report.fail(format!("roadmap: {e}"));
    }
}

/// `docs/unsafe.md` is current, when the port tree it is made from is there.
fn check_unsafe_doc(root: &Path, report: &mut Report) {
    let missing = unsafe_doc::missing_dirs(root);
    if !missing.is_empty() {
        report.note(format!(
            "{}: not checked, no {} (scripts/apply-patches.sh)",
            unsafe_doc::FILE,
            missing.join(", ")
        ));
        return;
    }
    match unsafe_doc::run(root, true) {
        Ok(sites) => report.note(format!(
            "{}: current ({} sites, {} without a comment)",
            unsafe_doc::FILE,
            sites.len(),
            sites.iter().filter(|s| !s.commented).count()
        )),
        Err(e) => report.fail(e),
    }
}

fn markdown_files(tracked: &[String]) -> impl Iterator<Item = &String> {
    tracked
        .iter()
        .filter(|f| f.ends_with(".md") && !f.starts_with("bcachefs-tools/"))
}

fn check_tracked(root: &Path, tracked: &[String], report: &mut Report) {
    for f in tracked {
        if hygiene::forbidden_extension(f) {
            report.fail(format!("disk image tracked in git: {f}"));
        }
        let path = root.join(f);
        let Ok(meta) = fs::metadata(&path) else {
            continue;
        };
        if !meta.is_file() {
            continue;
        }
        if meta.len() > hygiene::MAX_TRACKED_BYTES {
            report.fail(format!("tracked file over 5 MB: {f}"));
            continue;
        }
        if let Ok(text) = fs::read_to_string(&path) {
            for hit in hygiene::secret_hits(&text) {
                report.fail(format!("secret-looking string ({hit}) in {f}"));
            }
            if hygiene::baton_guarded(f) {
                for line in hygiene::baton_lines(&text) {
                    report.fail(format!(
                        "{f}:{line} names HANDOFF; point at the record in docs/ (decision 2026-12-19)"
                    ));
                }
            }
        }
    }
    let exists = |p: &Path| root.join(p).exists();
    for f in markdown_files(tracked) {
        if let Some(text) = read(root, f) {
            for b in hygiene::broken_links(Path::new(f), &text, &exists) {
                report.fail(format!("broken link: {b}"));
            }
        }
    }
}

fn check_commits(root: &Path, range: Option<&str>, report: &mut Report) {
    match git::commits(root, range) {
        Ok(commits) => {
            report.note(format!("checked {} commit(s)", commits.len()));
            for c in commits {
                for v in hygiene::commit_violations(&c) {
                    report.fail(format!("commit {}: {v}", &c.sha[..c.sha.len().min(10)]));
                }
            }
        }
        Err(e) if range.is_some() => report.fail(format!("commit check: {e}")),
        Err(e) => report.note(format!("commit check skipped: {e}")),
    }
}

/// Corpus results meet their floors, and no floor went down since the commit
/// before the checked range (or the previous commit, if there is one).
fn check_floors(root: &Path, range: Option<&str>, report: &mut Report) {
    let base = match range.and_then(|r| r.split_once("..")) {
        Some((a, _)) => Some(a.to_string()),
        None => git::rev_exists(root, "HEAD~1").then(|| "HEAD~1".to_string()),
    };
    let (failures, note) = floors::check(root, base.as_deref());
    for f in failures {
        report.fail(format!("floors: {f}"));
    }
    report.note(format!("floors: {note}"));
}

/// The real-Windows kit's PowerShell (`kit::SCRIPT`): a failure fails the gate,
/// a pass or a skip is a note that says which.
fn check_kit(root: &Path, report: &mut Report) {
    match kit::run(root) {
        None => report.note(format!("kit harness: no {}", kit::SCRIPT)),
        Some(kit::Outcome::Passed(line) | kit::Outcome::Skipped(line)) => report.note(line),
        Some(kit::Outcome::Failed(text)) => report.fail(text),
    }
}

/// Run all hygiene gates.
///
/// # Errors
/// When the tracked-file list cannot be read (not a git checkout).
pub fn run(root: &Path, opts: &Opts) -> Result<Report, String> {
    let mut report = Report::default();
    let tracked = git::tracked_files(root)?;
    check_docs(root, &mut report);
    check_progress(root, &mut report);
    check_unsafe_doc(root, &mut report);
    check_tracked(root, &tracked, &mut report);
    check_commits(root, opts.range.as_deref(), &mut report);
    check_floors(root, opts.range.as_deref(), &mut report);
    check_kit(root, &mut report);
    match port::corpus_pin(root) {
        Ok(pin) => report.note(format!(
            "{}: bcachefs-test-images at {}",
            port::CORPUS_FILE,
            &pin.sha[..7]
        )),
        Err(e) => report.fail(e),
    }
    let (present, reason) = port::status(root);
    report.note(format!(
        "phase {}: port present = {present} ({reason})",
        opts.phase
    ));
    Ok(report)
}
