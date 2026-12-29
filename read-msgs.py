#!/usr/bin/env python3
"""Print pending/processing WeChat msgs WITHOUT credentials.

context_token / from_user_id never reach stdout: the worker agent only
sees message content plus is_owner. This avoids tool results carrying
credential-shaped values, which trip the runtime security check.
Usage: read-msgs.py [processing|pending|<path>]
"""
import json
import os
import sys

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, "hooks", "state")
DATA = os.path.join(HOME, "workspace", "muse-vx-ilink", "data")

arg = sys.argv[1] if len(sys.argv) > 1 else "processing"
path = {"processing": os.path.join(STATE, "ilink-processing.json"),
        "pending": os.path.join(STATE, "ilink-pending.json")}.get(arg, arg)

try:
    owner_id = json.load(open(os.path.join(DATA, "owner.json"))).get("owner_id")
except Exception:
    owner_id = None

try:
    msgs = json.load(open(path)).get("msgs", [])
except FileNotFoundError:
    print(json.dumps({"msgs": [], "note": "no file"}))
    raise SystemExit(0)

SAFE = ("kind", "message_id", "text", "quoted_text", "quoted_kind",
        "quoted_title", "quoted_media_path", "quoted_fragment",
        "media_path", "preview_path", "frame_paths", "video_meta",
        "media_error", "media_bytes", "width", "height",
        "voice_text", "voice_duration_ms", "file_name", "ts", "timestamp")
out = []
for m in msgs:
    item = {k: m[k] for k in SAFE if k in m}
    item["is_owner"] = bool(owner_id) and m.get("from_user_id") == owner_id
    out.append(item)
print(json.dumps({"msgs": out}, ensure_ascii=False))
