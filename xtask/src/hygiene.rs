//! Pure repository-hygiene checks. Each takes text or paths and returns
//! findings, so the gates are testable without a git checkout.

use std::path::{Path, PathBuf};

use crate::git::Commit;

/// The identity agents commit under (AGENTS.md §4).
pub const REQUIRED_AUTHOR: &str = "Thomas Barth <windwerfer@gmail.com>";

/// Every author the commit check accepts (docs/agents/decisions.md, 2026-12-13).
pub const IDENTITIES: &[&str] = &[
    REQUIRED_AUTHOR,
    // the owner's commits by hand
    "windwerfer <windwerfer@gmail.com>",
    // its own pull-request commits are dependency bumps, not agent work
    "dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
];

/// Files every checkout must have.
pub const REQUIRED_FILES: &[&str] = &[
    "AGENTS.md",
    "CLAUDE.md",
    "LICENSE",
    "README.md",
    "SECURITY.md",
    "HANDOFF.md",
    "docs/agents/decisions.md",
    "docs/agents/glossary.md",
    "docs/agents/layout.md",
    ".claude/settings.json",
    "docs/scorecard.md",
];

/// Extensions that must never be tracked (disk images belong outside git).
pub const FORBIDDEN_EXTENSIONS: &[&str] = &["img", "qcow2", "iso", "vhd", "vhdx", "vmdk"];

/// Largest tracked file, in bytes.
pub const MAX_TRACKED_BYTES: u64 = 5 * 1024 * 1024;

/// Required paths that do not exist under `root`.
#[must_use]
pub fn missing_files(root: &Path, required: &[&str]) -> Vec<String> {
    required
        .iter()
        .filter(|f| !root.join(f).is_file())
        .map(|f| (*f).to_owned())
        .collect()
}

/// `.claude/settings.json` must switch Claude Code's co-author trailer off.
///
/// # Errors
/// When the key is absent or not `false`.
pub fn check_settings(json: &str) -> Result<(), String> {
    let compact: String = json.chars().filter(|c| !c.is_whitespace()).collect();
    if compact.contains("\"includeCoAuthoredBy\":false") {
        Ok(())
    } else {
        Err(".claude/settings.json must set \"includeCoAuthoredBy\": false".to_owned())
    }
}

/// What the top of HANDOFF.md says.
#[derive(Debug, PartialEq, Eq)]
pub struct Handoff {
    /// The newest section asks the manager for a decision.
    pub need_manager: bool,
    /// Text of the first heading.
    pub title: String,
}

/// HANDOFF.md must start with a `# ` heading; its newest section is the top one.
///
/// # Errors
/// When the first non-empty line is not a level-1 heading.
pub fn check_handoff(text: &str) -> Result<Handoff, String> {
    let first = text.lines().find(|l| !l.trim().is_empty());
    let Some(title) = first.and_then(|l| l.strip_prefix("# ")) else {
        return Err("HANDOFF.md must start with a '# ' heading (newest section on top)".to_owned());
    };
    let top = text.split("\n# ").next().unwrap_or(text);
    Ok(Handoff {
        need_manager: top.contains("NEED_MANAGER"),
        title: title.trim().to_owned(),
    })
}

/// Relative markdown link targets (`](path)`) outside fenced code blocks,
/// with fragments and queries stripped. External URLs and anchors are skipped.
#[must_use]
pub fn link_targets(markdown: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut in_fence = false;
    for line in markdown.lines() {
        if line.trim_start().starts_with("```") {
            in_fence = !in_fence;
            continue;
        }
        if in_fence {
            continue;
        }
        collect_links(line, &mut out);
    }
    out
}

fn collect_links(line: &str, out: &mut Vec<String>) {
    let mut rest = line;
    while let Some(i) = rest.find("](") {
        let after = &rest[i + 2..];
        let Some(end) = after.find(')') else { break };
        let raw = after[..end].split_whitespace().next().unwrap_or("");
        let target = raw.split(['#', '?']).next().unwrap_or("");
        let external = raw.contains("://") || raw.starts_with("mailto:");
        if !target.is_empty() && !external {
            out.push(target.to_owned());
        }
        rest = &after[end..];
    }
}

