//! `cargo xtask drift`: the modules `os/windows_user` copies from `os/linux_user`
//! must stay copies. A rebase applies a copy cleanly while it keeps the old
//! upstream logic, so each copy is compared with its original after undoing the
//! allowed edits listed in [`MODULES`]; anything else is drift and fails.
//!
//! The rewritten modules (`blkdev`, `compress`, `keyring`, `stacktrace`) are not
//! copies and are not checked here.

use std::fs;
use std::path::Path;

/// One allowed edit: `windows` in the copy stands where `linux` is in the
/// original. Each must be found in the copy at least once, so the table cannot
/// go stale unnoticed.
#[derive(Debug, Clone, Copy)]
pub struct Swap {
    pub windows: &'static str,
    pub linux: &'static str,
}

/// A copied module and the only edits its copy may carry.
#[derive(Debug, Clone, Copy)]
pub struct Module {
    pub file: &'static str,
    pub swaps: &'static [Swap],
}

const fn swap(windows: &'static str, linux: &'static str) -> Swap {
    Swap { windows, linux }
}

const FUTEX: Swap = swap("use super::sys::futex;", "use rustix::thread::futex;");
const SYSINFO: Swap = swap("super::sys::sysinfo()", "rustix::system::sysinfo()");
const GETTID: Swap = swap(
    "super::sys::gettid()",
    "rustix::thread::gettid().as_raw_nonzero().get()",
);

/// The single table of allowed edits: `rustix::X` swapped for `super::sys::X`,
/// plus the few lines Windows needs that have no Linux counterpart.
pub const MODULES: &[Module] = &[
    Module {
        file: "kernel.rs",
        swaps: &[
            swap(
                "use super::sys::{clock_gettime, ClockId, Timespec};",
                "use rustix::time::{clock_gettime, ClockId, Timespec};",
            ),
            SYSINFO,
        ],
    },
    Module {
        file: "module.rs",
        swaps: &[
            swap(
                "//! constructor, as linux_user's is. PE has no .init_array: the CRT runs what\n\
                 //! is in .CRT$XCU before main(), mingw's as MSVC's, so a section of that name\n\
                 //! is the constructor here.\n",
                "//! constructor, at the shim's module_init() priority - after its percpu and\n\
                 //! scheduler setup. There's no exit but a failed init's.\n",
            ),
            swap(
                "#[unsafe(link_section = \".CRT$XCU\")]",
                "#[unsafe(link_section = \".init_array.00120\")]",
            ),
        ],
    },
    Module {
        file: "percpu.rs",
        swaps: &[swap(
            "use super::sys::mm::{mmap_anonymous, MapFlags, ProtFlags};",
            "use rustix::mm::{mmap_anonymous, MapFlags, ProtFlags};",
        )],
    },
    Module {
        file: "sched.rs",
        swaps: &[FUTEX, GETTID],
    },
    Module {
        file: "shrinker.rs",
        swaps: &[SYSINFO],
    },
    Module {
        file: "spinlock.rs",
        swaps: &[FUTEX],
    },
    Module {
        file: "workqueue.rs",
        swaps: &[swap(
            "#[path = \"../linux_user/workqueue/queues.rs\"]\n",
            "",
        )],
    },
];

/// Undo `module`'s allowed edits in `windows` and compare with `linux`.
///
/// # Errors
/// The first line that still differs, or an allowed edit the copy no longer has.
pub fn check(module: &Module, linux: &str, windows: &str) -> Result<(), String> {
    let mut undone = windows.to_owned();
    for s in module.swaps {
        if !undone.contains(s.windows) {
            return Err(format!(
                "{}: the allowed edit {:?} is gone: update xtask/src/drift.rs",
                module.file, s.windows
            ));
        }
        undone = undone.replace(s.windows, s.linux);
    }
    if undone == linux {
        return Ok(());
    }
    let mut l = linux.lines();
    let mut w = undone.lines();
    for n in 1.. {
        match (l.next(), w.next()) {
            (a, b) if a == b && a.is_some() => {}
            (a, b) => {
                return Err(format!(
                    "{}: line {n} drifted from linux_user: linux {:?}, windows {:?}",
                    module.file,
                    a.unwrap_or("<end>"),
                    b.unwrap_or("<end>")
                ));
            }
        }
    }
    Err(format!("{}: differs from linux_user", module.file))
}

