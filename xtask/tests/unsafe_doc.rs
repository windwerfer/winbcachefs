#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use std::fs;
use xtask_lib::unsafe_doc::{FILE, missing_dirs, render, run};
use xtask_lib::unsafe_scan::scan_source;

const PORT: &str = "bcachefs-tools/os/windows_user";

fn port_tree(tag: &str) -> common::TempDir {
    let t = common::TempDir::new(tag);
    common::write(t.path(), "xtask/src/lib.rs", "#![forbid(unsafe_code)]\n");
    common::write(
        t.path(),
        &format!("{PORT}/b.rs"),
        "// why\nunsafe fn b() {}\n",
    );
    common::write(
        t.path(),
        &format!("{PORT}/a.rs"),
        "fn a() {\n    unsafe { x() | `y` };\n}\n",
    );
    t
}

#[test]
fn render_sorts_counts_and_escapes() {
    let mut sites = scan_source(&format!("{PORT}/z.rs"), "unsafe { z() };\n");
    sites.extend(scan_source(
        &format!("{PORT}/a.rs"),
        "// c\nunsafe { a | b };\nunsafe { `t` };\n",
    ));
    let text = render(&["xtask", PORT], &sites);
    let a = text
        .find("a.rs | 2 | 1 | yes | `unsafe { a \\| b };` |")
        .unwrap();
    let t = text
        .find("a.rs | 3 | 1 | yes | `` unsafe { `t` }; `` |")
        .unwrap();
    let z = text.find("z.rs | 1 | 1 | no |").unwrap();
    assert!(a < t && t < z, "{text}");
    assert!(text.contains("| `xtask` | 0 | 0 | 0 | 0 |"));
    assert!(text.contains(&format!("| `{PORT}` | 3 | 3 | 2 | 1 |")));
    assert!(text.contains("| All | 3 | 3 | 2 | 1 |"));
    assert!(!text.contains("HANDOFF") && !text.contains("/tmp"));
    assert!(render(&["xtask"], &[]).contains("No unsafe sites."));
}

#[test]
fn run_writes_then_checks_and_finds_staleness() {
    let t = port_tree("unsafedoc");
    let r = t.path();
    let err = run(r, true).unwrap_err();
    assert!(err.contains("cargo xtask unsafe-report --write"), "{err}");
    assert_eq!(run(r, false).unwrap().len(), 2);
    assert_eq!(run(r, true).unwrap().len(), 2);
    let text = fs::read_to_string(r.join(FILE)).unwrap();
    assert!(text.contains(&format!("| {PORT}/a.rs | 2 | 1 | no |")));
    assert!(text.contains(&format!("| {PORT}/b.rs | 2 | 1 | yes |")));
    assert!(!text.contains(&r.to_string_lossy().into_owned()));
    common::write(r, &format!("{PORT}/c.rs"), "unsafe fn c() {}\n");
    assert!(run(r, true).unwrap_err().contains("stale"));
}

#[test]
fn without_the_port_tree_there_is_nothing_to_generate() {
    let t = common::TempDir::new("unsafedocnone");
    assert_eq!(missing_dirs(t.path()), vec!["xtask", PORT]);
    assert!(run(t.path(), false).unwrap_err().contains("apply-patches"));
    assert!(!t.path().join(FILE).exists());
}
