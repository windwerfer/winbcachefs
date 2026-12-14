//! `cargo xtask reused`, on a sample `.d` file and a small upstream of two commits.
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]

mod common;

use common::{TempDir, commit_all, git, init_repo, write};
use xtask_lib::{cli, reused};

const DEP_INFO: &str = "\
/t/bcachefs_kernel-1.d: fs/mod.rs fs/../os/windows_user/mod.rs fs/../os/windows_user/../linux_user/rcu.rs

fs/mod.rs:
fs/../os/windows_user/mod.rs:
fs/../os/windows_user/../linux_user/rcu.rs:
fs/../os/windows_user/../linux_kernel/time/stats.rs:
os/linux_user/same.rs:

# env-dep:CARGO_PKG_NAME=bcachefs-kernel
";

const NESTED: &str = "os/linux_kernel/time/stats.rs";
const FOLLOWED: &str = "os/linux_user/keyring.rs";

/// `root`/bcachefs-tools with two commits, the second to a nested reused file, a
/// followed one and an unrelated one; the two revisions.
fn upstream(root: &TempDir) -> (String, String) {
    let clone = root.path().join("bcachefs-tools");
    for f in [NESTED, FOLLOWED, "os/linux_user/same.rs", "fs/mod.rs"] {
        write(&clone, f, "one\n");
    }
    init_repo(&clone);
    commit_all(&clone, "Start");
    for f in [NESTED, FOLLOWED, "fs/mod.rs"] {
        write(&clone, f, "one\ntwo\n");
    }
    commit_all(&clone, "time: count twice");
    let rev = |r| git(&clone, &["rev-parse", r]).trim().to_owned();
    (rev("HEAD~1"), rev("HEAD"))
}

#[test]
fn the_list_is_upstream_s_files_under_os_nested_ones_included() {
    let files: Vec<_> = reused::reused(DEP_INFO).into_iter().collect();
    assert_eq!(
        files,
        [NESTED, "os/linux_user/rcu.rs", "os/linux_user/same.rs"]
    );
}

#[test]
fn changed_files_are_reported_and_unrelated_ones_are_not() {
    let t = TempDir::new("reused");
    let (old, new) = upstream(&t);
    write(
        t.path(),
        "target/x86_64-pc-windows-gnu/debug/build/k/out/bcachefs_kernel-1.d",
        DEP_INFO,
    );
    let target = t.path().join("target");
    let text = reused::run(t.path(), Some(&target), &old, &new).unwrap();
    assert!(text.contains("Reused (3 files, compiled as they are): 1 changed"));
    assert!(text.contains(&format!("- `{NESTED}`: 1 commit(s), +1 -0\n  - ")));
    assert!(text.contains(&format!(
        "- `{FOLLOWED}` (ours: os/windows_user/keyring.rs): 1 commit(s), +1 -0"
    )));
    assert_eq!(text.matches("time: count twice").count(), 2);
    assert!(!text.contains("same.rs") && !text.contains("fs/mod.rs"));

    let none = reused::run(t.path(), Some(&target), &new, &new).unwrap();
    assert_eq!(none.matches(": 0 changed").count(), 2);
}

#[test]
fn a_missing_build_commit_or_argument_says_what_to_do() {
    let t = TempDir::new("reused-errors");
    let (old, new) = upstream(&t);
    let err = reused::run(t.path(), None, &old, &new).unwrap_err();
    assert!(err.contains("cargo check --target"), "{err}");
    let clone = t.path().join("bcachefs-tools");
    for bad in ["nosuchrev", "--output=x"] {
        let err = reused::report(&clone, &old, bad, DEP_INFO).unwrap_err();
        assert!(err.contains("fetch it"), "{err}");
    }
    assert!(reused::report(&clone, &old, &new, "fs/mod.rs:\n").is_err());
    let args = ["reused".to_owned(), old];
    assert!(
        cli::run_in(t.path(), &args)
            .unwrap_err()
            .contains("OLD NEW")
    );
}