/// Check every copied module of the applied tree under `tree` (a
/// `bcachefs-tools/` checkout with the series applied). Returns one note per
/// module; an absent tree is a stated skip unless `require`.
///
/// # Errors
/// Drift, an unreadable file, or a required tree that is missing.
pub fn run(tree: &Path, require: bool) -> Result<Vec<String>, String> {
    let os = tree.join("os");
    if !os.join("windows_user").is_dir() {
        if require {
            return Err(format!(
                "{} has no os/windows_user: run scripts/apply-patches.sh first",
                tree.display()
            ));
        }
        return Ok(vec![format!(
            "skipped: {} has no applied series (scripts/apply-patches.sh)",
            tree.display()
        )]);
    }
    let read =
        |p: &Path| fs::read_to_string(p).map_err(|e| format!("cannot read {}: {e}", p.display()));
    let mut notes = Vec::new();
    let mut failures = Vec::new();
    for m in MODULES {
        let linux = read(&os.join("linux_user").join(m.file))?;
        let windows = read(&os.join("windows_user").join(m.file))?;
        match check(m, &linux, &windows) {
            Ok(()) => notes.push(format!("{}: a copy (allowed edits only)", m.file)),
            Err(e) => failures.push(e),
        }
    }
    if failures.is_empty() {
        Ok(notes)
    } else {
        Err(failures.join("\n"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SPIN: Module = Module {
        file: "spinlock.rs",
        swaps: &[FUTEX],
    };

    #[test]
    fn the_import_swap_alone_passes() {
        let linux = "// x\nuse rustix::thread::futex;\nfn f() {}\n";
        let windows = "// x\nuse super::sys::futex;\nfn f() {}\n";
        assert_eq!(check(&SPIN, linux, windows), Ok(()));
    }

    #[test]
    fn an_upstream_fix_the_copy_lacks_fails() {
        let linux = "use rustix::thread::futex;\nfn f() { fixed() }\n";
        let windows = "use super::sys::futex;\nfn f() { old() }\n";
        let e = check(&SPIN, linux, windows).unwrap_err();
        assert!(e.contains("line 2"), "{e}");
        assert!(e.contains("fixed()"), "{e}");
    }

    #[test]
    fn an_extra_line_at_the_end_fails() {
        let linux = "use rustix::thread::futex;\n";
        let windows = "use super::sys::futex;\nfn extra() {}\n";
        let e = check(&SPIN, linux, windows).unwrap_err();
        assert!(e.contains("<end>"), "{e}");
    }

    #[test]
    fn a_vanished_allowed_edit_fails() {
        let linux = "use rustix::thread::futex;\n";
        let e = check(&SPIN, linux, linux).unwrap_err();
        assert!(e.contains("is gone"), "{e}");
    }

    #[test]
    fn an_inserted_line_may_be_removed() {
        let m = &MODULES[MODULES.len() - 1];
        let linux = "mod a;\nmod queues;\n";
        let windows = "mod a;\n#[path = \"../linux_user/workqueue/queues.rs\"]\nmod queues;\n";
        assert_eq!(check(m, linux, windows), Ok(()));
    }

    #[test]
    fn an_absent_tree_is_a_stated_skip_unless_required() {
        let dir = std::env::temp_dir().join(format!("xtask-drift-{}", std::process::id()));
        let notes = run(&dir, false).unwrap();
        assert!(notes[0].starts_with("skipped"));
        assert!(run(&dir, true).is_err());
    }

    #[test]
    fn a_tree_is_checked_module_by_module() {
        let dir = std::env::temp_dir().join(format!("xtask-drift-tree-{}", std::process::id()));
        for side in ["linux_user", "windows_user"] {
            fs::create_dir_all(dir.join("os").join(side)).unwrap();
        }
        let linux = "use rustix::thread::futex;\n";
        let windows = "use super::sys::futex;\n";
        for m in MODULES {
            let (l, w) = if m.file == "spinlock.rs" {
                (linux.to_owned(), windows.to_owned())
            } else {
                // undoing the swaps of each other module gives its linux text
                let w: String = m.swaps.iter().map(|s| s.windows).collect();
                (m.swaps.iter().map(|s| s.linux).collect(), w)
            };
            fs::write(dir.join("os/linux_user").join(m.file), l).unwrap();
            fs::write(dir.join("os/windows_user").join(m.file), w).unwrap();
        }
        assert_eq!(run(&dir, true).unwrap().len(), MODULES.len());
        fs::write(dir.join("os/windows_user/spinlock.rs"), "drifted\n").unwrap();
        assert!(run(&dir, true).unwrap_err().contains("spinlock.rs"));
        fs::remove_dir_all(&dir).unwrap();
    }
}
