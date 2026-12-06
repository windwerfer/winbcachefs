#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use xtask_lib::scorecard::{
    Status, anchor, generate, load, parse, render, run, unknown_gaps, validate,
};

fn list(extra: &str) -> xtask_lib::scorecard::Checklist {
    parse("t.toml", &format!("{}{extra}", common::CHECKLIST)).unwrap()
}

#[test]
fn a_checklist_parses_and_unknown_keys_are_rejected() {
    let l = list("");
    assert_eq!(l.item[0].status, Status::Missing);
    assert_eq!(l.item[0].gap.as_deref(), Some("G1"));
    let err = parse(
        "t.toml",
        "area = \"a\"\ntitle = \"A\"\norder = 1\nbogus = 1\n",
    )
    .unwrap_err();
    assert!(err.starts_with("t.toml:"), "{err}");
    assert!(parse("t.toml", "area = \"a\"").is_err());
}

#[test]
fn validation_reports_every_rule() {
    let extra = "\n[[item]]\nid = \"CORE-1\"\ntarget = \"\"\nstatus = \"done\"\nphase = 9\ngap = \"7\"\nnote = \" \"\n";
    let mut lists = vec![list(extra)];
    lists.push(list(""));
    let p = validate(&lists).join("\n");
    for needle in [
        "appears in two files",
        "duplicate row id CORE-1",
        "needs an id and a target",
        "outside 0-5",
        "must give evidence",
        "not of the form G<number>",
    ] {
        assert!(p.contains(needle), "{needle} not in {p}");
    }
    let missing = list(
        "\n[[item]]\nid = \"X\"\ntarget = \"t\"\nstatus = \"partial\"\nphase = 1\nnote = \"\"\n",
    );
    assert!(
        validate(&[missing])
            .join("\n")
            .contains("must give a reason")
    );
}

#[test]
fn unknown_gap_references_are_reported() {
    let l = list("");
    assert!(unknown_gaps(&[list("")], &["G1".to_owned()]).is_empty());
    let u = unknown_gaps(&[l], &["G2".to_owned()]);
    assert!(u[0].contains("CORE-1 refers to G1"), "{u:?}");
}

#[test]
fn rendering_counts_escapes_and_links() {
    let extra = "\n[[item]]\nid = \"CORE-2\"\ntarget = \"a | b\"\nstatus = \"done\"\nphase = 2\nnote = \"line\\none\"\n";
    let out = render(&[list(extra)]);
    assert!(out.contains("| [Core](#core) | 1 | 0 | 1 |"), "{out}");
    assert!(out.contains("| **All** | **1** | **0** | **1** |"));
    assert!(out.contains("| 2 | 1 | 0 | 0 |"));
    assert!(out.contains("| CORE-1 | 0 | The thing | missing | [G1](gaps.md) | not started |"));
    assert!(out.contains("a \\| b") && out.contains("line one"));
    assert_eq!(anchor("Read path (phase 1)"), "read-path-phase-1");
}

#[test]
fn run_writes_then_checks_and_detects_staleness() {
    let t = common::good_repo("scorecard");
    run(t.path(), true).unwrap();
    std::fs::write(t.path().join("docs/scorecard.md"), "old").unwrap();
    assert!(run(t.path(), true).unwrap_err().contains("stale"));
    run(t.path(), false).unwrap();
    run(t.path(), true).unwrap();
    assert!(generate(t.path()).unwrap().contains("CORE-1"));
}

#[test]
fn load_sorts_by_order_skips_other_files_and_reports_errors() {
    let t = common::good_repo("load");
    common::write(
        t.path(),
        "scorecard/a.toml",
        "area = \"a\"\ntitle = \"A\"\norder = 0\n",
    );
    common::write(t.path(), "scorecard/notes.txt", "ignored");
    let lists = load(t.path()).unwrap();
    assert_eq!(
        lists.iter().map(|l| l.area.as_str()).collect::<Vec<_>>(),
        ["a", "stage-gates", "core"]
    );
    common::write(t.path(), "scorecard/bad.toml", "area = ");
    assert!(load(t.path()).unwrap_err().starts_with("bad.toml"));
    common::write(
        t.path(),
        "scorecard/bad.toml",
        "area = \"b\"\ntitle = \"B\"\norder = 2\n[[item]]\nid = \"CORE-1\"\ntarget = \"t\"\nstatus = \"done\"\nphase = 0\nnote = \"n\"\n",
    );
    assert!(generate(t.path()).unwrap_err().contains("duplicate row id"));
    let empty = common::TempDir::new("noscore");
    assert!(load(empty.path()).is_err());
}
