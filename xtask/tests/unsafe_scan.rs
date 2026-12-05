#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use xtask_lib::unsafe_scan::*;

fn lines(src: &str) -> Vec<(usize, usize)> {
    scan_source("f.rs", src)
        .iter()
        .map(|s| (s.line, s.lines))
        .collect()
}

#[test]
fn counts_blocks_fns_and_impls() {
    let src =
        "fn a() {\n    unsafe { x() };\n}\nunsafe fn b() {\n    1;\n}\nunsafe impl Send for T {}\n";
    assert_eq!(lines(src), vec![(2, 1), (4, 3), (7, 1)]);
}

#[test]
fn ignores_comments_strings_and_lookalikes() {
    let src = r##"
// unsafe in a comment
/* unsafe /* nested */ still comment */
let s = "unsafe { }";
let r = r#"unsafe "quoted" fn"#;
let b = br"unsafe";
let c = 'u';
let q = '\'';
fn f<'a>(x: &'a str) {}
#![forbid(unsafe_code)]
let unsafely = 1;
"##;
    assert!(lines(src).is_empty());
}

#[test]
fn declarations_end_at_the_semicolon_outside_brackets() {
    let src = "extern \"C\" {\n    pub unsafe fn f(buf: [u8; 4]);\n}\nunsafe { g() }\n";
    assert_eq!(lines(src), vec![(2, 1), (4, 1)]);
}

#[test]
fn nested_unsafe_counts_once_and_multiline_counts_all_lines() {
    let src = "unsafe {\n    unsafe { a() }\n    b();\n}\n";
    assert_eq!(lines(src), vec![(1, 4)]);
    let sites = scan_source("f.rs", "  unsafe { call() } // trailing\n");
    assert_eq!(sites[0].snippet, "unsafe { call() } // trailing");
}

#[test]
fn unterminated_input_does_not_panic() {
    for src in [
        "unsafe {",
        "unsafe fn f(",
        "\"open string unsafe",
        "/* open unsafe",
        "r#\"open",
        "'",
        "'\\",
    ] {
        let _ = scan_source("f.rs", src);
    }
}

#[test]
fn new_sites_match_by_file_and_snippet() {
    let mk = |file: &str, line, snip: &str| Site {
        file: file.to_owned(),
        line,
        lines: 2,
        snippet: snip.to_owned(),
    };
    let base = vec![mk("a.rs", 1, "unsafe { x }")];
    let head = vec![
        mk("a.rs", 10, "unsafe { x }"),
        mk("a.rs", 20, "unsafe { x }"),
        mk("b.rs", 1, "unsafe { y }"),
    ];
    let added = new_sites(&head, &base);
    assert_eq!(added.len(), 2);
    assert_eq!(added[0].line, 20);
    assert_eq!(total_lines(&head), 6);
    assert!(annotation(added[1]).starts_with("::notice file=b.rs,line=1::"));
}

#[test]
fn summary_renders_each_case() {
    let site = Site {
        file: "a.rs".into(),
        line: 3,
        lines: 4,
        snippet: "unsafe { a | b }".into(),
    };
    let scanned = vec!["xtask".to_owned()];
    let none = render_summary(&[], None, &scanned);
    assert!(none.contains("No baseline revision available"));
    let same = render_summary(
        std::slice::from_ref(&site),
        Some(std::slice::from_ref(&site)),
        &scanned,
    );
    assert!(same.contains("No new unsafe sites."));
    let added = render_summary(std::slice::from_ref(&site), Some(&[]), &scanned);
    assert!(added.contains("| a.rs | 3 | 4 |"));
    assert!(added.contains("a \\| b"));
}

#[test]
fn scan_dir_reads_nested_files_and_skips_target() {
    let t = common::TempDir::new("scandir");
    common::write(t.path(), "src/a.rs", "fn a() { unsafe { x() } }\n");
    common::write(t.path(), "src/deep/b.rs", "unsafe fn b() {}\n");
    common::write(t.path(), "src/target/c.rs", "unsafe fn c() {}\n");
    common::write(t.path(), "src/notes.txt", "unsafe\n");
    let sites = scan_dir(t.path(), "src").unwrap();
    let names: Vec<_> = sites.iter().map(|s| s.file.as_str()).collect();
    assert_eq!(names, vec!["src/a.rs", "src/deep/b.rs"]);
    assert!(scan_dir(t.path(), "missing").is_err());
}

#[test]
fn baseline_comes_from_git_history() {
    let t = common::TempDir::new("base");
    let r = t.path();
    common::init_repo(r);
    common::write(r, "port/a.rs", "unsafe fn old() {}\n");
    common::commit_all(r, "first");
    common::write(r, "port/b.rs", "fn n() { unsafe { call() } }\n");
    common::commit_all(r, "second");
    let base = scan_base(r, "HEAD~1", "port").unwrap();
    assert_eq!(base.len(), 1);
    let head = scan_dir(r, "port").unwrap();
    let added = new_sites(&head, &base);
    assert_eq!(added.len(), 1);
    assert_eq!(added[0].file, "port/b.rs");
    assert!(scan_base(r, "no-such-rev", "port").is_none());
    assert_eq!(scan_base(r, "HEAD~1", "port/").unwrap().len(), 1);
    assert!(scan_base(r, "HEAD~1", "elsewhere").unwrap().is_empty());
}

#[test]
fn baseline_inside_a_submodule_reads_the_recorded_commit() {
    let sub = common::TempDir::new("sub");
    common::init_repo(sub.path());
    common::write(sub.path(), "os/windows_user/a.rs", "unsafe fn one() {}\n");
    common::commit_all(sub.path(), "sub first");

    let t = common::TempDir::new("super");
    let r = t.path();
    common::init_repo(r);
    common::write(r, "README.md", "# x\n");
    common::commit_all(r, "super first");
    common::git(
        r,
        &[
            "submodule",
            "add",
            "-q",
            &sub.path().to_string_lossy(),
            "bcachefs-tools",
        ],
    );
    common::commit_all(r, "add submodule");

    let port = r.join("bcachefs-tools");
    common::write(&port, "os/windows_user/b.rs", "unsafe fn two() {}\n");
    let dir = "bcachefs-tools/os/windows_user";
    let base = scan_base(r, "HEAD", dir).unwrap();
    assert_eq!(base.len(), 1);
    assert_eq!(base[0].file, "bcachefs-tools/os/windows_user/a.rs");
    let head = scan_dir(r, dir).unwrap();
    assert_eq!(head.len(), 2);
    assert_eq!(new_sites(&head, &base).len(), 1);
    // the whole submodule as the scanned directory
    assert_eq!(scan_base(r, "HEAD", "bcachefs-tools").unwrap().len(), 1);
}

#[test]
fn xtask_itself_has_no_unsafe() {
    let root = xtask_lib::repo_root();
    assert!(scan_dir(&root, "xtask/src").unwrap().is_empty());
}
