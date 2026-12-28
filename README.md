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
- **Credential hygiene**: `data/` (session, tokens, owner binding)
  is git-ignored and must never be shared, logged, or committed.

## Quick start

1. Unpack `muse-vx-ilink` (e.g. `~/workspace/muse-vx-ilink`).
2. Create a venv and install `requirements.txt`
   (`cryptography`, `qrcode[pil]`).
3. Run `ilink.py preflight`, then QR login (`qrcode` → `login`)
   and owner binding (`bind`).
4. Register `examples/muse-hook/ilink-watch.sh` as the Muse event
   hook poller and add a periodic `ilink.py watchdog` check.
5. Send yourself a WeChat message and watch Muse reply.

Full details, the worker reply protocol, and troubleshooting live in
[`SKILL.md`](SKILL.md).

## Security note

`data/session.json` is a login credential equivalent to being signed
in to WeChat as the bot. Treat the whole `data/` directory as
private: never commit it, upload it, or paste tokens into chat.
Disabling the hook stops all traffic; deleting the install directory
fully uninstalls the bridge.
