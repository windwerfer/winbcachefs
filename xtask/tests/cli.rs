#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use std::fs;
use xtask_lib::{ci, cli, port};

fn s(items: &[&str]) -> Vec<String> {
    items.iter().map(|i| (*i).to_owned()).collect()
}

#[test]
fn unknown_or_missing_command_prints_usage() {
    let t = common::TempDir::new("usage");
    for args in [s(&[]), s(&["bogus"])] {
        let err = cli::run_in(t.path(), &args).unwrap_err();
        assert!(err.starts_with("usage: cargo xtask"));
    }
}

#[test]
fn verify_options_parse() {
    let o = cli::parse_verify(&s(&["--phase", "2", "--range", "a..b"])).unwrap();
    assert_eq!((o.phase, o.range.as_deref()), (2, Some("a..b")));
    assert_eq!(cli::parse_verify(&[]).unwrap().phase, 0);
    for bad in [
        s(&["--phase"]),
        s(&["--phase", "x"]),
        s(&["--range"]),
        s(&["--nope"]),
    ] {
        assert!(cli::parse_verify(&bad).is_err(), "{bad:?}");
    }
}

#[test]
fn scorecard_command_writes_checks_and_rejects_bad_flags() {
    let t = common::good_repo("cmdscore");
    cli::run_in(t.path(), &s(&["scorecard", "--check"])).unwrap();
    std::fs::write(t.path().join("docs/scorecard.md"), "old").unwrap();
    assert!(cli::run_in(t.path(), &s(&["scorecard", "--check"])).is_err());
    cli::run_in(t.path(), &s(&["scorecard"])).unwrap();
    cli::run_in(t.path(), &s(&["scorecard", "--check"])).unwrap();
    assert!(cli::run_in(t.path(), &s(&["scorecard", "--bad"])).is_err());
    assert!(cli::run_in(t.path(), &s(&["scorecard", "--check", "x"])).is_err());
}

#[test]
fn roadmap_command_writes_checks_and_rejects_bad_flags() {
    let t = common::good_repo("cli-roadmap");
    cli::run_in(t.path(), &s(&["roadmap", "--check"])).unwrap();
    std::fs::write(
        t.path().join("ROADMAP.md"),
        format!(
            "{}\nstale\n",
            common::ROADMAP_MARKERS.replace("\n", "\nold row\n")
        ),
    )
    .unwrap();
    assert!(cli::run_in(t.path(), &s(&["roadmap", "--check"])).is_err());
    cli::run_in(t.path(), &s(&["roadmap"])).unwrap();
    cli::run_in(t.path(), &s(&["roadmap", "--check"])).unwrap();
    assert!(cli::run_in(t.path(), &s(&["roadmap", "--bad"])).is_err());
}

#[test]
fn unsafe_options_parse() {
    let o = cli::parse_unsafe(&s(&["--base-dir", "/b", "--dir", "a", "--dir", "b"])).unwrap();
    assert_eq!(o.base.as_deref(), Some(std::path::Path::new("/b")));
    assert_eq!(o.dirs, s(&["a", "b"]));
    assert_eq!(o.doc, None);
    assert_eq!(
        cli::parse_unsafe(&s(&["--write"])).unwrap().doc,
        Some(false)
    );
    assert_eq!(cli::parse_unsafe(&s(&["--check"])).unwrap().doc, Some(true));
    for bad in [
        s(&["--write", "--check"]),
        s(&["--dir", "a", "--write"]),
        s(&["--check", "--dir", "a"]),
        s(&["--base-dir"]),
        s(&["--base", "main"]),
        s(&["--dir"]),
        s(&["--what"]),
    ] {
        assert!(cli::parse_unsafe(&bad).is_err(), "{bad:?}");
    }
}

#[test]
fn verify_command_succeeds_on_a_clean_repo_and_fails_on_a_dirty_one() {
    let t = common::good_repo("cmdverify");
    cli::run_in(t.path(), &s(&["verify", "--phase", "0"])).unwrap();
    fs::remove_file(t.path().join("LICENSE")).unwrap();
    let err = cli::run_in(t.path(), &s(&["verify"])).unwrap_err();
    assert!(err.contains("hygiene check(s) failed"));
    assert!(cli::run_in(t.path(), &s(&["verify", "--bad"])).is_err());
}

