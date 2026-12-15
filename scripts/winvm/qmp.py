# SPDX-License-Identifier: GPL-2.0
"""A minimal QMP client for the Windows test VM.

usage: qmp.py SOCKET COMMAND [ARGUMENTS-AS-JSON]   run one QMP command, print its result as JSON
       qmp.py SOCKET keys SECONDS KEY              press KEY twice a second for SECONDS
"""

import json
import socket
import sys
import time

KEY_INTERVAL = 0.5


class Qmp:
    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self.file = self.sock.makefile("rw", encoding="utf-8")
        self.read()
        self.run("qmp_capabilities")

    def read(self):
        while True:
            line = self.file.readline()
            if not line:
                raise ConnectionError("QEMU closed the QMP socket")
            msg = json.loads(line)
            if "event" not in msg:
                return msg

    def run(self, command, arguments=None):
        request = {"execute": command}
        if arguments:
            request["arguments"] = arguments
        self.file.write(json.dumps(request) + "\n")
        self.file.flush()
        reply = self.read()
        if "error" in reply:
            raise RuntimeError(f"{command}: {reply['error'].get('desc', reply['error'])}")
        return reply.get("return")


def press(qmp, seconds, key):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qmp.run("send-key", {"keys": [{"type": "qcode", "data": key}]})
        time.sleep(KEY_INTERVAL)


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__.strip())
    try:
        qmp = Qmp(argv[1])
        if argv[2] == "keys" and len(argv) == 5:
            press(qmp, float(argv[3]), argv[4])
            return
        arguments = json.loads(argv[3]) if len(argv) > 3 else None
        print(json.dumps(qmp.run(argv[2], arguments)))
    except (OSError, ConnectionError, RuntimeError, ValueError) as err:
        sys.exit(f"qmp: {err}")


if __name__ == "__main__":
    main(sys.argv)
