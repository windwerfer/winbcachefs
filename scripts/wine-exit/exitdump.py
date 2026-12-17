#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Reads what the exitdump.so shim (docs/agents/wine-exit-hang.md) wrote when Wine stopped a process's threads
at its exit: per thread, where it was (module + nearest symbol) and the return addresses on its stack that fall in
a PE image with symbols (bcw.exe, Wine's DLLs). Raw stack words: stale ones show up too; read them as a hint.

usage: python3 -I scripts/wine-exit/exitdump.py PREFIX... [--all]
PREFIX as given in $EXITDUMP; reads PREFIX.<pid>.maps and PREFIX.<pid>.<tid> of each process whose maps hold
bcw. A thread stopped on the Unix side (libc, ntdll.so: waiting) is one line unless --all.
"""

import bisect
import glob
import os
import re
import subprocess
import sys

PE = re.compile(r"\.(exe|dll)$", re.I)
FRAMES = 25


def nm_symbols(path):
    """Sorted (address, name) of the text symbols of @path, at its preferred image base."""
    out = subprocess.run(["nm", "-C", path], capture_output=True, text=True).stdout
    pairs = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[1] in ("t", "T"):
            pairs.append((int(parts[0], 16), parts[2]))
    return sorted(pairs)


def objdump_header(path):
    """(ImageBase, SizeOfImage) of the PE file @path."""
    out = subprocess.run(["objdump", "-p", path], capture_output=True, text=True).stdout
    fields = []
    for name in ("ImageBase", "SizeOfImage"):
        m = re.search(r"^%s\s+([0-9a-fA-F]+)" % name, out, re.M)
        fields.append(int(m.group(1), 16) if m else 0)
    return tuple(fields)


def parse(text):
    """(maps: [(lo, hi, path)], threads: [(header, [stack words])]) of one dump file."""
    maps, threads, mode = [], [], None
    for line in text.splitlines():
        if line in ("MAPS", "STACK"):
            mode = line
        elif line in ("END MAPS", "END"):
            mode = None
        elif line.startswith("THREAD "):
            threads.append((line, []))
        elif mode == "MAPS":
            f = line.split()
            lo, hi = (int(x, 16) for x in f[0].split("-"))
            maps.append((lo, hi, f[5] if len(f) > 5 else ""))
        elif mode == "STACK" and threads:
            threads[-1][1].append(int(line, 16))
    return maps, threads


class Places:
    """Names addresses of one process from its maps. Wine copies the sections of an image that is not
    page-aligned (MinGW's) into anonymous memory, so a PE file's extent is its mapped base + SizeOfImage."""

    def __init__(self, maps, symbols=nm_symbols, header=objdump_header, exists=os.path.exists):
        self.symbols, self.header, self.cache = symbols, header, {}
        self.bases = {}
        for lo, _, path in maps:
            if path and (path not in self.bases or lo < self.bases[path]):
                self.bases[path] = lo
        pe = [(lo, lo + self.pe(path)[1], path) for path, lo in self.bases.items() if PE.search(path) and exists(path)]
        self.maps = pe + maps

    def pe(self, path):
        if path not in self.cache:
            self.cache[path] = (self.header(path), self.symbols(path))
        return self.cache[path][0]

    def name(self, addr):
        """module!symbol+off in a PE image, module+off elsewhere, None where nothing is mapped."""
        path = next((p for lo, hi, p in self.maps if lo <= addr < hi and p), None)
        if path is None:
            return None
        base, off = os.path.basename(path), addr - self.bases[path]
        if path not in self.cache:
            return "%s+%#x" % (base, off)
        pref = self.cache[path][0][0] + off
        syms = self.cache[path][1]
        i = bisect.bisect_right(syms, (pref, "\U0010ffff")) - 1
        if i < 0:
            return "%s+%#x" % (base, off)
        return "%s!%s+%#x" % (base, syms[i][1], pref - syms[i][0])


def thread_lines(places, header, words, everything=False):
    rip = int(re.search(r"rip=(0x[0-9a-f]+)", header).group(1), 16)
    at = places.name(rip) or "?"
    tid = header.split()[1]
    if "!" not in at and not everything:
        return ["  %s  rip %s (Unix side)" % (tid, at)]
    lines = ["  %s  rip %s" % (tid, at)]
    for w in words:
        n = places.name(w)
        if n and "!" in n:
            lines.append("      " + n)
            if len(lines) > FRAMES:
                break
    return lines


def report(prefix, everything=False, places=None):
    places = places or Places
    lines = []
    for mapfile in sorted(glob.glob(glob.escape(prefix) + ".*.maps")):
        with open(mapfile, errors="replace") as f:
            maps = parse(f.read())[0]
        if not any("bcw" in p for _, _, p in maps):
            continue
        where = places(maps)
        pid = mapfile[:-len(".maps")]
        files = sorted(f for f in glob.glob(glob.escape(pid) + ".*") if not f.endswith(".maps"))
        lines.append("== %s: %d threads stopped" % (pid, len(files)))
        for name in files:
            with open(name, errors="replace") as f:
                for header, words in parse(f.read())[1]:
                    lines += thread_lines(where, header, words, everything)
    return lines


def main(argv):
    everything = "--all" in argv
    for prefix in (a for a in argv if a != "--all"):
        print("\n".join(report(prefix, everything)))


if __name__ == "__main__":
    main(sys.argv[1:])
