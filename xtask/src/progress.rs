//! Checks for the progress documents (ROADMAP, gaps, parity, contracts, ...):
//! every one carries a dated status line, a contract also a revision history,
//! and the gap list stays consistent with itself.

use std::collections::BTreeSet;

/// Documents that must carry the status line.
pub const PROGRESS_DOCS: &[&str] = &[
    "ROADMAP.md",
    "docs/architecture.md",
    "docs/gaps.md",
    "docs/parity.md",
    "docs/performance.md",
    "docs/hardening.md",
    "docs/contracts/README.md",
    "docs/contracts/os-backend.md",
    "docs/contracts/on-disk-format.md",
    "docs/contracts/test-images.md",
    "docs/contracts/windows-semantics.md",
    "docs/contracts/code-quality.md",
];

/// `YYYY-MM-DD` with a plausible month and day.
#[must_use]
pub fn is_date(s: &str) -> bool {
    let b = s.as_bytes();
    if !s.is_ascii() || b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return false;
    }
    let digits = |r: std::ops::Range<usize>| s[r].parse::<u32>().ok();
    match (digits(0..4), digits(5..7), digits(8..10)) {
        (Some(y), Some(m), Some(d)) => y >= 2000 && (1..=12).contains(&m) && (1..=31).contains(&d),
        _ => false,
    }
}

/// The text after `**key:**` up to the next ` · ` or the end of the line.
fn field<'a>(line: &'a str, key: &str) -> Option<&'a str> {
    let marker = format!("**{key}:**");
    let start = line.find(&marker)? + marker.len();
    let rest = line[start..].trim_start();
    Some(rest.split(" · ").next().unwrap_or(rest).trim())
}

/// Whether the document at `path` keeps a `## Revision history`: contracts
/// do, as a contract changes only with a recorded reason; the others don't.
#[must_use]
pub fn keeps_history(path: &str) -> bool {
    path.starts_with("docs/contracts/")
}

/// Problems with a progress document's status line and, with `history`, its
/// revision history.
///
/// The status line is `> **Last reviewed:** D · **Last updated:** D ·
/// **Change:** major|minor (summary)` within the first twelve lines; the
/// revision history is a table whose rows start with a date, and one row must
/// carry the `Last updated` date so a stale status line is caught.
#[must_use]
pub fn progress_doc_problems(text: &str, history: bool) -> Vec<String> {
    let mut problems = Vec::new();
    let status = text
        .lines()
        .take(12)
        .find(|l| l.starts_with("> ") && l.contains("**Last reviewed:**"));
    let mut updated = None;
    match status {
        None => problems.push(
            "no status line ('> **Last reviewed:** D · **Last updated:** D · **Change:** ...') \
             in the first 12 lines"
                .to_owned(),
        ),
        Some(line) => {
            let reviewed = field(line, "Last reviewed").filter(|d| is_date(d));
            updated = field(line, "Last updated").filter(|d| is_date(d));
            match (reviewed, updated) {
                (Some(r), Some(u)) if r > u => {
                    problems.push(format!("Last reviewed {r} is after Last updated {u}"));
                }
                (Some(_), Some(_)) => {}
                _ => problems.push("Last reviewed / Last updated must be YYYY-MM-DD".to_owned()),
            }
            let change_ok = field(line, "Change")
                .is_some_and(|c| c.starts_with("major") || c.starts_with("minor"));
            if !change_ok {
                problems.push("status line needs '**Change:** major|minor (summary)'".to_owned());
            }
        }
    }
    if !history {
        return problems;
    }
    match text.split("\n## Revision history").nth(1) {
        None => problems.push("no '## Revision history' section".to_owned()),
        Some(section) => {
            let dates: Vec<&str> = section
                .lines()
                .filter_map(|l| l.strip_prefix("| "))
                .filter_map(|l| l.split(" |").next())
                .filter(|d| is_date(d))
                .collect();
            if dates.is_empty() {
                problems
                    .push("revision history has no dated rows ('| YYYY-MM-DD | ...')".to_owned());
            } else if let Some(u) = updated
                && !dates.contains(&u)
            {
                problems.push(format!(
                    "no revision-history row dated {u} (the Last updated date)"
                ));
            }
        }
    }
    problems
}

/// Gap ids in the summary table and in `### Gn.` headings, in file order.
#[must_use]
pub fn gap_ids(text: &str) -> (Vec<String>, Vec<String>) {
    let id_of = |s: &str| {
        let digits: String = s.chars().skip(1).take_while(char::is_ascii_digit).collect();
        (s.starts_with('G') && !digits.is_empty()).then(|| format!("G{digits}"))
    };
    let mut table = Vec::new();
    let mut headings = Vec::new();
    for line in text.lines() {
        if let Some(rest) = line.strip_prefix("| ")
            && let Some(cell) = rest.split(" |").next()
            && let Some(id) = id_of(cell.trim())
            && cell.trim() == id
        {
            table.push(id);
        } else if let Some(rest) = line.strip_prefix("### ")
            && let Some(id) = id_of(rest)
            && rest[id.len()..].starts_with('.')
        {
            headings.push(id);
        }
    }
    (table, headings)
}

/// Problems with `docs/gaps.md`: ids unique, and table and headings agree.
#[must_use]
pub fn gaps_problems(text: &str) -> Vec<String> {
    let (table, headings) = gap_ids(text);
    let mut problems = Vec::new();
    for (what, ids) in [("summary table", &table), ("headings", &headings)] {
        let unique: BTreeSet<_> = ids.iter().collect();
        if unique.len() != ids.len() {
            problems.push(format!("duplicate gap id in the {what}"));
        }
    }
    let (t, h): (BTreeSet<_>, BTreeSet<_>) = (table.iter().collect(), headings.iter().collect());
    for id in t.difference(&h) {
        problems.push(format!(
            "{id} is in the summary table but has no '### {id}.' entry"
        ));
    }
    for id in h.difference(&t) {
        problems.push(format!(
            "{id} has an entry but is missing from the summary table"
        ));
    }
    if t.is_empty() {
        problems.push("no gaps listed".to_owned());
    }
    problems
}