#[test]
fn unsafe_report_writes_a_summary_and_never_fails_on_findings() {
    let base = common::TempDir::new("cmdunsafebase");
    common::write(base.path(), "port/a.rs", "unsafe fn a() {}\n");
    let t = common::TempDir::new("cmdunsafe");
    let r = t.path();
    common::write(r, "port/a.rs", "unsafe fn a() {}\n");
    common::write(r, "port/b.rs", "unsafe fn b() {}\n");
    let summary = r.join("summary.md");
    let base_dir = base.path().to_string_lossy().into_owned();
    let text = cli::unsafe_report(
        r,
        &s(&["--dir", "port", "--dir", "absent", "--base-dir", &base_dir]),
        Some(&summary),
    )
    .unwrap();
    assert!(text.contains("| port/b.rs | 1 | 1 |"), "{text}");
    assert!(
        fs::read_to_string(&summary)
            .unwrap()
            .contains("## Unsafe report")
    );
    assert!(
        cli::unsafe_report(
            r,
            &s(&["--dir", "port", "--base-dir", "/no/such/dir"]),
            None
        )
        .is_err()
    );
    let plain = cli::unsafe_report(r, &s(&["--dir", "port"]), None).unwrap();
    assert!(plain.contains("No baseline checkout given"));
    assert!(plain.contains("Unsafe lines now: **2**"));
    cli::run_in(r, &s(&["unsafe-report", "--dir", "port"])).unwrap();
    assert!(cli::unsafe_report(r, &s(&["--bogus"]), None).is_err());
    assert!(cli::run_in(r, &s(&["unsafe-report", "--write"])).is_err());
    common::write(r, "xtask/a.rs", "fn a() {}\n");
    common::write(
        r,
        "bcachefs-tools/os/windows_user/a.rs",
        "unsafe fn a() {}\n",
    );
    let check = s(&["unsafe-report", "--check"]);
    assert!(cli::run_in(r, &check).is_err());
    let written = cli::unsafe_report(r, &s(&["--write"]), None).unwrap();
    assert_eq!(written, "docs/unsafe.md: written (1 sites)\n");
    cli::run_in(r, &check).unwrap();
}

#[test]
fn port_status_follows_the_presence_of_the_port_tree() {
    let t = common::TempDir::new("port");
    let (present, reason) = port::status(t.path());
    assert!(!present);
    assert!(reason.contains("No port checks are faked"));
    let sha = "11c35f7035c6becab6132aaeb0d829ade1ce0101";
    common::write(
        t.path(),
        "UPSTREAM",
        &format!("sha={sha}\nurl=https://example.org/x.git\n"),
    );
    let (present, reason) = port::status(t.path());
    assert!(!present && reason.contains("no *.patch"), "{reason}");
    common::write(t.path(), "patches/0001-a.patch", "x\n");
    common::write(t.path(), "patches/README", "not a patch\n");
    assert_eq!(port::patch_count(t.path()), 1);
    let (present, reason) = port::status(t.path());
    assert!(present && reason.contains("11c35f7"), "{reason}");
    assert_eq!(port::output_line(true), "port=true");

    let out = t.path().join("gh-output");
    assert!(port::report(t.path(), Some(&out)).unwrap());
    assert_eq!(fs::read_to_string(&out).unwrap(), "port=true\n");
    assert!(port::report(t.path(), None).unwrap());
    assert!(port::report(t.path(), Some(&t.path().join("no/such/dir/out"))).is_err());
    cli::run_in(t.path(), &s(&["port-status"])).unwrap();
}

#[test]
fn canary_record_needs_one_file() {
    let t = common::TempDir::new("canary");
    assert!(cli::run_in(t.path(), &s(&["canary-record"])).is_err());
    assert!(cli::run_in(t.path(), &s(&["canary-record", "absent.txt"])).is_err());
}

#[test]
fn the_gate_runs_fmt_clippy_and_test_in_order() {
    let steps = ci::steps();
    let names: Vec<_> = steps.iter().map(|x| x.name).collect();
    assert_eq!(names, ["fmt", "clippy", "test"]);
    assert!(steps[1].args.contains(&"-D"));
}

