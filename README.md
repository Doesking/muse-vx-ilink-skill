# muse-vx-ilink-skill

A deployment & operations **Skill** for connecting [Muse](https://muse.ai)
to WeChat via `muse-vx-ilink`, a bridge built on Tencent's official
iLink (ClawBot) protocol — no OpenClaw required.

Once deployed, the owner can message Muse directly from WeChat:
the bridge long-polls iLink, wakes a Muse worker through an event
hook, and replies in WeChat with idempotent sends.

## What's in this repo

| File | Purpose |
|---|---|
| `SKILL.md` | The Skill itself: step-by-step deployment, reply protocol, security rules, troubleshooting |
| `read-msgs.py` / `send-reply.py` / `typing-indicator.py` | Credential-safe queue helpers the worker uses instead of touching raw queue/token files (SKILL.md item 9) |
| `.gitignore` | Guarantees credentials and runtime data can never be committed |

This repo intentionally does **not** redistribute the upstream
`muse-vx-ilink` client (`ilink.py`) and contains **no** credentials.
Get the client package from its original distribution channel, then
follow `SKILL.md`.

## Highlights

- **Network-light**: outbound HTTPS only
  (`ilinkai.weixin.qq.com`, plus `novac2c.cdn.weixin.qq.com` for
  media). No public IP, inbound ports, or specific VPN/proxy.
- **Owner-only**: first-sender binding creates a one-person
  whitelist; strangers are silently dropped.
- **Reliable replies**: atomic queue claiming, burst merging,
  idempotency keys with stable `client_id` dedupe, warm-wait worker
  reuse, and a watchdog for dead pollers.
- **Fast replies by default**: deployment automatically applies the
  reply-latency optimizations — non-blocking typing keep-alive (no
  "cannot connect" placeholder, and typing never delays the worker
  wake), parallel media downloads, image previews / video frame
  extraction for cheap worker reads, a 7-minute warm window,
  shorter retry backoff, 3-minute stale-worker recovery (a stalled
  worker no longer leaves the owner waiting 10 minutes; the stale
  batch merges at the queue head and idempotent sends prevent
  double replies), and a hook worker prompt that actually
  uses the previews/frames and sends a progress bubble on long
  tasks — verified by marker greps, idempotency checks, and a
  synthetic-media smoke test before login. See "Performance
  defaults" in `SKILL.md`.
- **Media that does not silently vanish**: inbound image/file/video
  downloads fall back across `full_url` → CDN query-param →
  thumbnail, try every shipped AES key encoding and a
  mode/padding/key-derivation decrypt matrix (validated, never
  garbage), and surface a sanitized `media_error` to the worker
  plus `MEDIA_ERROR:` lines in `poll.log` — a failed photo is
  diagnosable instead of arriving as a bare `[图片]` placeholder.
  See item 10 in `SKILL.md`.
- **Credential hygiene**: `data/` (session, tokens, owner binding)
  is git-ignored and must never be shared, logged, or committed.

## Quick start

1. Unpack `muse-vx-ilink` (e.g. `~/workspace/muse-vx-ilink`).
2. Create a venv and install `requirements.txt`
   (`cryptography`, `qrcode[pil]`).
3. Apply the Performance defaults in `SKILL.md` (idempotent;
   skipped automatically when upstream already includes them) —
   including the hook worker prompt — and run their verification
   checks (marker greps, `preflight`, synthetic-media smoke).
4. QR login (`qrcode` → `login`) and owner binding (`bind`).
5. Register `examples/muse-hook/ilink-watch.sh` as the Muse event
   hook poller (wrapper exports `ILINK_DATA_DIR`,
   `ILINK_HOOK_STATE_DIR`, `ILINK_CLIENT`) and add a periodic
   `ilink.py watchdog` check.
6. Send yourself a WeChat message and watch Muse reply.

Full details, the worker reply protocol, and troubleshooting live in
[`SKILL.md`](SKILL.md).

## Security note

`data/session.json` is a login credential equivalent to being signed
in to WeChat as the bot. Treat the whole `data/` directory as
private: never commit it, upload it, or paste tokens into chat.
Disabling the hook stops all traffic; deleting the install directory
fully uninstalls the bridge.
