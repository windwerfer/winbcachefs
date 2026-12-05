//! Counts `unsafe` sites in Rust sources and reports the ones a change adds.
//! A site runs from the `unsafe` keyword to the end of its block or
//! statement; an `unsafe fn` counts whole. Report-only: nothing here fails CI.

use crate::git;
use std::collections::HashMap;
use std::fmt::Write as _;
use std::fs;
use std::path::Path;

/// Default directories whose unsafe code is reported.
pub const DEFAULT_DIRS: &[&str] = &["xtask", "bcachefs-tools/os/windows_user"];

/// One `unsafe` site.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Site {
    pub file: String,
    pub line: usize,
    pub lines: usize,
    pub snippet: String,
}

/// Replace comments, string literals and char literals with spaces
/// (newlines kept), so keyword and brace scans only see code.
#[must_use]
pub fn blank_non_code(src: &str) -> Vec<char> {
    let c: Vec<char> = src.chars().collect();
    let mut out = c.clone();
    let mut i = 0;
    while i < c.len() {
        let end = literal_end(&c, i);
        if let Some(end) = end {
            for slot in out.iter_mut().take(end).skip(i) {
                if *slot != '\n' {
                    *slot = ' ';
                }
            }
            i = end;
        } else {
            i += 1;
        }
    }
    out
}

fn is_ident(ch: char) -> bool {
    ch.is_alphanumeric() || ch == '_'
}

/// If a comment or literal starts at `i`, the index just past it.
fn literal_end(c: &[char], i: usize) -> Option<usize> {
    let at = |k: usize| c.get(k).copied();
    match c.get(i)? {
        '/' if at(i + 1) == Some('/') => Some(
            c[i..]
                .iter()
                .position(|&x| x == '\n')
                .map_or(c.len(), |p| i + p),
        ),
        '/' if at(i + 1) == Some('*') => Some(block_comment_end(c, i)),
        '"' => Some(string_end(c, i + 1)),
        'r' if raw_string_start(c, i) => Some(raw_string_end(c, i)),
        '\'' => char_literal_end(c, i),
        _ => None,
    }
}

fn block_comment_end(c: &[char], start: usize) -> usize {
    let mut depth = 0usize;
    let mut i = start;
    while i < c.len() {
        if c[i] == '/' && c.get(i + 1) == Some(&'*') {
            depth += 1;
            i += 2;
        } else if c[i] == '*' && c.get(i + 1) == Some(&'/') {
            depth = depth.saturating_sub(1);
            i += 2;
            if depth == 0 {
                return i;
            }
        } else {
            i += 1;
        }
    }
    c.len()
}

fn string_end(c: &[char], mut i: usize) -> usize {
    while i < c.len() {
        match c[i] {
            '\\' => i += 2,
            '"' => return i + 1,
            _ => i += 1,
        }
    }
    c.len()
}

fn raw_string_start(c: &[char], i: usize) -> bool {
    let prev_ok =
        i == 0 || !is_ident(c[i - 1]) || (c[i - 1] == 'b' && (i < 2 || !is_ident(c[i - 2])));
    if !prev_ok {
        return false;
    }
    let mut k = i + 1;
    while c.get(k) == Some(&'#') {
        k += 1;
    }
    c.get(k) == Some(&'"')
}

fn raw_string_end(c: &[char], i: usize) -> usize {
    let mut k = i + 1;
    let mut hashes = 0;
    while c.get(k) == Some(&'#') {
        hashes += 1;
        k += 1;
    }
    k += 1;
    while k < c.len() {
        if c[k] == '"' && (0..hashes).all(|h| c.get(k + 1 + h) == Some(&'#')) {
            return k + 1 + hashes;
        }
        k += 1;
    }
    c.len()
}

/// `'x'` and `'\n'` are char literals; `'a` is a lifetime.
fn char_literal_end(c: &[char], i: usize) -> Option<usize> {
    match (c.get(i + 1), c.get(i + 2)) {
        (Some('\\'), _) => {
            let close = c.get(i + 3..)?.iter().position(|&x| x == '\'')?;
            Some(i + 3 + close + 1)
        }
        (Some(ch), Some('\'')) if *ch != '\'' => Some(i + 3),
        _ => None,
    }
}

