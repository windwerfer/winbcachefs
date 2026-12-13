//! `cargo xtask scorecard [--check]`: generate `docs/scorecard.md` from the
//! per-area checklists in `scorecard/*.toml`.
//!
//! The checklists are the single place a status lives; the hand-written
//! docs (`docs/parity.md`, `docs/gaps.md`) link to row ids and never repeat a
//! status, so they cannot drift. `--check` (run by `cargo xtask verify` and CI)
//! fails when the generated file differs from what would be generated.

use serde::Deserialize;
use std::collections::BTreeSet;
use std::fmt::Write as _;
use std::path::Path;

/// Directory holding the checklists.
pub const DIR: &str = "scorecard";
/// The generated file.
pub const OUT: &str = "docs/scorecard.md";
/// The last phase of ROADMAP.md.
pub const LAST_PHASE: u8 = 4;

/// A row's state. A `done` row needs evidence in its note.
#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Status {
    Done,
    Partial,
    Missing,
}

impl Status {
    const fn word(self) -> &'static str {
        match self {
            Self::Done => "done",
            Self::Partial => "partial",
            Self::Missing => "missing",
        }
    }
}

/// One checklist row.
#[derive(Debug, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Item {
    pub id: String,
    pub target: String,
    pub status: Status,
    /// Roadmap phase the row belongs to.
    pub phase: u8,
    /// Gap id in `docs/gaps.md` (`G7`) that tracks the missing work.
    pub gap: Option<String>,
    /// Evidence: a command, a test name, a commit, or why it is missing.
    pub note: String,
}

/// One area, one TOML file.
#[derive(Debug, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Checklist {
    pub area: String,
    pub title: String,
    pub order: u32,
    #[serde(default)]
    pub item: Vec<Item>,
}

/// Parse one checklist file.
///
/// # Errors
/// On TOML or schema errors, naming `name`.
pub fn parse(name: &str, text: &str) -> Result<Checklist, String> {
    toml::from_str(text).map_err(|e| format!("{name}: {e}"))
}

/// What scripts/realdev.sh run records: hashes and counters per case.
const REALDEV_RESULTS: &str = "realdev-results.toml";

/// The corpus floors (crate::floors) and the recorded results live beside the
/// checklists but are measurements, not checklists.
fn is_measurements_file(name: &str) -> bool {
    crate::floors::FLOORS
        .rsplit('/')
        .next()
        .into_iter()
        .chain(
            crate::floors::RESULTS
                .iter()
                .filter_map(|r| r.rsplit('/').next()),
        )
        .chain([REALDEV_RESULTS])
        .any(|f| f == name)
}

/// Read every `scorecard/*.toml` under `root`, sorted by `order` then area.
/// The floors and results files are skipped.
///
/// # Errors
/// When the directory is unreadable or a file does not parse.
pub fn load(root: &Path) -> Result<Vec<Checklist>, String> {
    let dir = root.join(DIR);
    let entries = std::fs::read_dir(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let mut lists = Vec::new();
    for entry in entries {
        let path = entry.map_err(|e| e.to_string())?.path();
        if path.extension().and_then(|e| e.to_str()) != Some("toml") {
            continue;
        }
        let text =
            std::fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let name = path
            .file_name()
            .map_or_else(String::new, |n| n.to_string_lossy().into_owned());
        if is_measurements_file(&name) {
            continue;
        }
        lists.push(parse(&name, &text)?);
    }
    lists.sort_by(|a, b| (a.order, &a.area).cmp(&(b.order, &b.area)));
    Ok(lists)
}

fn gap_ok(g: &str) -> bool {
    g.strip_prefix('G')
        .is_some_and(|d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()))
}

/// Rule violations across all checklists: unique ids, phases 0 to [`LAST_PHASE`], no empty
/// evidence, well-formed gap references, unique areas.
#[must_use]
pub fn validate(lists: &[Checklist]) -> Vec<String> {
    let mut problems = Vec::new();
    let mut ids = BTreeSet::new();
    let mut areas = BTreeSet::new();
    for l in lists {
        if !areas.insert(l.area.as_str()) {
            problems.push(format!("area '{}' appears in two files", l.area));
        }
        for i in &l.item {
            if !ids.insert(i.id.as_str()) {
                problems.push(format!("duplicate row id {}", i.id));
            }
            if i.id.trim().is_empty() || i.target.trim().is_empty() {
                problems.push(format!(
                    "row '{}' in {} needs an id and a target",
                    i.id, l.area
                ));
            }
            if i.phase > LAST_PHASE {
                problems.push(format!(
                    "{}: phase {} is outside 0-{LAST_PHASE}",
                    i.id, i.phase
                ));
            }
            if i.note.trim().is_empty() {
                let what = if i.status == Status::Done {
                    "evidence"
                } else {
                    "a reason"
                };
                problems.push(format!("{}: the note must give {what}", i.id));
            }
            if let Some(g) = &i.gap
                && !gap_ok(g)
            {
                problems.push(format!("{}: gap '{g}' is not of the form G<number>", i.id));
            }
        }
    }
    problems
}

