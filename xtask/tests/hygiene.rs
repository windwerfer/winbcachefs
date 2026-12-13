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
fn handoff_needs_a_top_heading() {
    let ok =
        check_handoff("\n# HANDOFF: one\n\ntext\n\n# HANDOFF: older\nNEED_MANAGER old\n").unwrap();
    assert_eq!(ok.title, "HANDOFF: one");
    assert!(!ok.need_manager, "only the newest section counts");
    let ask = check_handoff("# HANDOFF: now\nNEED_MANAGER: which device?\n").unwrap();
    assert!(ask.need_manager);
    assert!(check_handoff("no heading\n# later\n").is_err());
    assert!(check_handoff("").is_err());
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

fn commit(author: &str, time: i64, message: &str) -> Commit {
    Commit {
        sha: "0".repeat(40),
        author: author.to_owned(),
        time,
        message: message.to_owned(),
    }
}

#[test]
fn every_identity_is_accepted_only_while_it_is_valid() {
    for id in IDENTITIES {
        let last = id.until.unwrap_or(i64::MAX);
        assert!(commit_violations(&commit(id.author, last, "msg")).is_empty());
        if id.until.is_some() {
            assert_eq!(
                commit_violations(&commit(id.author, last + 1, "msg")).len(),
                1
            );
        }
    }
}

#[test]
fn the_agreed_names_are_in_the_table() {
    const LAST_OLD_COMMIT: i64 = 1_797_183_518;
    let agent = "Thomas Barth <windwerfer@gmail.com>";
    let owner = "windwerfer <windwerfer@gmail.com>";
    let former = "Thomas Grok Bot Barth <windwerfer@gmail.com>";
    let ok = |author, time| commit_violations(&commit(author, time, "msg")).is_empty();
    assert_eq!(REQUIRED_AUTHOR, agent);
    assert!(ok(agent, LAST_OLD_COMMIT + 1));
    assert!(ok(owner, LAST_OLD_COMMIT + 1));
    assert!(ok(former, LAST_OLD_COMMIT));
    assert!(!ok(former, LAST_OLD_COMMIT + 1));
    for wrong in [
        "Someone <a@b.c>",
        "Thomas Barth <a@b.c>",
        "dependabot <49699333+dependabot@users.noreply.github.com>",
    ] {
        assert!(!ok(wrong, LAST_OLD_COMMIT), "{wrong}");
    }
}

#[test]
fn ai_attribution_in_a_message_is_refused() {
    let of = |message| commit_violations(&commit(REQUIRED_AUTHOR, 0, message));
    assert!(of("Add things\n\nBody text").is_empty());
    let bad = "msg\n\nCo-Authored-By: Claude <noreply@anthropic.com>\nGenerated with a tool";
    assert_eq!(of(bad).len(), 2);
    assert!(of("msg\n\nCo-authored-by: Alice <alice@example.org>").is_empty());
}

#[test]
fn sonar_scope_is_forced_when_a_submodule_exists() {
    assert!(sonar_scope_ok(false, "").is_ok());
    assert!(sonar_scope_ok(true, "sonar.exclusions=bcachefs-tools/**").is_ok());
    assert!(sonar_scope_ok(true, "sonar.exclusions=target/**").is_err());
}
