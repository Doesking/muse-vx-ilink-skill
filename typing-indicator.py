#!/usr/bin/env python3
"""Typing indicator for claimed batch, no credential exposure.

Named typing-indicator.py, NEVER typing.py: this file sits next to
ilink.py, whose directory is sys.path[0] at poll time, so a
typing.py here shadows the stdlib typing module. cryptography
imports typing during media decrypt, which executed this helper
instead and killed every inbound image with
FileNotFoundError@<module>:11 (2026-12-29).
Usage: typing-indicator.py start|stop"""
import json
import os
import subprocess
import sys

def main():
    HOME = os.path.expanduser("~")
    BASE = os.path.join(HOME, "workspace", "muse-vx-ilink")
    msgs = json.load(open(os.path.join(HOME, "hooks", "state",
                                       "ilink-processing.json")))["msgs"]
    env = dict(os.environ, ILINK_DATA_DIR=os.path.join(BASE, "data"))
    r = subprocess.run([os.path.join(BASE, "venv", "bin", "python"),
                        os.path.join(BASE, "ilink.py"), "typing",
                        msgs[0]["from_user_id"], sys.argv[1]],
                       capture_output=True, text=True, env=env, cwd=BASE)
    sys.stdout.write(r.stdout)
    raise SystemExit(r.returncode)


if __name__ == "__main__":
    main()
