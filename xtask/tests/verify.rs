#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use xtask_lib::verify::{Opts, run};

fn failures(t: &common::TempDir) -> Vec<String> {
    run(t.path(), &Opts::default()).unwrap().failures
}

#[test]
fn a_clean_repo_passes() {
    let t = common::good_repo("clean");
    let report = run(
        t.path(),
        &Opts {
            phase: 1,
            range: None,
        },
    )
    .unwrap();
    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("HANDOFF top section: HANDOFF: first"))
    );
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("phase 1: port present = false"))
    );
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("checked 1 commit(s)"))
    );
}

#[test]
fn a_missing_file_and_a_bad_settings_file_fail() {
    let t = common::good_repo("missing");
    std::fs::remove_file(t.path().join("SECURITY.md")).unwrap();
    common::write(t.path(), ".claude/settings.json", "{}");
    let f = failures(&t);
    assert!(f.iter().any(|m| m.contains("SECURITY.md")), "{f:?}");
    assert!(f.iter().any(|m| m.contains("includeCoAuthoredBy")), "{f:?}");
}

#[test]
fn handoff_without_heading_fails_and_need_manager_is_noted() {
    let t = common::good_repo("handoff");
    common::write(t.path(), "HANDOFF.md", "text only\n");
    assert!(
        failures(&t)
            .iter()
            .any(|m| m.contains("HANDOFF.md must start"))
    );
    common::write(
        t.path(),
        "HANDOFF.md",
        "# HANDOFF: ask\nNEED_MANAGER: which?\n",
    );
    let report = run(t.path(), &Opts::default()).unwrap();
    assert!(report.notes.iter().any(|n| n.contains("NEED_MANAGER")));
}

#[test]
fn images_secrets_big_files_and_broken_links_fail() {
    let t = common::good_repo("tracked");
    let token = format!("{}{}", ["gh", "p_"].concat(), "z".repeat(30));
    common::write(t.path(), "disk.img", "x");
    common::write(t.path(), "notes/secret.txt", &format!("key {token}"));
    common::write(t.path(), "docs/bad.md", "[x](missing/file.md)\n");
    let big = vec![b'a'; 5 * 1024 * 1024 + 1];
    std::fs::write(t.path().join("big.bin"), big).unwrap();
    common::commit_all(t.path(), "Add bad things");
    let f = failures(&t);
    for needle in [
        "disk image tracked in git: disk.img",
        "secret-looking",
        "broken link: docs/bad.md",
        "over 5 MB: big.bin",
    ] {
        assert!(
            f.iter().any(|m| m.contains(needle)),
            "{needle} not in {f:?}"
        );
    }
}

#[test]
fn the_wrong_author_or_ai_trailer_fails_the_commit_check() {
    let t = common::good_repo("author");
    common::write(t.path(), "x.txt", "x");
    common::git(t.path(), &["add", "-A"]);
    common::git(
        t.path(),
        &[
            "-c",
            "user.name=Other",
            "-c",
            "user.email=o@example.org",
            "commit",
            "-q",
            "--author=Other <o@example.org>",
            "-m",
            "Bad\n\nCo-Authored-By: Claude <c@example.org>",
        ],
    );
    let f = failures(&t);
    assert!(
        f.iter()
            .any(|m| m.contains("author is 'Other <o@example.org>'")),
        "{f:?}"
    );
    assert!(
        f.iter().any(|m| m.contains("AI co-author trailer")),
        "{f:?}"
    );
}

#[test]
fn a_range_checks_every_commit_in_it() {
    let t = common::good_repo("range");
    common::write(t.path(), "x.txt", "x");
    common::commit_all(t.path(), "Second");
    let opts = Opts {
        phase: 0,
        range: Some("HEAD~1..HEAD".to_owned()),
    };
    assert!(
        run(t.path(), &opts)
            .unwrap()
            .notes
            .iter()
            .any(|n| n.contains("checked 1 commit(s)"))
    );
    let all = Opts {
        phase: 0,
        range: Some("HEAD".to_owned()),
    };
    assert!(
        run(t.path(), &all)
            .unwrap()
            .notes
            .iter()
            .any(|n| n.contains("checked 2 commit(s)"))
    );
}

#[test]
fn a_range_git_cannot_read_fails_the_commit_and_floor_checks() {
    let t = common::good_repo("badrange");
    common::write(t.path(), "scorecard/floors.toml", "\n");
    common::commit_all(t.path(), "Floors");
    let bad = Opts {
        phase: 0,
        range: Some("no-such-rev..HEAD".to_owned()),
    };
    let f = run(t.path(), &bad).unwrap().failures;
    assert!(f.iter().any(|m| m.starts_with("commit check: ")), "{f:?}");
    assert!(
        f.iter()
            .any(|m| m.contains("scorecard/floors.toml at no-such-rev")),
        "{f:?}"
    );
    let none = run(t.path(), &Opts::default()).unwrap();
    assert!(none.failures.is_empty(), "{:?}", none.failures);
}

#[test]
fn floors_absent_at_the_base_are_skipped_and_unreadable_ones_fail() {
    let t = common::good_repo("floorbase");
    common::write(t.path(), "scorecard/floors.toml", "\n");
    common::commit_all(t.path(), "Floors");
    let since_first = Opts {
        phase: 0,
        range: Some("HEAD~1..HEAD".to_owned()),
    };
    let f = run(t.path(), &since_first).unwrap().failures;
    assert!(f.is_empty(), "{f:?}");
    common::write(t.path(), "scorecard/floors.toml", "a = x\n");
    common::commit_all(t.path(), "Bad floors");
    common::write(t.path(), "scorecard/floors.toml", "\n");
    common::commit_all(t.path(), "Good floors");
    let f = run(t.path(), &Opts::default()).unwrap().failures;
    assert!(
        f.iter()
            .any(|m| m.contains("scorecard/floors.toml at HEAD~1")),
        "{f:?}"
    );
}