#[test]
fn steps_stop_at_the_first_failure() {
    let steps = ci::steps();
    let mut seen = Vec::new();
    let mut runner = |step: &ci::Step| {
        seen.push(step.name);
        if step.name == "clippy" {
            Err("clippy failed".to_owned())
        } else {
            Ok(())
        }
    };
    let err = ci::run_steps(&steps, &mut runner).unwrap_err();
    assert!(err.contains("clippy failed") && err.contains("passed so far: fmt"));
    assert_eq!(seen, ["fmt", "clippy"]);
    let mut ok = |_: &ci::Step| Ok(());
    assert_eq!(
        ci::run_steps(&steps, &mut ok).unwrap(),
        ["fmt", "clippy", "test"]
    );
}

#[test]
fn exec_reports_success_failure_and_missing_programs() {
    let step = |program, args| ci::Step {
        name: "t",
        program,
        args,
    };
    ci::exec(&step("cargo", vec!["--version"])).unwrap();
    assert!(
        ci::exec(&step("cargo", vec!["definitely-not-a-subcommand"]))
            .unwrap_err()
            .contains("failed")
    );
    assert!(
        ci::exec(&step("no-such-program-xyz", vec![]))
            .unwrap_err()
            .contains("cannot start")
    );
}

#[test]
fn git_helpers_parse_logs_and_fail_cleanly() {
    use xtask_lib::git;
    let t = common::good_repo("githelp");
    let commits = git::commits(t.path(), None).unwrap();
    assert_eq!(commits.len(), 1);
    assert_eq!(commits[0].author, xtask_lib::hygiene::REQUIRED_AUTHOR);
    assert!(git::rev_exists(t.path(), "HEAD"));
    assert!(!git::rev_exists(t.path(), "nope"));
    assert!(git::parse_log("").is_empty());
    assert!(git::parse_log("\x1f\x1f\x1f\x1e").is_empty());
    assert!(git::git(t.path(), &["no-such-subcommand"]).is_err());
    assert!(
        git::tracked_files(t.path())
            .unwrap()
            .contains(&"AGENTS.md".to_owned())
    );
    assert!(git::commits(t.path(), Some("bad-range")).is_err());
}

#[test]
fn upstream_pin_is_validated() {
    let ok = "# c\nsha=11c35f7035c6becab6132aaeb0d829ade1ce0101\nurl=https://x/y.git\n";
    assert_eq!(port::parse_upstream(ok).unwrap().url, "https://x/y.git");
    assert!(
        port::parse_upstream("url=https://x\n")
            .unwrap_err()
            .contains("no sha")
    );
    assert!(
        port::parse_upstream("sha=11c35f7\nurl=u\n")
            .unwrap_err()
            .contains("40 hex")
    );
    let sha = "11c35f7035c6becab6132aaeb0d829ade1ce0101";
    assert!(
        port::parse_upstream(&format!("sha={sha}\n"))
            .unwrap_err()
            .contains("no url")
    );
    assert!(
        port::parse_upstream(&format!("sha={sha}\nurl=\n"))
            .unwrap_err()
            .contains("empty")
    );
}

#[test]
fn corpus_pin_is_validated() {
    let sha = "0a6779098bf9483d2858290e3c52a7bc35d19928";
    let ok = format!("# c\nsha={sha}\nshort=0a67790\ndate=2026-12-21\nurl=https://x/y.git\n");
    assert_eq!(port::parse_pin("CORPUS", &ok).unwrap().sha, sha);
    for (text, want) in [
        ("url=u\n".to_owned(), "CORPUS has no sha"),
        (format!("sha={sha}\n"), "CORPUS has no url"),
        (format!("sha={sha}\nurl=u\nshort=0a6779\n"), "short=0a6779"),
        (
            format!("sha={sha}\nurl=u\nshort=1a67790\n"),
            "short=1a67790",
        ),
        (
            format!("sha={sha}\nurl=u\ndate=2026-12-1\n"),
            "date=2026-12-1",
        ),
        (
            format!("sha={sha}\nurl=u\ndate=2026/12/21\n"),
            "date=2026/12/21",
        ),
    ] {
        let e = port::parse_pin("CORPUS", &text).unwrap_err();
        assert!(e.contains(want), "{e}");
    }
    let t = common::TempDir::new("corpus-pin");
    assert!(
        port::corpus_pin(t.path())
            .unwrap_err()
            .contains("cannot read CORPUS")
    );
    common::write(t.path(), "CORPUS", &ok);
    assert_eq!(port::corpus_pin(t.path()).unwrap().url, "https://x/y.git");
}