/// Gap ids the rows refer to that are not in `known`.
#[must_use]
pub fn unknown_gaps(lists: &[Checklist], known: &[String]) -> Vec<String> {
    let known: BTreeSet<&str> = known.iter().map(String::as_str).collect();
    let mut out = Vec::new();
    for i in lists.iter().flat_map(|l| &l.item) {
        if let Some(g) = &i.gap
            && !known.contains(g.as_str())
        {
            out.push(format!(
                "{} refers to {g}, which is not in docs/gaps.md",
                i.id
            ));
        }
    }
    out
}

fn counts(items: &[&Item]) -> (usize, usize, usize) {
    let n = |s| items.iter().filter(|i| i.status == s).count();
    (n(Status::Done), n(Status::Partial), n(Status::Missing))
}

fn cell(text: &str) -> String {
    text.replace('|', "\\|").replace('\n', " ")
}

/// The anchor GitHub gives a `## title` heading.
#[must_use]
pub fn anchor(title: &str) -> String {
    title
        .to_lowercase()
        .chars()
        .filter(|c| c.is_alphanumeric() || *c == ' ' || *c == '-')
        .map(|c| if c == ' ' { '-' } else { c })
        .collect()
}

/// The text of `docs/scorecard.md`.
#[must_use]
pub fn render(lists: &[Checklist]) -> String {
    let mut o = String::from(
        "# winbcachefs scorecard\n\nGenerated by `cargo xtask scorecard` from `scorecard/*.toml`. \
         Do not edit by hand: change the checklists and regenerate (`cargo xtask verify` and CI run \
         `cargo xtask scorecard --check`). A row is `done` only when its note names the evidence \
         (a command, a test, a commit) and the evidence is true on `main`. Statuses live only here; \
         [parity](parity.md) and [gaps](gaps.md) link to row ids.\n\n## Summary\n\n\
         | Area | Done | Partial | Missing |\n|---|---:|---:|---:|\n",
    );
    let all: Vec<&Item> = lists.iter().flat_map(|l| &l.item).collect();
    for l in lists {
        let items: Vec<&Item> = l.item.iter().collect();
        let (d, p, m) = counts(&items);
        let _ = writeln!(
            o,
            "| [{}](#{}) | {d} | {p} | {m} |",
            l.title,
            anchor(&l.title)
        );
    }
    let (d, p, m) = counts(&all);
    let _ = writeln!(o, "| **All** | **{d}** | **{p}** | **{m}** |");
    o.push_str("\n## By phase\n\n| Phase | Done | Partial | Missing |\n|---:|---:|---:|---:|\n");
    for phase in 0..=LAST_PHASE {
        let items: Vec<&Item> = all.iter().copied().filter(|i| i.phase == phase).collect();
        let (d, p, m) = counts(&items);
        let _ = writeln!(o, "| {phase} | {d} | {p} | {m} |");
    }
    for l in lists {
        let _ = write!(
            o,
            "\n## {}\n\n| Id | Phase | Target | Status | Gap | Note |\n|---|---:|---|---|---|---|\n",
            l.title
        );
        for i in &l.item {
            let gap = i
                .gap
                .as_deref()
                .map_or_else(String::new, |g| format!("[{g}](gaps.md)"));
            let _ = writeln!(
                o,
                "| {} | {} | {} | {} | {gap} | {} |",
                i.id,
                i.phase,
                cell(&i.target),
                i.status.word(),
                cell(&i.note)
            );
        }
    }
    o
}

/// Load, validate and render the scorecard under `root`.
///
/// # Errors
/// On unreadable or invalid checklists.
pub fn generate(root: &Path) -> Result<String, String> {
    let lists = load(root)?;
    let problems = validate(&lists);
    if problems.is_empty() {
        Ok(render(&lists))
    } else {
        Err(problems.join("\n"))
    }
}

/// Write `docs/scorecard.md`, or with `check` only compare it.
///
/// # Errors
/// On invalid checklists, an unwritable file, or (with `check`) a stale file.
pub fn run(root: &Path, check: bool) -> Result<(), String> {
    let text = generate(root)?;
    let out = root.join(OUT);
    if check {
        let have = match std::fs::read_to_string(&out) {
            Ok(have) => have,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => String::new(),
            Err(e) => return Err(format!("{}: {e}", out.display())),
        };
        return if have == text {
            Ok(())
        } else {
            Err(format!(
                "{OUT} is stale: run `cargo xtask scorecard` and commit it"
            ))
        };
    }
    std::fs::write(&out, text).map_err(|e| format!("{}: {e}", out.display()))
}

#[cfg(test)]
mod tests {
    #[test]
    fn measurement_files_are_not_checklists() {
        assert!(super::is_measurements_file("floors.toml"));
        assert!(super::is_measurements_file("corpus-results.toml"));
        assert!(super::is_measurements_file("hostile-results.toml"));
        assert!(super::is_measurements_file("realdev-results.toml"));
        assert!(!super::is_measurements_file("port.toml"));
    }
}
