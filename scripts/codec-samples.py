#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""The three compressed test samples of the Windows decompressors, readable.

os/windows_user/testdata/seeded.{lz4,deflate,zst} in the engine tree are the same 4 KiB (plain() below), compressed on
Linux by the system's liblz4, zlib and libzstd: the tests prove that our Windows decompressors read what those made.

  codec-samples.py show        print the plain content of the samples, unpacked by the same three libraries
  codec-samples.py check       make them again: the same bytes?
  codec-samples.py write DIR   make them again in DIR

Another version of a library may compress to other bytes, which is no error as long as `show` agrees with plain().
"""

import ctypes
import ctypes.util
import sys
import zlib
from pathlib import Path

TESTDATA = Path(__file__).resolve().parent.parent / "bcachefs-tools/os/windows_user/testdata"
SIZE = 4096


def plain():
    """Text; every fourth 256 bytes are pseudo-random. The same as seeded() in compress_tests.rs."""
    text = b"bcachefs-windows "
    x = 0x5EED
    out = bytearray()
    for i in range(SIZE):
        x = (x * 6364136223846793005 + 1442695040888963407) % 2**64
        out.append(text[i % len(text)] if i // 256 % 4 != 3 else x >> 56)
    return bytes(out)


def library(name):
    path = ctypes.util.find_library(name)
    if not path:
        sys.exit(f"codec-samples: lib{name} is not installed")
    return ctypes.CDLL(path)


def call(function, restype, *args):
    function.restype = restype
    return function(*args)


def lz4(data):
    out = ctypes.create_string_buffer(2 * SIZE)
    n = call(library("lz4").LZ4_compress_default, ctypes.c_int, data, out, len(data), len(out))
    return out.raw[:n]


def unlz4(data):
    out = ctypes.create_string_buffer(SIZE)
    n = call(library("lz4").LZ4_decompress_safe, ctypes.c_int, data, out, len(data), SIZE)
    return out.raw[:max(n, 0)]


def deflate(data):
    c = zlib.compressobj(6, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()


def inflate(data):
    return zlib.decompress(data, -15)


def zstd(data):
    out = ctypes.create_string_buffer(2 * SIZE)
    size = ctypes.c_size_t
    n = call(library("zstd").ZSTD_compress, size, out, size(len(out)), data, size(len(data)), 3)
    return out.raw[:n]


def unzstd(data):
    out = ctypes.create_string_buffer(SIZE)
    size = ctypes.c_size_t
    n = call(library("zstd").ZSTD_decompress, size, out, size(SIZE), data, size(len(data)))
    return out.raw[:n] if n <= SIZE else b""


SAMPLES = {"seeded.lz4": (lz4, unlz4), "seeded.deflate": (deflate, inflate), "seeded.zst": (zstd, unzstd)}


def readable(data):
    """One line for each 64 bytes, a dot for what is no printable character."""
    rows = (data[at:at + 64] for at in range(0, len(data), 64))
    return "\n".join("".join(chr(b) if 32 <= b < 127 else "." for b in row) for row in rows)


def main(args):
    if args == ["show"]:
        for name, (_, unpack) in SAMPLES.items():
            data = unpack((TESTDATA / name).read_bytes())
            print(f"{name}: {len(data)} bytes, {'as' if data == plain() else 'NOT as'} plain() makes them")
        print(readable(plain()))
        return 0
    if args == ["check"]:
        wrong = 0
        for name, (pack, _) in SAMPLES.items():
            same = pack(plain()) == (TESTDATA / name).read_bytes()
            wrong += not same
            print(f"{name}: {'the same bytes' if same else 'OTHER bytes'}")
        return int(wrong > 0)
    if len(args) == 2 and args[0] == "write":
        for name, (pack, _) in SAMPLES.items():
            (Path(args[1]) / name).write_bytes(pack(plain()))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