/// Index just past the end of the site that starts after `from` (the keyword).
fn site_end(code: &[char], from: usize) -> usize {
    let (mut braces, mut parens) = (0usize, 0usize);
    let mut started = false;
    for (k, &ch) in code.iter().enumerate().skip(from) {
        match ch {
            '(' | '[' => parens += 1,
            ')' | ']' => parens = parens.saturating_sub(1),
            '{' => {
                braces += 1;
                started = true;
            }
            '}' => {
                braces = braces.saturating_sub(1);
                if started && braces == 0 {
                    return k + 1;
                }
            }
            ';' if !started && parens == 0 => return k + 1,
            _ => {}
        }
    }
    code.len()
}

/// All unsafe sites in one source file.
#[must_use]
pub fn scan_source(file: &str, src: &str) -> Vec<Site> {
    let code = blank_non_code(src);
    let lines: Vec<&str> = src.lines().collect();
    let mut line_of = Vec::with_capacity(code.len() + 1);
    let mut line = 1usize;
    for &ch in &code {
        line_of.push(line);
        if ch == '\n' {
            line += 1;
        }
    }
    line_of.push(line);
    let mut sites = Vec::new();
    let mut i = 0;
    while i < code.len() {
        if !is_ident(code[i]) || (i > 0 && is_ident(code[i - 1])) {
            i += 1;
            continue;
        }
        let start = i;
        while i < code.len() && is_ident(code[i]) {
            i += 1;
        }
        if code[start..i].iter().collect::<String>() != "unsafe" {
            continue;
        }
        let end = site_end(&code, i);
        let first = line_of[start];
        let last = line_of[end.saturating_sub(1).min(code.len())];
        let snippet = lines.get(first - 1).map_or("", |l| l.trim());
        sites.push(Site {
            file: file.to_owned(),
            line: first,
            lines: last - first + 1,
            snippet: snippet.chars().take(70).collect(),
        });
        i = end;
    }
    sites
}

/// Rust files under `dir` (recursive, `target` skipped), sorted.
///
/// # Errors
/// When a directory cannot be read.
pub fn rust_files(dir: &Path) -> Result<Vec<std::path::PathBuf>, String> {
    let mut found = Vec::new();
    let mut stack = vec![dir.to_path_buf()];
    while let Some(d) = stack.pop() {
        let rd = fs::read_dir(&d).map_err(|e| format!("cannot read {}: {e}", d.display()))?;
        for entry in rd.flatten() {
            let p = entry.path();
            if p.is_dir() {
                if p.file_name().is_some_and(|n| n != "target" && n != ".git") {
                    stack.push(p);
                }
            } else if p.extension().is_some_and(|e| e == "rs") {
                found.push(p);
            }
        }
    }
    found.sort();
    Ok(found)
}

/// Unsafe sites of every Rust file under `root/dir`, files named relative to `root`.
///
/// # Errors
/// When the directory or a file cannot be read.
pub fn scan_dir(root: &Path, dir: &str) -> Result<Vec<Site>, String> {
    let mut sites = Vec::new();
    for path in rust_files(&root.join(dir))? {
        let text = fs::read_to_string(&path)
            .map_err(|e| format!("cannot read {}: {e}", path.display()))?;
        let rel = path.strip_prefix(root).unwrap_or(&path);
        let name = rel.to_string_lossy().replace('\\', "/");
        sites.extend(scan_source(&name, &text));
    }
    Ok(sites)
}