#[test]
fn a_submodule_forces_the_sonar_decision() {
    let sub = common::TempDir::new("vsub");
    common::init_repo(sub.path());
    common::write(sub.path(), "Cargo.toml", "[package]\n");
    common::commit_all(sub.path(), "sub");
    let t = common::good_repo("gitmodules");
    common::git(
        t.path(),
        &[
            "submodule",
            "add",
            "-q",
            &sub.path().to_string_lossy(),
            "bcachefs-tools",
        ],
    );
    common::commit_all(t.path(), "Add the port");
    let f = failures(&t);
    assert!(
        f.iter().any(|m| m.contains("sonar-project.properties")),
        "{f:?}"
    );
    common::write(
        t.path(),
        "sonar-project.properties",
        "sonar.exclusions=bcachefs-tools/**\n",
    );
    common::write(
        t.path(),
        "UPSTREAM",
        "sha=11c35f7035c6becab6132aaeb0d829ade1ce0101\nurl=https://x/y.git\n",
    );
    common::write(t.path(), "patches/0001-a.patch", "x\n");
    common::commit_all(t.path(), "Decide Sonar scope");
    let report = run(t.path(), &Opts::default()).unwrap();
    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("port present = true"))
    );
}

#[test]
fn outside_a_git_checkout_verify_errors() {
    let t = common::TempDir::new("nogit");
    assert!(run(t.path(), &Opts::default()).is_err());
}

#[test]
fn progress_gap_and_scorecard_problems_fail_verify() {
    let t = common::good_repo("progress");
    common::write(
        t.path(),
        "docs/gaps.md",
        &common::gaps_doc().replace("### G1. First", "### G2. Other"),
    );
    common::write(t.path(), "ROADMAP.md", "# Roadmap\n");
    common::write(
        t.path(),
        "scorecard/core.toml",
        &common::CHECKLIST.replace("G1", "G9"),
    );
    let f = failures(&t);
    assert!(
        f.iter().any(|m| m.contains("ROADMAP.md: no status line")),
        "{f:?}"
    );
    assert!(
        f.iter()
            .any(|m| m.contains("docs/gaps.md: G1 is in the summary table")),
        "{f:?}"
    );
    assert!(f.iter().any(|m| m.contains("CORE-1 refers to G9")), "{f:?}");
    assert!(
        f.iter().any(|m| m.contains("docs/scorecard.md is stale")),
        "{f:?}"
    );
}

#[test]
fn a_missing_progress_doc_or_checklist_dir_fails_verify() {
    let t = common::good_repo("noprogress");
    std::fs::remove_file(t.path().join("docs/parity.md")).unwrap();
    std::fs::remove_dir_all(t.path().join("scorecard")).unwrap();
    let f = failures(&t);
    assert!(
        f.iter()
            .any(|m| m.contains("missing progress doc: docs/parity.md")),
        "{f:?}"
    );
    assert!(f.iter().any(|m| m.starts_with("scorecard:")), "{f:?}");
}

#[test]
fn a_stale_unsafe_doc_fails_once_the_port_tree_is_there() {
    let t = common::good_repo("unsafedoc");
    let r = t.path();
    let notes = run(r, &Opts::default()).unwrap().notes;
    assert!(
        notes
            .iter()
            .any(|n| n.contains("docs/unsafe.md: not checked"))
    );
    common::write(r, "xtask/src/lib.rs", "fn x() {}\n");
    common::write(
        r,
        "bcachefs-tools/os/windows_user/a.rs",
        "unsafe fn a() {}\n",
    );
    assert!(
        failures(&t)
            .iter()
            .any(|f| f.contains("docs/unsafe.md is stale"))
    );
    xtask_lib::unsafe_doc::run(r, false).unwrap();
    let report = run(r, &Opts::default()).unwrap();
    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("docs/unsafe.md: current (1 sites, 1 without a comment)"))
    );
}

#[test]
fn a_guarded_file_naming_the_baton_fails() {
    let t = common::good_repo("baton");
    let r = t.path();
    common::write(r, "docs/agents/notes.md", "See HANDOFF.md.\n");
    common::write(r, "SECURITY.md", "# Security\n\nListed in HANDOFF.md.\n");
    common::write(r, "scorecard/note.txt", "x\nHANDOFF\n");
    common::commit_all(r, "Add notes");
    let f = failures(&t);
    assert!(
        f.iter()
            .any(|x| x.starts_with("SECURITY.md:3 names HANDOFF")),
        "{f:?}"
    );
    assert!(
        f.iter()
            .any(|x| x.starts_with("scorecard/note.txt:2 names HANDOFF")),
        "{f:?}"
    );
    assert!(
        !f.iter().any(|x| x.contains("docs/agents/notes.md")),
        "{f:?}"
    );
}

#[test]
fn a_missing_or_malformed_corpus_pin_fails() {
    let t = common::good_repo("corpus");
    let report = run(t.path(), &Opts::default()).unwrap();
    assert!(
        report
            .notes
            .iter()
            .any(|n| n.contains("CORPUS: bcachefs-test-images at 0a67790")),
        "{:?}",
        report.notes
    );
    common::write(t.path(), "CORPUS", "sha=0a67790\nurl=u\n");
    assert!(
        failures(&t)
            .iter()
            .any(|m| m.contains("CORPUS sha= must be 40 hex"))
    );
    std::fs::remove_file(t.path().join("CORPUS")).unwrap();
    assert!(
        failures(&t)
            .iter()
            .any(|m| m.contains("cannot read CORPUS"))
    );
}
