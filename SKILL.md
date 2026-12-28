---
name: muse-vx-ilink-deploy
description: Deploy and operate a Muse WeChat bridge based on muse-vx-ilink (Tencent iLink / ClawBot protocol): environment checks, QR login, owner binding, polling hook, replying, watchdog, and troubleshooting. Use when a user asks to connect Muse to WeChat, reinstall the bridge, or diagnose token expiry / polling failures.
---

# Muse × WeChat (iLink) Deployment Skill

Deploy `muse-vx-ilink` so Muse can receive and reply to the owner's
WeChat messages through Tencent's iLink (ClawBot) protocol.
This skill is deployment/operations guidance only: it does **not**
redistribute the upstream `ilink.py` client and never contains any
login credential. Obtain the `muse-vx-ilink` package from its original
distribution channel before starting.

## Security red lines (non-negotiable)

- `data/session.json`, any token, and any `context_token` are login
  credentials. Never commit them to git, paste them into chat, write
  them into memory files, or include them in logs/screenshots.
- Only reply to the bound owner (`data/owner.json` → `owner_id`).
  Silently drop messages from anyone else. Never approve a new sender
  from inside WeChat.
- Before publishing anything derived from a live install, grep the
  tree for `session.json`, `context_token`, `owner_id` values, and
  `@im.wechat` identifiers, and confirm `data/` is git-ignored.

## Network requirements

- Outbound HTTPS only; no public IP, inbound port, or port forwarding
  (the bridge long-polls for new messages).
- The host must reach `ilinkai.weixin.qq.com`; sending/receiving
  images and files also uses `novac2c.cdn.weixin.qq.com`.
- No specific VPN/proxy is required, but firewalls/proxies must not
  block the two domains above. Keep the egress IP/region reasonably
  stable; frequent changes can force a re-scan login.
- The owner's phone only needs normal WeChat connectivity.

## Prerequisites

- Linux host with Python 3 and `venv` support.
- The `muse-vx-ilink` package unpacked, e.g. at
  `~/workspace/muse-vx-ilink`, containing `ilink.py`,
  `ilink-client.py`, `requirements.txt`, and
  `examples/muse-hook/` (`ilink-watch.sh`, `ilink-warm-wait.sh`).
- A Muse event hook that can run a polling script and wake a worker
  (the example scripts assume `~/hooks/state/` for queue files).

## Install

```bash
cd ~/workspace/muse-vx-ilink
python3 -m venv venv
./venv/bin/pip install -r requirements.txt   # cryptography, qrcode[pil]
export ILINK_DATA_DIR="$PWD/data"
./venv/bin/python ilink.py preflight        # Python, deps, network, writable dirs
```

Fix every `preflight` failure before continuing; do not skip ahead to
login on a broken environment.

## QR login and owner binding

```bash
./venv/bin/python ilink.py qrcode           # prints QR_CODE:<id>, saves QR image
./venv/bin/python ilink.py login <qrcode>   # poll until the owner scans & confirms
./venv/bin/python ilink.py bind             # one binding window: first sender = owner
```

1. Show the QR image to the owner in the main chat; only the owner
   scans it with WeChat.
2. After login, run `bind` and have the owner send the first message
   from WeChat; that sender becomes the whitelisted owner.
3. Verify `data/owner.json` exists. Never display its contents in
   chat or commit it.

## Wire up the polling hook

- Register `examples/muse-hook/ilink-watch.sh` as the hook polling
  script. It long-polls iLink, writes new owner messages to
  `~/hooks/state/ilink-pending.json`, and wakes a worker.
- Add a watchdog check every ~15 minutes
  (`ilink.py watchdog`) so a dead poller is detected and reported.
- Disabling the hook stops all receiving/sending; deleting the
  install directory (including `data/`) fully uninstalls.

## Worker reply protocol

1. Atomically claim the queue:
   `mv ~/hooks/state/ilink-pending.json ~/hooks/state/ilink-processing.json`
   — if the `mv` fails, another worker claimed it; exit quietly.
   `touch` the processing file about every 60 s while working.
2. Read `msgs`; reply only to the owner in `data/owner.json`.
3. Before sending, re-check for a new pending file and merge
   follow-up messages (max 3 rounds) so a burst gets one reply.
   Open any `media_path` attachment before answering; for voice use
   the transcript; if a quoted message is unavailable, say so
   instead of guessing.
4. Send with the batch's first `message_id` as the idempotency key,
   body via stdin:

   ```bash
   cd ~/workspace/muse-vx-ilink
   ILINK_DATA_DIR="$PWD/data" ./venv/bin/python ilink.py send \
     <from_user_id> <context_token> - --key <first_message_id>
   ```

   Split bubbles use `--key <id>-1`, `<id>-2`, … Never manually
   retry a failed send — the client already retries with a stable
   `client_id` for server-side dedupe.
5. If generating a reply takes >30 s, refresh the typing indicator
   (`ilink.py typing <owner_id> start`, then `stop` after sending).
6. Delete the processing file, then run
   `examples/muse-hook/ilink-warm-wait.sh`: on `NEW_MESSAGES` claim
   and handle the next batch; on `IDLE_TIMEOUT` / `TOTAL_CAP` exit.

## Health checks

```bash
./venv/bin/python ilink.py health       # auth, queue, last poll
./venv/bin/python ilink.py stats        # offline snapshot of activity
./venv/bin/python ilink.py smoke-test   # end-to-end send check to owner
```

## Troubleshooting

| Symptom | Action |
|---|---|
| `token_expired` | Report to the owner in the main chat; re-run QR login. Do not loop-retry. |
| Polling keeps failing | Check outbound HTTPS to `ilinkai.weixin.qq.com`, proxy/firewall rules, and `ilink.py health`. |
| Messages arrive but no reply | Check the hook is enabled, the pending/processing queue files, and that the sender matches `owner_id`. |
| Duplicate replies | Ensure sends use `--key <first_message_id>` and failed sends are not manually retried. |
| Media send/receive fails | Check reachability of `novac2c.cdn.weixin.qq.com`. |
| Worker seems stuck | Check processing-file heartbeat age; watchdog alerts on stale hooks. |

## Uninstall / rollback

- Stop the hook first, then remove the install directory.
- `ilink.py rollback` restores `ilink.py` and hook scripts from the
  newest local `.bak-*` backup after a bad update.
