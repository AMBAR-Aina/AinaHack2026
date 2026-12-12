# Live protocol: phone ↔ server

The only way iOS and Android talk to the server while someone scrolls. Phones are dumb: they capture, stream and render. The server decides everything. Replaces `POST /v1/screen/check`, on-device text extraction and on-device reel detection.

## Connection

- One WebSocket per capture session: `wss://<host>/v1/live` (`ws://` on the local network).
- The phone sends `hello` first, then streams until the person stops capture.
- On close, the phone hides the verdict and reconnects after 1 s, then 2 s, 4 s, up to 10 s. The server treats each connection as a new session.
- Invalid messages: the server closes with code 1008 and a reason. It never guesses.

## Phone → server

Text, once:

```json
{"type": "hello", "protocol": 1, "platform": "ios"}
```

`platform` is `"ios"`, `"android"` or `"web"`. Optional `"access_token"`: the signed-in user's access token (from `POST /v1/auth/sign-in`, `/v1/auth/refresh` or `/v1/auth/google/session`). With it, the server saves the session's fact checks under that user; an invalid token closes the socket with 1008. Without it, the session is anonymous. Optional `"include_triage"` (boolean, default `true`): set `"include_triage": false` to skip claim topic and danger triage and omit those fields from verdicts.

Binary, continuously: `[kind: 1 byte][captured_at_ms: 8 bytes, unsigned big-endian, since capture start][payload]`

| kind | Payload | Rate |
| --- | --- | --- |
| `0x01` audio | Played-back app audio, 16 kHz mono signed 16-bit little-endian PCM, no header | about 200 ms per message |
| `0x02` screenshot | Full-screen JPEG, 400 px wide, quality 0.6 | 1 per second; drop extra frames |

The phone never sends microphone audio.

## Server → phone

Text, when what the phone should show changes, and every 2 s repeating the current state as a heartbeat:

```json
{"type": "display", "state": "hidden"}
{"type": "display", "state": "listening", "target_label": "Vídeo · @creator", "source_app": "TikTok", "screen_kind": "reel"}
{"type": "display", "state": "verdict", "verdict": "red", "claim": "…", "reason": "…", "sources": [{"title": "…", "url": "https://…", "quote": "…"}], "target_label": "Tuit · @handle", "source_app": "X / Twitter", "screen_kind": "feed"}
```

`verdict` is `"green"`, `"amber"` or `"red"`. `sources` is the evidence behind the verdict, most relevant first; it is an empty list when there is none. `quote` is a sentence copied from that page and confirmed on it, or `""`. Both `listening` and `verdict` messages may include optional `"target_label"` (Catalan attribution such as `"Tuit · @handle"`, `"Comentari · @handle"`, `"Vídeo · @creator"`, `"Post · 3Cat"`), `"source_app"`, and `"screen_kind"` on all platforms (`ios`, `android`, `web`) whenever non-empty. A `verdict` message may also include optional `"topic"`, `"danger_level"`, and `"danger_score"` (`0`–`100`) fields when `"include_triage"` is `true` (default) and a topic applies; these fields are non-mandatory, so clients that only use `verdict`, `claim`, and `reason` can ignore them. The phone shows the last `display` message exactly. With no message for 5 s, or a closed socket, it shows `hidden`.

## Server rules

- Screenshots and audio live only in memory and are dropped after use. Never store, log or forward a frame to anything but the screen classifier.
- Each screenshot is classified as `reel`, `story`, `feed`, `messages` or `other`, and each checkable item gets an identity. Open comment drawers inside TikTok, Instagram or YouTube classify as `feed`; full-screen playing X/Twitter videos without a substantive written claim classify as `reel`. The vision model runs only when the picture changes.
- Audio gating depends on content kind, never platform (`ios`, `android`, `web`):
  - `feed` (X/Twitter timelines, tweet details + replies, quote-tweets, open comment drawers, Reddit, Threads, news articles) is checked immediately on frame 1 from `visible_text` with zero audio required.
  - `reel` and `story` never qualify on frame 1 from caption/title alone; the server keeps a ~3.0 s circular pre-roll PCM buffer, skips digital silence, triggers the first check after ~3 s of real speech, or as soon as the speaker pauses after ≥ 1 s of new speech, and re-checks everything heard so far (the last ~24 s) after every ~2 s of new speech, up to 8 checks; after that it keeps re-checking once per ~24 s of new speech, so a looping reel is heard again.
- Default live verification uses single-call grounded fact-checking (`gpt-4.1-mini` with automatic `gemini-3.5-flash-lite` failover) and answers in Catalan.
- A verdict belongs to one item and is kept by its exact identity for the rest of the session. A reel or story verdict is shared with other sessions only once 2 sessions checked it themselves and agreed, for 24 h; a session reuses it only for the same @handle, a matching caption and matching audio (fingerprint of the spoken audio, never stored as audio). Feed verdicts are never shared. Send `verdict` only while that item is on screen; send `hidden` the moment it leaves, or once its check finishes without a verdict and no immediate next window starts. A new item starts `hidden`; send `listening` only while a check of the item on screen runs. Never show a colour on a timer.
