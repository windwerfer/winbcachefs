// SPDX-License-Identifier: GPL-2.0
//! Each model is a few threads around one published object. Loom runs every
//! interleaving of them with up to `PREEMPTIONS` preemptions.

use crate::sync::{Arc, AtomicBool, AtomicUsize};
use crate::urcu_core::{Local, Rcu};
use loom::thread;
use std::sync::atomic::Ordering::{AcqRel, Acquire, Relaxed};

const PREEMPTIONS: usize = 3;

fn explore(model: impl Fn() + Sync + Send + 'static) {
    let mut builder = loom::model::Builder::new();
    builder.preemption_bound = Some(PREEMPTIONS);
    builder.check(model);
}

/// What readers find. All its accesses are relaxed: only the grace period
/// orders them, so a missing order shows as a stale count.
struct Object {
    users: AtomicUsize,
    freed: AtomicBool,
}

impl Object {
    /// A grace period after it was replaced.
    fn free(&self) {
        assert_eq!(self.users.load(Relaxed), 0, "a reader has not left");
        self.freed.store(true, Relaxed);
    }
}

struct World {
    rcu: Rcu,
    objects: Vec<Object>,
    /// Which object is published.
    current: AtomicUsize,
}

impl World {
    fn new(objects: usize) -> Arc<Self> {
        Arc::new(World {
            rcu: Rcu::new(),
            objects: (0..objects)
                .map(|_| Object {
                    users: AtomicUsize::new(0),
                    freed: AtomicBool::new(false),
                })
                .collect(),
            current: AtomicUsize::new(0),
        })
    }

    /// Inside a read section.
    fn follow(&self) {
        let object = &self.objects[self.current.load(Acquire)];
        object.users.fetch_add(1, Relaxed);
        assert!(!object.freed.load(Relaxed), "freed under a reader");
        object.users.fetch_sub(1, Relaxed);
    }

    fn read(&self, local: &Local) {
        local.read_lock(&self.rcu);
        self.follow();
        local.read_unlock();
    }

    /// Publishes object `new`; the one it replaces, for `free()`.
    fn publish(&self, new: usize) -> &Object {
        &self.objects[self.current.swap(new, AcqRel)]
    }

    fn replace(&self, new: usize) {
        let old = self.publish(new);
        self.rcu.synchronize();
        old.free();
    }

    /// Every thread that registered has exited: none is left after a grace
    /// period.
    fn assert_no_readers_left(&self) {
        self.rcu.synchronize();
        assert_eq!(self.rcu.registered(), 0);
    }
}

fn join(t: thread::JoinHandle<()>) {
    assert!(t.join().is_ok());
}

/// A reader, registered before it starts, with `sections` read sections.
fn registered_reader(w: &Arc<World>, sections: usize) -> thread::JoinHandle<()> {
    let (w, local) = (w.clone(), Local::new(&w.rcu));
    thread::spawn(move || {
        for _ in 0..sections {
            w.read(&local);
        }
    })
}

#[test]
fn one_section() {
    explore(|| {
        let w = World::new(2);
        let reader = registered_reader(&w, 1);
        w.replace(1);
        join(reader);
    });
}

#[test]
fn two_sections() {
    explore(|| {
        let w = World::new(2);
        let reader = registered_reader(&w, 2);
        w.replace(1);
        join(reader);
    });
}

#[test]
fn nested_sections() {
    explore(|| {
        let w = World::new(2);
        let (r, local) = (w.clone(), Local::new(&w.rcu));
        let reader = thread::spawn(move || {
            local.read_lock(&r.rcu);
            r.read(&local);
            r.follow();
            local.read_unlock();
        });
        w.replace(1);
        join(reader);
    });
}

#[test]
fn a_reader_registers_during_the_grace_period() {
    explore(|| {
        let w = World::new(2);
        let r = w.clone();
        let reader = thread::spawn(move || r.read(&Local::new(&r.rcu)));
        w.replace(1);
        join(reader);
        w.assert_no_readers_left();
    });
}

#[test]
fn two_readers() {
    explore(|| {
        let w = World::new(2);
        let readers = [registered_reader(&w, 1), registered_reader(&w, 1)];
        w.replace(1);
        readers.into_iter().for_each(join);
    });
}

/// The one that exits may be dropped from the list by the other, as it
/// registers, or by the grace period.
#[test]
fn a_reader_exits_during_the_grace_period() {
    explore(|| {
        let w = World::new(2);
        let exits = registered_reader(&w, 1);
        let r = w.clone();
        let registers = thread::spawn(move || drop(Local::new(&r.rcu)));
        w.replace(1);
        join(exits);
        join(registers);
        w.assert_no_readers_left();
    });
}

#[test]
fn an_orphan() {
    explore(|| {
        let w = World::new(2);
        let r = w.clone();
        let reader = thread::spawn(move || {
            r.rcu.orphan_lock();
            r.follow();
            r.rcu.orphan_unlock();
        });
        w.replace(1);
        join(reader);
    });
}

#[test]
fn two_updaters() {
    explore(|| {
        let w = World::new(3);
        let reader = registered_reader(&w, 1);
        let u = w.clone();
        let updater = thread::spawn(move || u.replace(1));
        w.replace(2);
        join(updater);
        join(reader);
    });
}

/// The updater never waits: it frees if the grace period it asked for is over.
#[test]
fn a_polled_grace_period() {
    explore(|| {
        let w = World::new(2);
        let reader = registered_reader(&w, 1);
        let g = w.clone();
        let grace_period = thread::spawn(move || g.rcu.synchronize());
        let old = w.publish(1);
        let gp = w.rcu.next();
        if w.rcu.is_done(gp) {
            old.free();
        }
        join(grace_period);
        join(reader);
    });
}