/// Link targets in `markdown` (a file at `file`, relative to `root`) that do
/// not exist, as `file -> target` strings. `exists` is injected for tests.
pub fn broken_links(file: &Path, markdown: &str, exists: &dyn Fn(&Path) -> bool) -> Vec<String> {
    let dir = file.parent().map_or_else(PathBuf::new, Path::to_path_buf);
    link_targets(markdown)
        .into_iter()
        .filter(|t| !exists(&dir.join(t)))
        .map(|t| format!("{} -> {t}", file.display()))
        .collect()
}

/// A token-looking string, built from pieces so this file never matches itself.
fn secret_prefixes() -> Vec<(String, usize)> {
    vec![
        (["gh", "p_"].concat(), 20),
        (["gh", "o_"].concat(), 20),
        (["github", "_pat_"].concat(), 20),
        (["sk-", "ant-"].concat(), 20),
    ]
}

/// Names of secret patterns found in `text` (empty when clean).
#[must_use]
pub fn secret_hits(text: &str) -> Vec<String> {
    let mut hits = Vec::new();
    for (prefix, min_tail) in secret_prefixes() {
        for (i, _) in text.match_indices(&prefix) {
            let tail = text[i + prefix.len()..]
                .chars()
                .take_while(|c| c.is_ascii_alphanumeric() || *c == '_' || *c == '-')
                .count();
            if tail >= min_tail {
                hits.push(prefix.clone());
                break;
            }
        }
    }
    let begin = ["-----BEGIN", " "].concat();
    if text
        .lines()
        .any(|l| l.contains(&begin) && l.contains("PRIVATE KEY-----"))
    {
        hits.push("private key block".to_owned());
    }
    hits
}

/// True when the path has a forbidden disk-image extension.
#[must_use]
pub fn forbidden_extension(path: &str) -> bool {
    Path::new(path)
        .extension()
        .and_then(|e| e.to_str())
        .is_some_and(|e| FORBIDDEN_EXTENSIONS.contains(&e.to_ascii_lowercase().as_str()))
}

/// Files that must not name the session baton (decision 2026-12-19, point 5): the public
/// documents, `docs/` outside `docs/agents/` (with the contracts and `docs/scorecard.md`),
/// the scorecard, and the unsafe scan and its generated list.
#[must_use]
pub fn baton_guarded(path: &str) -> bool {
    matches!(
        path,
        "README.md"
            | "ROADMAP.md"
            | "SECURITY.md"
            | "xtask/src/unsafe_scan.rs"
            | "xtask/src/unsafe_doc.rs"
    ) || path.starts_with("scorecard/")
        || (path.starts_with("docs/") && !path.starts_with("docs/agents/"))
}

/// Line numbers (1-based) of `text` that name `HANDOFF`.
#[must_use]
pub fn baton_lines(text: &str) -> Vec<usize> {
    text.lines()
        .enumerate()
        .filter(|(_, l)| l.contains("HANDOFF"))
        .map(|(i, _)| i + 1)
        .collect()
}

/// Problems with a commit's author or message.
#[must_use]
pub fn commit_violations(commit: &Commit) -> Vec<String> {
    let mut v = Vec::new();
    let Commit {
        author, message, ..
    } = commit;
    if !IDENTITIES.contains(&author.as_str()) {
        v.push(format!(
            "author is '{author}', expected '{REQUIRED_AUTHOR}'"
        ));
    }
    const AI: &[&str] = &[
        "claude",
        "anthropic",
        "gpt",
        "openai",
        "copilot",
        "cursor",
        "gemini",
        "grok",
    ];
    for line in message.lines() {
        let l = line.to_ascii_lowercase();
        if l.starts_with("co-authored-by:") && AI.iter().any(|a| l.contains(a)) {
            v.push(format!("AI co-author trailer: {line}"));
        }
        if l.contains("generated with") {
            v.push(format!("AI attribution line: {line}"));
        }
    }
    v
}

/// When the repo has submodules, the Sonar scope must have been revisited.
///
/// # Errors
/// When `.gitmodules` exists but `sonar-project.properties` never mentions
/// `bcachefs-tools`.
pub fn sonar_scope_ok(has_gitmodules: bool, sonar_props: &str) -> Result<(), String> {
    if has_gitmodules && !sonar_props.contains("bcachefs-tools") {
        return Err(
            "bcachefs-tools was added as a submodule but sonar-project.properties does not \
             mention it: decide the SonarCloud scope (docs/agents/layout.md)"
                .to_owned(),
        );
    }
    Ok(())
}
