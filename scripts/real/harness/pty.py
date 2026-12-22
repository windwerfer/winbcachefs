# SPDX-License-Identifier: GPL-2.0
"""Run a command on a pseudo-terminal and type the corpus's test passphrase at its "Passphrase" prompt:
test-real.ps1 -Encrypted reads it with Read-Host -AsSecureString, which wants a console, not a pipe.
usage: python3 -I pty.py COMMAND [ARGS...]; prints what the terminal showed, exits with the command's code."""
import os
import pty
import sys
import time

PASSPHRASE = b"test-only passphrase"  # bcachefs-test-images' locked rows (corpus.py PASSPHRASE), no newline


def main(argv):
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp(argv[0], argv)
    shown, sent = b"", False
    while True:
        try:
            data = os.read(fd, 4096)
        except OSError:  # the child closed the terminal
            break
        if not data:
            break
        shown += data
        if not sent and b"Passphrase" in shown:
            time.sleep(0.5)  # Read-Host switches the terminal to raw input after printing the prompt
            os.write(fd, PASSPHRASE + b"\r")
            sent = True
    _, status = os.waitpid(pid, 0)
    sys.stdout.write(shown.decode(errors="replace"))
    return os.waitstatus_to_exitcode(status)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
