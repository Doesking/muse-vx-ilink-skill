---
name: muse-vx-ilink-deploy
description: Deploy and operate a Muse WeChat bridge based on muse-vx-ilink (Tencent iLink / ClawBot protocol): environment checks, QR login, owner binding, polling hook, replying, watchdog, reply-latency optimizations (applied automatically during deployment), and troubleshooting. Use when a user asks to connect Muse to WeChat, reinstall the bridge, or diagnose token expiry / polling failures / slow replies.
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

- Linux host with Python 3 and `venv` support, plus `bash`, `jq`,
  `flock` (util-linux), and `timeout` (coreutils) on PATH — the hook
  scripts shell out to all four and fail closed without them.
- `ffmpeg` / `ffprobe` on PATH (recommended): enables video metadata +
  frame extraction. Without them the bridge still works; video entries
  simply carry no `frame_paths`. Pillow comes in via `qrcode[pil]` and
  powers image previews.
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
```

Then apply the Performance defaults below and run their verification
(including `preflight`) before QR login. Fix every failure before
continuing; do not skip ahead to login on a broken environment.

## Performance defaults (apply automatically during deployment)

These reply-latency optimizations are part of deployment, not optional
tuning. A fresh install must end up with all of them active; do not
wait for the owner to complain about slow replies or the WeChat
"cannot connect" placeholder first. Apply them right after unpacking
the package and installing dependencies, before QR login.

How to apply, for each item: (1) check whether it is already present
(marker greps in the verification list below) — newer upstream
packages may already include it, in which case change nothing;
(2) if missing, back up the file first (timestamped copy under
`backups/`, never inside `data/`), then patch it; (3) verify with the
checks below. Patching must be idempotent: running deployment twice
must not duplicate code. Never overwrite a newer upstream file
wholesale with an older local copy — apply the smallest change that
achieves the behavior, and report to the owner which items were
applied vs. already present.

1. **Typing keep-alive (kills the "cannot connect" placeholder).**
   WeChat expires the typing indicator; a slow worker with no typing
   refresh makes the client show a "temporarily cannot connect"
   placeholder. The hook script (`ilink-watch.sh`) must light
   `typing start` the moment a batch lands (force, no throttle), and
   re-light it at most every ~40 s while a batch sits in pending or
   processing. The throttle clock must be read fresh inside the
   keep-alive function, not reused from script start — a long poll
   can hold the script ~35 s, so a start-of-script timestamp is
   already stale when a batch lands. Typing is decoration and must
   never delay commit/wake/poll: fire it in the background bounded
   by `timeout 10`, with the single-instance/driver lock fds closed
   (`8>&- 9>&-`) so the orphan cannot hold those locks after the
   hook script exits. The worker likewise refreshes typing about
   every 45 s during long work and stops it after sending.
2. **Parallel media downloads.** In `ilink.py` poll, inbound
   image/file/video/voice downloads run in a thread pool (max 4)
   instead of strictly serially, and typing is lit (best-effort, in a
   daemon thread, printing nothing — poll stdout is machine-readable
   JSON) before downloads finish. Only media batches light typing
   inside poll: a text batch lands immediately and the hook script
   force-lights it on landing, while a daemon thread for text would
   race process exit and usually be killed mid-request. Downloaded
   filenames need millisecond timestamp + ≥32 random bits — parallel
   same-second downloads must not collide and overwrite a sibling
   attachment. The quote-cache `media_path` is assigned after the
   parallel phase in original item order, so it never depends on
   which download finished last.
3. **Media read-optimization.** Each downloaded image gains
   `width`/`height`/`media_bytes` and, when its long edge exceeds
   2048 px, an EXIF-orientation-corrected JPEG `preview_path`
   (quality 82, mode 0600) so the worker reads the cheap preview
   first. Each video gains `video_meta` (duration/size via ffprobe)
   and up to 6 evenly spaced `frame_paths` (max width 1280) so the
   worker reads frames directly instead of improvising ffmpeg per
   message. All preprocessing is best-effort and never raises; a
   missing ffmpeg/Pillow just yields fewer fields, and `media_path`
   (the original) stays authoritative. Media pruning must also age
   out `media/frames/**` and drop emptied frame dirs, or extracted
   frames accumulate forever.
4. **Warm-wait defaults.** `ilink-warm-wait.sh` defaults:
   `ILINK_WARM_IDLE=420` (7 min warm window), `ILINK_WARM_POLL=2`,
   `ILINK_WARM_TOTAL=1800`. A follow-up message inside the window is
   handled by the already-warm worker instead of a cold start.
5. **Shorter retry backoff.** Media-download retry sleep is
   `1 * (attempt + 1)` seconds; the send path waits 2 s before its
   single internal retry. Idempotency is unchanged: the retry reuses
   the same `client_id`, and a failed send is still never manually
   retried.
6. **Hook environment.** The hook wrapper exports `ILINK_DATA_DIR`
   (the bridge `data/` dir), `ILINK_HOOK_STATE_DIR` (`~/hooks/state`),
   and `ILINK_CLIENT` pointing at `ilink-client.py` (the venv-hopping
   launcher). If `ILINK_CLIENT` is unset, `ilink-watch.sh` falls back
   to `~/workspace/muse-vx-ilink/ilink-client.py` when present —
   defaulting to `$ILINK_DATA_DIR/ilink.py` breaks fresh deploys,
   since no such file exists in the data dir.
7. **Hook worker prompt.** The optimizations only pay off if the
   worker prompt registered with the hook tells the worker to use
   them. The prompt must include, verbatim in substance: claim the
   queue atomically and `touch` the processing file ~every 60 s
   (and before any tool call that may run >60 s; merged follow-up
   batches go into the same processing file, never an orphan
   `processing-2` the recovery path cannot see);
   reply only to the owner; merge burst follow-ups before sending
   (max 3 rounds, one reply per batch); read images via
   `preview_path` first (original only if unclear), videos via
   `frame_paths` + `video_meta` (never re-extract frames ad hoc),
   voice via transcript, and say so when a quoted message is
   unavailable instead of guessing; send with the first
   `message_id` as idempotency key (split bubbles `-1`, `-2`, …),
   never manually retry a failed send; if work will take >60 s,
   send one short progress bubble first (key `-1`, final result
   `-2`, `-3`, …) and refresh `typing start` ~every 45 s, `stop`
   after sending; finally delete the processing file and run
   `ilink-warm-wait.sh` (`NEW_MESSAGES` → claim and continue,
   `IDLE_TIMEOUT` / `TOTAL_CAP` → exit quietly). A deployment whose
   hook prompt still says "open `media_path`" or "typing if >30 s"
   is not finished, however good the code patches are.
8. **Fast stale-worker recovery.** A worker that claims a batch
   renews its lease by `touch`ing the processing file ~every 60 s
   (item 7), so `ilink-watch.sh` must reclaim a processing file
   whose ctime is ≥180 s old (`ILINK_STALE_PROC_SECS`, default
   180) instead of waiting 10 minutes — a stalled worker otherwise
   leaves the owner in silence for the full old threshold, which
   reads as "replies are slow" even when polling is instant.
   Compare ctime (`stat -c %Z`), never mtime: claiming by `mv`
   preserves the batch's landing mtime but refreshes ctime, and
   each `touch` refreshes it again. If a newer batch is already
   pending, merge the stale batch at the head of the queue
   (`jq -s '{msgs: (.[0].msgs + .[1].msgs)}'`); never `mv` over
   the pending file, and if the merge fails keep both files and
   retry next round. Reprocessing is safe because sends are
   idempotent (first `message_id` key, stable `client_id` dedupe),
   so a falsely reclaimed long task cannot double-reply. The
   `stuck_alert` wake threshold follows the same 180 s value.

9. **Credential-safe queue access (required).** The pending/
   processing queue files embed each message's `context_token`
   (a credential-shaped value). If the worker agent `cat`s the raw
   queue JSON, the token lands in a tool result and the runtime
   security check can reject the whole batch — the owner sees
   silence and the batch stays stuck. Never let the worker read
   the raw queue, `owner.json`, or `session.json`. Ship the three
   helpers from this repo next to `ilink.py` and put them in the
   hook prompt: `read-msgs.py processing|pending` prints msgs
   with credentials stripped (`is_owner` instead of sender id),
   `send-reply.py [key-suffix]` reads recipient/token/key from
   the processing file internally and takes the body on stdin,
   `typing-indicator.py start|stop` does the same for the typing
   indicator. Helper names must never collide with stdlib modules
   (item 11).
   `read-msgs.py` must pass through `media_error`, `media_bytes`,
   `width`/`height`, and the quoted-media fields (item 10) — a
   whitelist that drops `media_error` blinds the worker exactly
   when a download fails.

10. **Media download/decrypt resilience + error surfacing
    (required).** An inbound image whose download or decrypt fails
    must never arrive as a bare `[图片]` placeholder with no
    diagnosable cause (observed live 2026-12-29: the photo
    downloaded intact but AES decryption failed, and the reason
    was swallowed twice — poll stderr discarded by the hook
    script, `media_error` filtered out by `read-msgs.py`).
    Required behavior in `ilink.py`:
    - `download_media_item` returns `(path, None)` or
      `(None, sanitized_error)`; poll stores the error as
      `entry["media_error"]`. Errors carry labels, HTTP status,
      byte counts, key-candidate lengths, and item/media **key
      names** only — never URLs (the encrypted query param is
      credential-shaped) or key material. Exception strings are
      reduced to the exception type name for the same reason.
    - URL candidates in order: primary `media.full_url`, then the
      `encrypt_query_param` CDN form, then `thumb_media` (a
      thumbnail beats a lost photo). HTTP 4xx fails fast to the
      next candidate instead of retrying a dead URL; 5xx/network
      errors keep the resume-retry loop.
    - Key candidates from every shipped encoding: bare hex
      `aeskey`, base64(raw16), base64(hex32), base64(raw32),
      URL-safe base64, double-base64. Collect all, dedupe, and let
      validation decide — never raise on the first unparsable one.
    - Decrypt variant matrix, in phases: (1) AES-ECB/CBC-IV0/
      CBC-IVkey × PKCS7 across key candidates and derivations
      (md5(key), md5(hexkey), sha256(key)[:16], reversed key);
      padding validity is the acceptance test. (2) No-padding
      variants, accepted only on full-image plausibility (magic +
      JPEG EOI + PIL decode verify) — magic alone false-accepts,
      because CBC-IV0 and ECB share the first block. Also accept
      plaintext-as-is when the CDN object was never encrypted.
      Log the winning variant (`MEDIA_RECOVERED:... via <label>`)
      so the fix is known, not guessed; never write a file whose
      decrypt did not validate.
    - `ilink-watch.sh` captures poll stderr and appends only
      `MEDIA_ERROR:` / `MEDIA_RECOVERED:` /
      `MEDIA_PREPROCESS_ERROR:` lines (truncated) to `poll.log`;
      all other stderr is still discarded so credential-shaped
      content cannot land in logs.
    - Note the loss boundary: once poll commits the cursor, a
      failed item's raw download info is gone and the photo cannot
      be recovered from the bridge — the owner must resend. That
      is why the fallbacks above run inside poll, before commit.

11. **Never name a helper after a stdlib module (required).**
    Helpers ship next to `ilink.py`, whose directory is
    `sys.path[0]` when poll runs — so a helper called `typing.py`
    shadows the stdlib `typing` module. `cryptography` imports
    `typing` during media decrypt, which executed the helper's top
    level instead: it tried to open the (not yet existing)
    processing queue and every inbound image died with
    `decrypt exception:FileNotFoundError@<module>:11`, while text
    kept working because it never imports `cryptography`
    (observed live 2026-12-29, ~2 h of lost images; earlier
    decrypt-variant work was chasing a symptom). Rules: helpers use
    non-stdlib names (`typing-indicator.py`, `read-msgs.py`,
    `send-reply.py`); helper bodies sit behind a `__main__` guard
    so an accidental import is harmless; delete stale
    `__pycache__/typing*.pyc` after a rename; `ilink.py preflight`
    fails on any stdlib-named `.py` next to `ilink.py`
    (`no stdlib shadow` check) and reports a non-ImportError
    cryptography import failure as a probable shadow.

Verify before login (all must pass):

```bash
grep -q typing_keepalive examples/muse-hook/ilink-watch.sh
grep -q 'timeout 10 python3 "$CLIENT" typing' examples/muse-hook/ilink-watch.sh
grep -q _preprocess_media ilink.py && grep -q ThreadPoolExecutor ilink.py
grep -q 'ILINK_WARM_IDLE:-420' examples/muse-hook/ilink-warm-wait.sh
grep -q 'ILINK_WARM_POLL:-2' examples/muse-hook/ilink-warm-wait.sh
grep -q 'ILINK_STALE_PROC_SECS:-180' examples/muse-hook/ilink-watch.sh
grep -q 'def _decrypt_variants' ilink.py && grep -q 'def _aes_key_candidates' ilink.py
grep -q 'media_error' ilink.py && grep -q 'media_error' read-msgs.py
grep -q 'MEDIA_ERROR' examples/muse-hook/ilink-watch.sh
grep -q 'no stdlib shadow' ilink.py && test ! -e typing.py
# Idempotency: re-running deployment must not duplicate definitions
test "$(grep -c '^def _preprocess_media' ilink.py)" = 1
test "$(grep -c '^def _decrypt_variants' ilink.py)" = 1
test "$(grep -c '^typing_keepalive()' examples/muse-hook/ilink-watch.sh)" = 1
bash -n examples/muse-hook/ilink-watch.sh examples/muse-hook/ilink-warm-wait.sh
./venv/bin/python -m py_compile ilink.py
ILINK_DATA_DIR="$PWD/data" ./venv/bin/python ilink.py preflight
ILINK_DATA_DIR="$PWD/data" ./venv/bin/python ilink.py prune-media --dry-run
```

Plus a synthetic-media smoke check in a throwaway data dir (never
the real `data/`): a >2048 px image must gain a `preview_path`, and
when ffmpeg is available a short video must gain `video_meta` and
6 `frame_paths`:

```bash
SMOKE=$(mktemp -d)
ILINK_DATA_DIR="$SMOKE/data" ./venv/bin/python - "$SMOKE" <<'PY'
import importlib.util, os, subprocess, sys
smoke = sys.argv[1]
spec = importlib.util.spec_from_file_location("ilink", "ilink.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
from PIL import Image
img = os.path.join(smoke, "big.jpg")
Image.new("RGB", (3000, 1000), (30, 90, 160)).save(img, quality=90)
info = mod._preprocess_media(img, 2)
assert info.get("width") == 3000 and os.path.isfile(info["preview_path"]), info
vid = os.path.join(smoke, "clip.mp4")
subprocess.run(["ffmpeg", "-v", "quiet", "-f", "lavfi", "-i",
                "testsrc=duration=3:size=640x360:rate=10", "-y", vid],
               check=True)
vinfo = mod._preprocess_media(vid, 5)
assert vinfo["video_meta"]["duration_s"] > 0, vinfo
assert len(vinfo["frame_paths"]) == 6, vinfo
print("SMOKE_OK")
PY
rm -rf "$SMOKE"
```

If any check fails, fix it before QR login — a bridge that logs in
but replies slowly is a failed deployment.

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
   Open any media attachment before answering: images via
   `preview_path` first (fall back to `media_path` if unclear),
   videos via `frame_paths` + `video_meta` (do not re-extract frames
   ad hoc); for voice use the transcript; if a quoted message is
   unavailable, say so instead of guessing.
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
5. Keep the typing indicator alive during long work: refresh
   `ilink.py typing <owner_id> start` about every 45 s, `stop` after
   sending. If the task will take >60 s, first send one short
   progress bubble (key `<id>-1`; the final result then uses
   `<id>-2`, `<id>-3`, …) so the owner is not left waiting blind.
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
| Image fails with `decrypt exception:FileNotFoundError@<module>:<line>` | A helper next to `ilink.py` shadows a stdlib module (classically `typing.py`, item 11): `cryptography`'s `import typing` executes the helper instead. Rename it (`typing-indicator.py`), clear `__pycache__`, run `ilink.py preflight` (`no stdlib shadow` must PASS), then ask the owner to resend. |
| Image arrives as bare `[图片]`, no file | Read `media_error` on the queue entry (via `read-msgs.py`) and the `MEDIA_ERROR:` line in `poll.log`: `HTTP 4xx` on every URL = CDN link dead; `decrypt failed` with sub/media key names = a key/mode variant the matrix does not cover yet — extend `_decrypt_variants`/`_aes_key_candidates` (item 10), then ask the owner to resend (the committed original is unrecoverable). If `media_error` is missing entirely, the item-10 patch is not applied. |
| Replies feel slow, or WeChat shows a "cannot connect" placeholder | Re-check the Performance defaults section: typing keep-alive (40 s hook throttle / 45 s worker refresh), parallel media downloads, image previews / video frames, warm-wait 420 s idle. Verify the marker greps still pass after any upstream update — updates can silently drop local patches. |
| Worker seems stuck | Check processing-file heartbeat age; watchdog alerts on stale hooks. |

## Uninstall / rollback

- Stop the hook first, then remove the install directory.
- `ilink.py rollback` restores `ilink.py` and hook scripts from the
  newest local `.bak-*` backup after a bad update.
