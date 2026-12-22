#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod common;

use std::path::Path;
use xtask_lib::git::Commit;
use xtask_lib::hygiene::*;

#[test]
fn missing_files_lists_only_absent_ones() {
    let t = common::TempDir::new("missing");
    common::write(t.path(), "a.md", "x");
    let missing = missing_files(t.path(), &["a.md", "b.md", "dir/c.md"]);
    assert_eq!(missing, vec!["b.md".to_owned(), "dir/c.md".to_owned()]);
}

#[test]
fn settings_must_disable_coauthor_trailer() {
    assert!(check_settings("{\"includeCoAuthoredBy\":false}").is_ok());
    assert!(check_settings("{ \"includeCoAuthoredBy\" : false }").is_ok());
    assert!(check_settings("{\"includeCoAuthoredBy\": true}").is_err());
    assert!(check_settings("{}").is_err());
}

#[test]
fn handoff_needs_every_part_as_a_heading() {
    let whole = HANDOFF_PARTS.join("\ntext\n");
    assert!(missing_handoff_parts(&whole).is_empty());
    let mentioned = whole.replace("## Exact next step", "See ## Exact next step");
    assert_eq!(
        missing_handoff_parts(&mentioned),
        vec!["HANDOFF.md has no '## Exact next step' part".to_owned()]
    );
    assert_eq!(missing_handoff_parts("").len(), HANDOFF_PARTS.len());
}

#[test]
fn only_the_limited_documents_can_be_too_long() {
    assert_eq!(over_limit("HANDOFF.md", &"x\n".repeat(60)), None);
    let e = over_limit("HANDOFF.md", &"x\n".repeat(61)).unwrap();
    assert!(e.contains("61 lines, at most 60"), "{e}");
    assert_eq!(over_limit("docs/gaps.md", &"x\n".repeat(999)), None);
}

#[test]
fn link_targets_skip_fences_external_and_anchors() {
    let md = "[a](docs/a.md) and [b](https://x.org/y) [c](#top) [d](b.md#frag) [e](mailto:x@y.z)\n\
              ```\n[no](ignored.md)\n```\n[f](c.md \"title\")\n[broken](oops";
    assert_eq!(link_targets(md), vec!["docs/a.md", "b.md", "c.md"]);
}

#[test]
fn broken_links_resolve_relative_to_the_file() {
    let exists = |p: &Path| p == Path::new("docs/agents/decisions.md");
    let md = "[ok](decisions.md) [bad](nope.md)";
    let broken = broken_links(Path::new("docs/agents/layout.md"), md, &exists);
    assert_eq!(broken, vec!["docs/agents/layout.md -> nope.md".to_owned()]);
    assert!(broken_links(Path::new("x.md"), "", &exists).is_empty());
}

#[test]
fn secrets_are_found_but_prefix_mentions_are_not() {
    let token = format!("{}{}", ["gh", "p_"].concat(), "a".repeat(30));
    assert_eq!(secret_hits(&format!("token = {token}")).len(), 1);
    let pat = format!("{}{}", ["github", "_pat_"].concat(), "B1".repeat(15));
    assert_eq!(secret_hits(&pat).len(), 1);
    assert!(secret_hits(&["see the gh", "p_ prefix in docs"].concat()).is_empty());
    let key = ["-----BEGIN", " RSA PRIVATE KEY-----"].concat();
    assert_eq!(secret_hits(&key), vec!["private key block".to_owned()]);
    assert!(secret_hits("nothing to see").is_empty());
}

#[test]
fn disk_images_are_forbidden() {
    for f in ["a.img", "dir/b.QCOW2", "c.iso", "d.vhdx"] {
        assert!(forbidden_extension(f), "{f}");
    }
    for f in ["a.rs", "img", "images/readme.md", "noext"] {
        assert!(!forbidden_extension(f), "{f}");
    }
}

fn commit(author: &str, message: &str) -> Commit {
    Commit {
        sha: "0".repeat(40),
        author: author.to_owned(),
        message: message.to_owned(),
    }
}

#[test]
fn only_the_agreed_authors_are_accepted() {
    let ok = |author| commit_violations(&commit(author, "msg")).is_empty();
    assert_eq!(REQUIRED_AUTHOR, "Thomas Barth <windwerfer@gmail.com>");
    assert!(IDENTITIES.iter().all(|author| ok(author)));
    assert!(ok("windwerfer <windwerfer@gmail.com>"));
    for wrong in [
        "Someone <a@b.c>",
        "Someone <windwerfer@gmail.com>",
        "Thomas Barth <a@b.c>",
        "dependabot <49699333+dependabot@users.noreply.github.com>",
    ] {
        assert!(!ok(wrong), "{wrong}");
    }
}

#[test]
fn ai_attribution_in_a_message_is_refused() {
    let of = |message| commit_violations(&commit(REQUIRED_AUTHOR, message));
    assert!(of("Add things\n\nBody text").is_empty());
    let bad = "msg\n\nCo-Authored-By: Claude <noreply@anthropic.com>\nGenerated with a tool";
    assert_eq!(of(bad).len(), 2);
    assert_eq!(of("msg\n\nClaude-Session: https://example.org/s").len(), 1);
    assert!(of("msg\n\nAssisted-by: Claude Opus 5.6 via Claude Code (review)").is_empty());
    assert!(of("msg\n\nCo-authored-by: Alice <alice@example.org>").is_empty());
}

#[test]
fn sonar_scope_is_forced_when_a_submodule_exists() {
    assert!(sonar_scope_ok(false, "").is_ok());
    assert!(sonar_scope_ok(true, "sonar.exclusions=bcachefs-tools/**").is_ok());
    assert!(sonar_scope_ok(true, "sonar.exclusions=target/**").is_err());
}

#[test]
fn the_baton_guard_covers_public_docs_contracts_scorecard_and_the_unsafe_scan() {
    for p in [
        "README.md",
        "ROADMAP.md",
        "SECURITY.md",
        "docs/gaps.md",
        "docs/unsafe.md",
        "docs/scorecard.md",
        "docs/contracts/os-backend.md",
        "scorecard/safety.toml",
        "xtask/src/unsafe_scan.rs",
        "xtask/src/unsafe_doc.rs",
    ] {
        assert!(baton_guarded(p), "{p}");
    }
    for p in [
        "HANDOFF.md",
        "AGENTS.md",
        "log/devlog.md",
        "docs/agents/manager.md",
        "xtask/src/hygiene.rs",
        "xtask/tests/hygiene.rs",
        "scripts/run-gated.sh",
        "mydocs/x.md",
    ] {
        assert!(!baton_guarded(p), "{p}");
    }
}

#[test]
fn baton_lines_are_one_based_and_case_sensitive() {
    assert_eq!(
        baton_lines("a\nsee HANDOFF.md\nhandoff\n# HANDOFF: x"),
        vec![2, 4]
    );
    assert!(baton_lines("").is_empty());
}
