#!/usr/bin/env python3
"""Typing indicator for claimed batch, no credential exposure.
Usage: typing.py start|stop"""
import json
import os
import subprocess
import sys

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