/// Where `dir` lives at `base`: the repository to read from, the revision and
/// the path inside it. A directory below a gitlink reads from the submodule.
fn resolve_base(
    root: &Path,
    base: &str,
    dir: &str,
) -> Option<(std::path::PathBuf, String, String)> {
    let parts: Vec<&str> = dir.split('/').filter(|p| !p.is_empty()).collect();
    for n in 1..=parts.len() {
        let prefix = parts[..n].join("/");
        let line = git::git(root, &["ls-tree", base, "--", &prefix]).ok()?;
        if let Some(rest) = line.strip_prefix("160000 commit ") {
            let sha = rest.split_whitespace().next()?.to_owned();
            let sub = root.join(&prefix);
            return git::rev_exists(&sub, &sha).then(|| (sub, sha, parts[n..].join("/")));
        }
    }
    Some((root.to_path_buf(), base.to_owned(), dir.to_owned()))
}

/// Unsafe sites of `dir` as of `base`; `None` when there is no baseline.
#[must_use]
pub fn scan_base(root: &Path, base: &str, dir: &str) -> Option<Vec<Site>> {
    if !git::rev_exists(root, base) {
        return None;
    }
    let (repo, rev, inner) = resolve_base(root, base, dir)?;
    let mut args = vec!["ls-tree", "-r", "--name-only", rev.as_str()];
    if !inner.is_empty() {
        args.extend(["--", inner.as_str()]);
    }
    let listing = git::git(&repo, &args).ok()?;
    let display_prefix = dir.trim_end_matches('/');
    let strip = if inner.is_empty() { "" } else { inner.as_str() };
    let mut sites = Vec::new();
    for path in listing.lines().filter(|p| p.ends_with(".rs")) {
        let text = git::git(&repo, &["show", &format!("{rev}:{path}")]).ok()?;
        let tail = path
            .strip_prefix(strip)
            .unwrap_or(path)
            .trim_start_matches('/');
        let name = if tail.is_empty() {
            display_prefix.to_owned()
        } else {
            format!("{display_prefix}/{tail}")
        };
        sites.extend(scan_source(&name, &text));
    }
    Some(sites)
}

/// Sites in `head` that `base` does not have (matched by file and snippet,
/// so moving code inside a file is not "new").
#[must_use]
pub fn new_sites<'a>(head: &'a [Site], base: &[Site]) -> Vec<&'a Site> {
    let mut budget: HashMap<(&str, &str), usize> = HashMap::new();
    for s in base {
        *budget
            .entry((s.file.as_str(), s.snippet.as_str()))
            .or_default() += 1;
    }
    head.iter()
        .filter(
            |s| match budget.get_mut(&(s.file.as_str(), s.snippet.as_str())) {
                Some(n) if *n > 0 => {
                    *n -= 1;
                    false
                }
                _ => true,
            },
        )
        .collect()
}

/// Total lines of unsafe code.
#[must_use]
pub fn total_lines(sites: &[Site]) -> usize {
    sites.iter().map(|s| s.lines).sum()
}

/// GitHub annotation for a new site.
#[must_use]
pub fn annotation(site: &Site) -> String {
    format!(
        "::notice file={},line={}::new unsafe site ({} lines): {}",
        site.file, site.line, site.lines, site.snippet
    )
}

/// Markdown for the job summary.
#[must_use]
pub fn render_summary(head: &[Site], base: Option<&[Site]>, scanned: &[String]) -> String {
    let mut s = String::from("## Unsafe report\n\n");
    let _ = writeln!(s, "Scanned: {}\n", scanned.join(", "));
    let _ = writeln!(
        s,
        "Unsafe lines now: **{}** in {} sites.\n",
        total_lines(head),
        head.len()
    );
    let Some(base) = base else {
        s.push_str("No baseline revision available: only the current count is reported.\n");
        return s;
    };
    let added = new_sites(head, base);
    let before = total_lines(base);
    let _ = writeln!(s, "Baseline: {before} lines in {} sites.\n", base.len());
    if added.is_empty() {
        s.push_str("No new unsafe sites.\n");
        return s;
    }
    s.push_str("| File | Line | Lines | Site |\n|---|---|---|---|\n");
    for site in added {
        let snippet = site.snippet.replace('|', "\\|");
        let _ = writeln!(
            s,
            "| {} | {} | {} | `{snippet}` |",
            site.file, site.line, site.lines
        );
    }
    s.push_str("\nEvery new site needs an owner-visible reason in HANDOFF.md.\n");
    s
}
