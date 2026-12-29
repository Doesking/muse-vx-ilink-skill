#!/usr/bin/env python3
"""Send a WeChat reply for the claimed batch without exposing credentials.

Reads from_user_id / context_token / first message_id from
~/hooks/state/ilink-processing.json internally; the worker passes only
the reply body on stdin and an optional key suffix (-1/-2 for bubbles).
Usage: send-reply.py [key-suffix] < body.txt
Prints only ilink.py's result line (SEND_OK / SEND_ERROR ...).
"""
import json
import os
import subprocess
import sys

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, "hooks", "state")
BASE = os.path.join(HOME, "workspace", "muse-vx-ilink")

suffix = sys.argv[1] if len(sys.argv) > 1 else ""
body = sys.stdin.read()
msgs = json.load(open(os.path.join(STATE, "ilink-processing.json")))["msgs"]
first = msgs[0]
key = str(first["message_id"]) + suffix
env = dict(os.environ, ILINK_DATA_DIR=os.path.join(BASE, "data"))
r = subprocess.run(
    [os.path.join(BASE, "venv", "bin", "python"),
     os.path.join(BASE, "ilink.py"), "send",
     first["from_user_id"], first["context_token"], "-", "--key", key],
    input=body, capture_output=True, text=True, env=env, cwd=BASE)
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
raise SystemExit(r.returncode)
