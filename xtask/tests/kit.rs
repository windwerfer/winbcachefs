#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use xtask_lib::kit::{Outcome, SCRIPT, classify, run};
use xtask_lib::verify;

#[test]
fn exit_codes_say_passed_skipped_or_failed() {
    assert_eq!(
        classify(Some(0), "units ok\nkit harness: passed\n\n", "noise\n"),
        Outcome::Passed("kit harness: passed".into())
    );
    assert_eq!(
        classify(Some(77), "kit harness skipped: no pwsh\n", "late stderr\n"),
        Outcome::Skipped("kit harness skipped: no pwsh".into())
    );
    assert_eq!(
        classify(Some(0), "", ""),
        Outcome::Passed("(no output)".into())
    );
    let Outcome::Failed(text) = classify(Some(1), "a\nkit harness FAILED: x\n", "err\n") else {
        panic!("exit 1 is a failure");
    };
    assert!(text.starts_with(&format!("{SCRIPT}: exit 1\n")), "{text}");
    assert!(text.ends_with("a\nkit harness FAILED: x\nerr"), "{text}");
    let Outcome::Failed(text) = classify(None, "", "") else {
        panic!("a signal is a failure");
    };
    assert!(text.contains("killed by a signal"), "{text}");
}

#[test]
fn a_failure_shows_only_the_last_lines() {
    let out: String = (1..=50).map(|i| format!("line {i}\n")).collect();
    let Outcome::Failed(text) = classify(Some(2), &out, "") else {
        panic!("exit 2 is a failure");
    };
    assert!(!text.contains("line 30\n"), "{text}");
    assert!(
        text.contains("line 31\n") && text.ends_with("line 50"),
        "{text}"
    );
}

fn with_script(tag: &str, body: &str) -> common::TempDir {
    let t = common::TempDir::new(tag);
    common::write(t.path(), SCRIPT, body);
    t
}

#[test]
fn run_takes_the_scripts_exit_code_and_output() {
    let t = common::TempDir::new("kitnone");
    assert_eq!(run(t.path()), None);
    let t = with_script("kitok", "echo kit harness: fine\n");
    assert_eq!(
        run(t.path()),
        Some(Outcome::Passed("kit harness: fine".into()))
    );
    let t = with_script("kitskip", "echo kit harness skipped: no pwsh; exit 77\n");
    assert_eq!(
        run(t.path()),
        Some(Outcome::Skipped("kit harness skipped: no pwsh".into()))
    );
    let t = with_script("kitcwd", "[ -f scripts/real/harness/check.sh ] || exit 9\n");
    assert!(matches!(run(t.path()), Some(Outcome::Passed(_))));
}

#[test]
fn verify_fails_on_a_failed_harness_and_notes_a_skip() {
    let t = common::good_repo("kitfail");
    let opts = verify::Opts::default();
    let report = verify::run(t.path(), &opts).unwrap();
    assert!(
        report
            .notes
            .iter()
            .any(|n| n == &format!("kit harness: no {SCRIPT}")),
        "{:?}",
        report.notes
    );
    common::write(
        t.path(),
        SCRIPT,
        "echo kit harness FAILED: self-test >&2; exit 1\n",
    );
    let report = verify::run(t.path(), &opts).unwrap();
    assert!(
        report
            .failures
            .iter()
            .any(|f| f.contains("exit 1") && f.contains("kit harness FAILED: self-test")),
        "{:?}",
        report.failures
    );
    common::write(
        t.path(),
        SCRIPT,
        "echo kit harness skipped: no Wine; exit 77\n",
    );
    let report = verify::run(t.path(), &opts).unwrap();
    assert!(
        !report.failures.iter().any(|f| f.contains(SCRIPT)),
        "{:?}",
        report.failures
    );
    assert!(
        report
            .notes
            .iter()
            .any(|n| n == "kit harness skipped: no Wine")
    );
}
