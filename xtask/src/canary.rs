//! `cargo xtask canary-record FILE`: write the nightly canary's outcome
//! (`scripts/canary.sh`, uploaded by `.github/workflows/canary.yml` as the
//! `canary-result` artifact) into scorecard row `CANARY-1`. The job never pushes;
//! the manager downloads the artifact and runs this, so the row always says
//! which run it is from.

use std::collections::BTreeMap;
use std::path::Path;

/// The checklist file holding the row, and the row.
pub const FILE: &str = "scorecard/tooling.toml";
pub const ROW: &str = "CANARY-1";

/// What one canary run found.
#[derive(Debug, PartialEq, Eq)]
pub struct Outcome {
    pub date: String,
    pub reference: String,
    pub upstream: String,
    pub apply: String,
    pub check: String,
    pub drift: String,
}

impl Outcome {
    /// Every stage passed.
    #[must_use]
    pub fn green(&self) -> bool {
        [&self.apply, &self.check, &self.drift]
            .iter()
            .all(|s| s.as_str() == "ok")
    }

    fn note(&self) -> String {
        format!(
            "last canary run {} on upstream {} ({}): apply {}, cargo check windows-gnu {}, drift {}; \
             see the latest canary run (.github/workflows/canary.yml), recorded by cargo xtask canary-record",
            self.date, self.reference, self.upstream, self.apply, self.check, self.drift
        )
    }
}

/// Parse `scripts/canary.sh`'s `key=value` lines.
///
/// # Errors
/// A missing key or a value that is not a plain word.
pub fn parse(text: &str) -> Result<Outcome, String> {
    let kv: BTreeMap<&str, &str> = text
        .lines()
        .filter_map(|l| l.split_once('='))
        .map(|(k, v)| (k.trim(), v.trim()))
        .collect();
    let get = |k: &str| -> Result<String, String> {
        let v = kv
            .get(k)
            .ok_or_else(|| format!("canary result has no '{k}=': is it scripts/canary.sh's?"))?;
        if v.is_empty()
            || !v
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"-_./".contains(&b))
        {
            return Err(format!("canary result: '{k}={v}' is not a plain word"));
        }
        Ok((*v).to_owned())
    };
    Ok(Outcome {
        date: get("date")?,
        reference: get("ref")?,
        upstream: get("upstream")?,
        apply: get("apply")?,
        check: get("check")?,
        drift: get("drift")?,
    })
}

/// `text` (a checklist) with row `CANARY-1`'s status and note replaced.
///
/// # Errors
/// When the row, or its status or note line, is missing.
pub fn rewrite(text: &str, o: &Outcome) -> Result<String, String> {
    let status = if o.green() { "done" } else { "partial" };
    let mut out = Vec::new();
    let (mut inside, mut seen_status, mut seen_note, mut found) = (false, false, false, false);
    for line in text.lines() {
        if line.starts_with("[[item]]") {
            inside = false;
        }
        if line.trim() == format!("id = \"{ROW}\"") {
            inside = true;
            found = true;
        }
        if inside && line.starts_with("status = ") {
            out.push(format!("status = \"{status}\""));
            seen_status = true;
        } else if inside && line.starts_with("note = ") {
            out.push(format!("note = \"{}\"", o.note()));
            seen_note = true;
        } else {
            out.push(line.to_owned());
        }
    }
    if !(found && seen_status && seen_note) {
        return Err(format!(
            "{FILE}: row {ROW} with a status and a note line not found"
        ));
    }
    Ok(out.join("\n") + "\n")
}

/// Record the result file `result` into `root`'s scorecard row.
///
/// # Errors
/// An unreadable or malformed result, or a missing row.
pub fn record(root: &Path, result: &Path) -> Result<Outcome, String> {
    let text = std::fs::read_to_string(result)
        .map_err(|e| format!("cannot read {}: {e}", result.display()))?;
    let o = parse(&text)?;
    let path = root.join(FILE);
    let list = std::fs::read_to_string(&path)
        .map_err(|e| format!("cannot read {}: {e}", path.display()))?;
    let new = rewrite(&list, &o)?;
    std::fs::write(&path, new).map_err(|e| format!("cannot write {}: {e}", path.display()))?;
    Ok(o)
}

#[cfg(test)]
mod tests {
    use super::*;

    const GOOD: &str = "date=2026-12-07\nref=master\nupstream=0123456789ab\n\
                        apply=ok\ncheck=ok\ndrift=ok\n";
    const LIST: &str = "area = \"tooling\"\n\n[[item]]\nid = \"TOOL-1\"\nstatus = \"done\"\n\
                        note = \"x\"\n\n[[item]]\nid = \"CANARY-1\"\ntarget = \"t\"\n\
                        status = \"missing\"\nphase = 1\nnote = \"never run\"\n";

    #[test]
    fn a_green_run_marks_the_row_done() {
        let o = parse(GOOD).unwrap();
        assert!(o.green());
        let new = rewrite(LIST, &o).unwrap();
        assert!(new.contains("id = \"TOOL-1\"\nstatus = \"done\"\nnote = \"x\""));
        assert!(new.contains("status = \"done\"\nphase = 1\nnote = \"last canary run 2026-12-07"));
        assert!(new.contains("drift ok"));
    }

    #[test]
    fn a_failed_stage_marks_it_partial() {
        let o = parse(&GOOD.replace("check=ok", "check=fail")).unwrap();
        assert!(!o.green());
        let new = rewrite(LIST, &o).unwrap();
        assert!(new.contains("status = \"partial\""));
        assert!(new.contains("cargo check windows-gnu fail"));
    }

    #[test]
    fn malformed_results_and_missing_rows_are_errors() {
        assert!(parse("date=2026-12-07\n").unwrap_err().contains("'ref='"));
        assert!(parse(&GOOD.replace("ok\ncheck", "o\"k\ncheck")).is_err());
        let o = parse(GOOD).unwrap();
        assert!(rewrite("[[item]]\nid = \"TOOL-1\"\n", &o).is_err());
    }

    #[test]
    fn record_rewrites_the_file() {
        let dir = std::env::temp_dir().join(format!("xtask-canary-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("scorecard")).unwrap();
        std::fs::write(dir.join(FILE), LIST).unwrap();
        std::fs::write(dir.join("r.txt"), GOOD).unwrap();
        record(&dir, &dir.join("r.txt")).unwrap();
        assert!(
            std::fs::read_to_string(dir.join(FILE))
                .unwrap()
                .contains("upstream master")
        );
        assert!(record(&dir, &dir.join("absent.txt")).is_err());
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
