#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use xtask_lib::progress::{gap_ids, gaps_problems, is_date, keeps_history, progress_doc_problems};

#[test]
fn dates_are_strict() {
    assert!(is_date("2026-12-05"));
    for bad in [
        "2026-13-01",
        "2026-12-32",
        "26-12-05",
        "2026/12/05",
        "2026-1a-05",
        "1999-01-01",
        "２０２６-12-05",
        "",
    ] {
        assert!(!is_date(bad), "{bad}");
    }
}

#[test]
fn a_good_doc_has_no_problems() {
    assert_eq!(
        progress_doc_problems(common::PROGRESS, true),
        Vec::<String>::new()
    );
}

#[test]
fn a_missing_status_line_and_history_are_reported() {
    let p = progress_doc_problems("# Doc\n\nBody.\n", true);
    assert!(p.iter().any(|m| m.contains("no status line")), "{p:?}");
    assert!(p.iter().any(|m| m.contains("Revision history")), "{p:?}");
}

#[test]
fn only_contracts_keep_a_revision_history() {
    assert!(keeps_history("docs/contracts/os-backend.md"));
    assert!(!keeps_history("ROADMAP.md"));
    let status_only = common::PROGRESS
        .split("\n## Revision history")
        .next()
        .unwrap();
    assert_eq!(
        progress_doc_problems(status_only, false),
        Vec::<String>::new()
    );
    assert!(!progress_doc_problems(status_only, true).is_empty());
}

#[test]
fn bad_dates_order_and_change_are_reported() {
    let text = common::PROGRESS.replace(
        "**Last reviewed:** 2026-12-05",
        "**Last reviewed:** 2026-12-06",
    );
    assert!(
        progress_doc_problems(&text, true)
            .iter()
            .any(|m| m.contains("after Last updated"))
    );
    let text = common::PROGRESS.replace("**Last updated:** 2026-12-05", "**Last updated:** soon");
    assert!(
        progress_doc_problems(&text, true)
            .iter()
            .any(|m| m.contains("YYYY-MM-DD"))
    );
    let text = common::PROGRESS.replace("**Change:** minor", "**Change:** tiny");
    assert!(
        progress_doc_problems(&text, true)
            .iter()
            .any(|m| m.contains("major|minor"))
    );
}

#[test]
fn a_stale_status_line_is_caught_by_the_history() {
    let text = common::PROGRESS.replace("| 2026-12-05 | minor |", "| 2026-12-01 | minor |");
    assert!(
        progress_doc_problems(&text, true)
            .iter()
            .any(|m| m.contains("no revision-history row dated 2026-12-05"))
    );
    let text = common::PROGRESS.replace("| 2026-12-05 | minor | test |\n", "");
    assert!(
        progress_doc_problems(&text, true)
            .iter()
            .any(|m| m.contains("no dated rows"))
    );
}

#[test]
fn gap_ids_are_read_from_table_and_headings() {
    let (t, h) = gap_ids(&common::gaps_doc());
    assert_eq!((t, h), (vec!["G1".to_owned()], vec!["G1".to_owned()]));
    assert!(gaps_problems(&common::gaps_doc()).is_empty());
}

#[test]
fn gap_list_inconsistencies_are_reported() {
    let text = "| G1 | a |\n| G2 | b |\n### G1. a\n### G3. c\n### G3. dup\n";
    let p = gaps_problems(text);
    assert!(
        p.iter().any(|m| m.contains("G2 is in the summary table")),
        "{p:?}"
    );
    assert!(p.iter().any(|m| m.contains("G3 has an entry")), "{p:?}");
    assert!(
        p.iter()
            .any(|m| m.contains("duplicate gap id in the headings")),
        "{p:?}"
    );
    assert!(
        gaps_problems("nothing")
            .iter()
            .any(|m| m.contains("no gaps"))
    );
    assert!(
        gap_ids("| Gx | no |\n### Gx. no\n| G1x | no |\n### G1 no dot\n")
            .0
            .is_empty()
    );
}
