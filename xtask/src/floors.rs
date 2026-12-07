//! Corpus floors (docs/contracts/test-images.md): `scorecard/floors.toml` holds
//! the least each corpus count may be; the recorded results
//! (`scorecard/corpus-results.toml`, `scorecard/hostile-results.toml`, written
//! by `scripts/corpus/corpus.py`) must meet every floor, and a floor never goes
//! down from one commit to the next.

use std::collections::BTreeMap;
use std::path::Path;

pub const FLOORS: &str = "scorecard/floors.toml";
pub const RESULTS: [&str; 2] = [
    "scorecard/corpus-results.toml",
    "scorecard/hostile-results.toml",
];

pub type Counts = BTreeMap<String, u64>;

/// `key = integer` lines (TOML), every value a non-negative integer.
///
/// # Errors
/// When the text is not TOML or a value is not a non-negative integer.
pub fn parse(text: &str) -> Result<Counts, String> {
    let table: toml::Table = text.parse().map_err(|e| format!("not TOML: {e}"))?;
    table
        .into_iter()
        .map(|(k, v)| match v.as_integer().map(u64::try_from) {
            Some(Ok(n)) => Ok((k, n)),
            _ => Err(format!("`{k}` must be a non-negative integer")),
        })
        .collect()
}

/// Every floor the results do not meet.
#[must_use]
pub fn unmet(floors: &Counts, results: &Counts) -> Vec<String> {
    floors
        .iter()
        .filter_map(|(k, &floor)| match results.get(k) {
            None => Some(format!(
                "floor `{k}` = {floor} has no recorded result: run scripts/corpus/corpus.py"
            )),
            Some(&got) if got < floor => Some(format!(
                "`{k}` is {got}, below its floor {floor}: fix the regression, never lower the floor"
            )),
            Some(_) => None,
        })
        .collect()
}

/// Every floor that went down, or went away, from @old to @new.
#[must_use]
pub fn lowered(old: &Counts, new: &Counts) -> Vec<String> {
    old.iter()
        .filter_map(|(k, &was)| match new.get(k) {
            None => Some(format!(
                "floor `{k}` (was {was}) was removed; floors only go up"
            )),
            Some(&now) if now < was => Some(format!(
                "floor `{k}` went down from {was} to {now}; floors only go up (NEED_MANAGER)"
            )),
            Some(_) => None,
        })
        .collect()
}

fn read(root: &Path, rel: &str) -> Result<Option<Counts>, String> {
    match std::fs::read_to_string(root.join(rel)) {
        Ok(t) => parse(&t).map(Some).map_err(|e| format!("{rel}: {e}")),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{rel}: {e}")),
    }
}

/// The floors check, against @base's floors when given (the commit before the
/// checked range). Failures, and a note of what was checked.
#[must_use]
pub fn check(root: &Path, base: Option<&str>) -> (Vec<String>, String) {
    let floors = match read(root, FLOORS) {
        Ok(Some(f)) => f,
        Ok(None) => return (Vec::new(), format!("{FLOORS} not present")),
        Err(e) => return (vec![e], String::new()),
    };
    let mut results = Counts::new();
    let mut failures = Vec::new();
    for rel in RESULTS {
        match read(root, rel) {
            Ok(Some(r)) => results.extend(r),
            Ok(None) => {}
            Err(e) => failures.push(e),
        }
    }
    failures.extend(unmet(&floors, &results));
    if let Some(base) = base {
        match at_base(root, base) {
            Ok(Some(old)) => failures.extend(lowered(&old, &floors)),
            Ok(None) => {}
            Err(e) => failures.push(format!("{FLOORS} at {base}: {e}")),
        }
    }
    let note = format!(
        "{} floor(s) met by {} recorded result(s)",
        floors.len(),
        results.len()
    );
    (failures, note)
}

/// The floors at `base`: `None` only when the file is not there.
fn at_base(root: &Path, base: &str) -> Result<Option<Counts>, String> {
    let listed = crate::git::git(root, &["ls-tree", "--name-only", base, "--", FLOORS])?;
    if listed.trim().is_empty() {
        return Ok(None);
    }
    let text = crate::git::git(root, &["show", &format!("{base}:{FLOORS}")])?;
    parse(&text).map(Some)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn counts(pairs: &[(&str, u64)]) -> Counts {
        pairs.iter().map(|&(k, v)| (k.to_string(), v)).collect()
    }

    #[test]
    fn parses_integers_only() {
        assert_eq!(parse("a = 1\nb = 0\n"), Ok(counts(&[("a", 1), ("b", 0)])));
        assert!(parse("a = -1").is_err());
        assert!(parse("a = \"x\"").is_err());
        assert!(parse("a = ").is_err());
    }

    #[test]
    fn floors_must_be_met() {
        let floors = counts(&[("images", 5), ("hash_match", 5)]);
        assert!(unmet(&floors, &counts(&[("images", 5), ("hash_match", 6)])).is_empty());
        let e = unmet(&floors, &counts(&[("images", 4)]));
        assert_eq!(e.len(), 2);
        assert!(
            e.iter()
                .any(|m| m.contains("`images` is 4, below its floor 5"))
        );
        assert!(
            e.iter()
                .any(|m| m.contains("`hash_match` = 5 has no recorded result"))
        );
    }

    #[test]
    fn floors_only_go_up() {
        let old = counts(&[("images", 5), ("hash_match", 5)]);
        assert!(lowered(&old, &counts(&[("images", 6), ("hash_match", 5)])).is_empty());
        let e = lowered(&old, &counts(&[("images", 4)]));
        assert_eq!(e.len(), 2);
        assert!(e.iter().any(|m| m.contains("went down")));
        assert!(e.iter().any(|m| m.contains("removed")));
    }

    #[test]
    fn checks_a_tree() {
        let dir = std::env::temp_dir().join(format!("xtask-floors-{}", std::process::id()));
        let sc = dir.join("scorecard");
        std::fs::create_dir_all(&sc).unwrap();
        assert!(check(&dir, None).0.is_empty());
        std::fs::write(sc.join("floors.toml"), "images = 5\nhostile_clean = 3\n").unwrap();
        std::fs::write(sc.join("corpus-results.toml"), "# x\nimages = 5\n").unwrap();
        std::fs::write(sc.join("hostile-results.toml"), "hostile_clean = 2\n").unwrap();
        let (f, _) = check(&dir, None);
        assert_eq!(f.len(), 1, "{f:?}");
        std::fs::write(sc.join("hostile-results.toml"), "hostile_clean = 3\n").unwrap();
        let (f, note) = check(&dir, None);
        assert!(f.is_empty(), "{f:?}");
        assert!(note.contains("2 floor(s)"));
        std::fs::write(sc.join("floors.toml"), "images = x\n").unwrap();
        assert_eq!(check(&dir, None).0.len(), 1);
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
