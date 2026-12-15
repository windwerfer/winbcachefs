#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""The passphrase prompt at a real Windows console (docs/gaps.md G11), driven from Linux.

  console.py BUNDLE EXE IMG SSH...
        SSH... is an ssh command up to its destination; EXE and IMG are bcw.exe and the bundle's
        encrypted.img in the guest. Each case runs `EXE list -R IMG` through `SSH... -tt`, so that
        Windows' OpenSSH server gives it a pseudo console (ConPTY: conhost, as under Windows
        Terminal). What that console shows comes back to a terminal of our own, where the keys are
        typed once the prompt shows. The listing must be bcw on Linux's, recorded in BUNDLE.
        With a terminal, Windows' sshd ends every session with status 0: cmd prints bcw's.
        The control runs cmd's own prompt, `set /p`, which echoes: what is typed must be seen there,
        so that "not shown" at bcw's prompt means something.

Stdlib only; Unix only (pty).
"""

import os
import pty
import re
import select
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "corpus"))

import corpus  # noqa: E402

TIMEOUT = 120
COLUMNS = 1000  # wider than any line of the listing, so the console wraps none
WRONG = b"wrong " + corpus.PASSPHRASE
ENTER, END, BREAK = b"\r", b"\x1a\r", b"\x03"  # Enter; Ctrl-Z, Enter: end of input; Ctrl-C
PROMPT = b"Enter passphrase:"
# !errorlevel! is read when echo runs, %errorlevel% when cmd reads the line
REMOTE = 'cmd /v:on /c "%s list -R %s & echo bcw-exit=!errorlevel!"'
CONTROL = 'cmd /v:on /c "set /p typed=Enter passphrase: & echo bcw-exit=!errorlevel!"'
EXIT_LINE = re.compile(rb"bcw-exit=(-?\d+)$")


class Case:
    """Keys typed at each prompt; what must follow: the exit code, the prompts, the refusals, whether
    the console showed the keys."""
    def __init__(self, name, keys, code, prompts, incorrect, listed, said=b"", control=False):
        self.name, self.keys, self.code = name, keys, code
        self.prompts, self.incorrect, self.listed, self.said = prompts, incorrect, listed, said
        self.control = control


CASES = [
    Case("control: cmd's set /p", [WRONG.strip() + ENTER], 0, 1, 0, False, WRONG.strip(), control=True),
    Case("right", [corpus.PASSPHRASE.strip() + ENTER], 0, 1, 0, True),
    Case("wrong, then right", [WRONG.strip() + ENTER, corpus.PASSPHRASE.strip() + ENTER], 0, 2, 1, True),
    Case("wrong, then end of input", [WRONG.strip() + ENTER, END], corpus.Exit.OPEN, 2, 1, False,
         b"no_encryption_key"),
]


def plain(shown):
    """What the console showed as lines of text: ConPTY draws runs of spaces as cursor moves."""
    text = re.sub(rb"\x1b\[(\d*)C", lambda m: b" " * int(m.group(1) or 1), shown)
    text = re.sub(rb"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[=>]", b"", text)
    return [line.rstrip() for line in re.split(rb"\r*\n", text)]


def drive(cmd, keys):
    """@cmd on a terminal of its own, each of @keys typed at a prompt of its own: its exit code and
    all it showed; "timeout" if it does not end."""
    import fcntl
    import struct
    import termios
    terminal, stdio = pty.openpty()
    fcntl.ioctl(stdio, termios.TIOCSWINSZ, struct.pack("HHHH", 50, COLUMNS, 0, 0))
    p = subprocess.Popen(cmd, stdin=stdio, stdout=stdio, stderr=stdio, start_new_session=True)
    os.close(stdio)
    shown, typed, deadline = b"", 0, time.monotonic() + TIMEOUT
    try:
        while True:
            if time.monotonic() > deadline:
                return "timeout", shown
            if select.select([terminal], [], [], 0.05)[0]:
                try:
                    shown += os.read(terminal, 1 << 16)
                except OSError:  # the other side is closed: ssh has ended
                    return p.wait(), shown
            elif p.poll() is not None:
                return p.returncode, shown
            if typed < len(keys) and shown.count(PROMPT) > typed:
                os.write(terminal, keys[typed])
                typed += 1
    finally:
        p.kill()
        p.wait()
        os.close(terminal)


def exit_code(lines):
    """bcw's exit code, as cmd printed it after; None if it did not."""
    codes = [int(m.group(1)) for m in map(EXIT_LINE.search, lines) if m]
    return codes[-1] if codes else None


def in_order(want, got):
    """Whether every line of @want is among @got, in the same order."""
    it = iter(got)
    return all(any(line == g for g in it) for line in want)


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    bundle, exe, img, ssh = argv[0], argv[1], argv[2], argv[3:]
    answers = corpus.Bundle(bundle, None).answers
    listing = corpus.Recorded("native", answers)(["list", "-R", corpus.IMGS], ["encrypted.img"], corpus.PASSPHRASE)
    want = [line.rstrip() for line in listing.stdout.splitlines()]
    t = corpus.Tally()
    for case in CASES:
        remote = CONTROL if case.control else REMOTE % (exe, img)
        ended, shown = drive(ssh[:-1] + ["-tt", ssh[-1], remote], case.keys)
        lines = plain(shown)
        code = "timeout" if ended == "timeout" else exit_code(lines)
        good = t.check(code == case.code, "%s: exit %s, want %d" % (case.name, code, case.code))
        good &= t.check(shown.count(PROMPT) == case.prompts and shown.count(b"incorrect passphrase") == case.incorrect,
                        "%s: asked %d times, %d refusals; want %d and %d" % (
                            case.name, shown.count(PROMPT), shown.count(b"incorrect passphrase"),
                            case.prompts, case.incorrect))
        hidden = corpus.PASSPHRASE.strip() not in shown and WRONG.strip() not in shown
        good &= t.check(hidden != case.control, "%s: the console %s what was typed" % (
            case.name, "did not show" if case.control else "showed"))
        good &= t.check(in_order(want, lines) == case.listed and case.said in shown,
                        "%s: %s" % (case.name, "the listing is not Linux's" if case.listed else "an unexpected answer"))
        print("%-26s exit %-4s %s" % (case.name, code, corpus.ok(good)), flush=True)
        if not good:
            sys.stdout.write("--- the console showed\n%s\n" % b"\n".join(lines).decode(errors="replace"))
    print("console: checks %d, passes %d" % (t.checks, t.passes))
    for f in t.failures:
        print("FAIL:", f)
    return 0 if not t.failures else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
