#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests of exitdump.py on synthetic dumps: stand-in symbol tables and PE headers, no Wine, no nm.

usage: python3 -I scripts/wine-exit/test_exitdump.py
"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves it out

import exitdump  # noqa: E402

EXE, NTDLL = "/x/bcw.exe", "/w/ntdll.dll"
MAPS = """MAPS
140000000-140001000 r--p 00000000 00:26 1 /x/bcw.exe
6fffffc20000-6fffffc21000 r--p 00000000 00:93 2 /w/ntdll.dll
6fffffc21000-6fffffc91000 r-xp 00001000 00:93 2 /w/ntdll.dll
7f0000000000-7f0000100000 r-xp 00000000 00:93 3 /lib/libc.so.6
7f0000200000-7f0000300000 rw-p 00000000 00:00 0
END MAPS
"""
HEADERS = {EXE: (0x140000000, 0x800000), NTDLL: (0x170000000, 0x3cc000)}
SYMBOLS = {EXE: [(0x140001000, "main"), (0x140002000, "work_fn")],
           NTDLL: [(0x17004f000, "heap_free_block"), (0x170050000, "RtlFreeHeap")]}


REAL_PLACES = exitdump.Places


def places(maps):
    return REAL_PLACES(maps, SYMBOLS.get, HEADERS.get, lambda p: p in HEADERS)


def thread(rip, *words):
    return "THREAD tid=0x1 rip=%#018x rsp=0x0 rbp=0x0 gs=0x0\nSTACK\n%sEND\n" % (
        rip, "".join("%#018x\n" % w for w in words))


class Parse(unittest.TestCase):
    def test_maps_and_threads(self):
        maps, threads = exitdump.parse(MAPS + thread(0x10, 0x20, 0x30))
        self.assertEqual(len(maps), 5)
        self.assertEqual(maps[4], (0x7f0000200000, 0x7f0000300000, ""))
        self.assertEqual(threads, [(thread(0x10).splitlines()[0], [0x20, 0x30])])

    def test_stack_words_outside_a_thread_are_ignored(self):
        self.assertEqual(exitdump.parse("STACK\n0x1\nEND\n"), ([], []))


class Names(unittest.TestCase):
    def setUp(self):
        self.p = places(exitdump.parse(MAPS)[0])

    def test_pe_symbol_at_its_preferred_base(self):
        self.assertEqual(self.p.name(0x6fffffc20000 + 0x4f27b), "ntdll.dll!heap_free_block+0x27b")

    def test_anonymous_copy_of_an_image_is_named_by_its_size(self):
        # bcw.exe's sections are not in its file mapping: anonymous memory past the first page
        self.assertEqual(self.p.name(0x140002010), "bcw.exe!work_fn+0x10")

    def test_before_the_first_symbol_and_unix_side(self):
        self.assertEqual(self.p.name(0x140000010), "bcw.exe+0x10")
        self.assertEqual(self.p.name(0x7f0000000437), "libc.so.6+0x437")
        self.assertIsNone(self.p.name(0x7f0000200010))
        self.assertIsNone(self.p.name(0x5))

    def test_nm_and_objdump_readers(self):
        nm = mock.Mock(stdout="0000000140001000 T main\n0000000140000000 b .bss\nbad line\n0000000140000500 t ctor\n")
        dump = mock.Mock(stdout="ImageBase\t\t0000000140000000\nSizeOfImage\t\t00800000\n")
        with mock.patch.object(exitdump.subprocess, "run", return_value=nm):
            self.assertEqual(exitdump.nm_symbols(EXE), [(0x140000500, "ctor"), (0x140001000, "main")])
        with mock.patch.object(exitdump.subprocess, "run", return_value=dump):
            self.assertEqual(exitdump.objdump_header(EXE), (0x140000000, 0x800000))
        with mock.patch.object(exitdump.subprocess, "run", return_value=mock.Mock(stdout="")):
            self.assertEqual(exitdump.objdump_header(EXE), (0, 0))


class Report(unittest.TestCase):
    def write(self, d, name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def test_one_process_two_threads(self):
        with tempfile.TemporaryDirectory() as d:
            prefix = os.path.join(d, "7-export")
            self.write(d, "7-export.100.maps", MAPS)
            self.write(d, "7-export.100.101", thread(0x6fffffc20000 + 0x4f27b, 0x6fffffc20000 + 0x50010,
                                                     0x140002020, 0x7f0000200000))
            self.write(d, "7-export.100.102", thread(0x7f0000000437))
            self.write(d, "7-export.200.maps", "MAPS\n140000000-140001000 r--p 0 0:0 1 /x/other.exe\nEND MAPS\n")
            lines = exitdump.report(prefix, places=places)
            self.assertEqual(lines, [
                "== %s.100: 2 threads stopped" % prefix,
                "  tid=0x1  rip ntdll.dll!heap_free_block+0x27b",
                "      ntdll.dll!RtlFreeHeap+0x10",
                "      bcw.exe!work_fn+0x20",
                "  tid=0x1  rip libc.so.6+0x437 (Unix side)",
            ])
            self.assertEqual(exitdump.report(prefix, True, places)[-1], "  tid=0x1  rip libc.so.6+0x437")
            with mock.patch.object(exitdump, "Places", places), redirect_stdout(io.StringIO()) as out:
                exitdump.main([prefix, "--all"])
            self.assertIn("bcw.exe!work_fn+0x20", out.getvalue())

    def test_frames_are_capped(self):
        p = places(exitdump.parse(MAPS)[0])
        lines = exitdump.thread_lines(p, thread(0x140002000).splitlines()[0], [0x140002000] * 100)
        self.assertEqual(len(lines), exitdump.FRAMES + 1)


if __name__ == "__main__":
    unittest.main()
