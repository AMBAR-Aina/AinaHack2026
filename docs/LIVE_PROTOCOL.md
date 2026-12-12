# Live protocol: phone ↔ server

The only way iOS and Android talk to the server while someone scrolls. Phones are dumb: they capture, stream and render. The server decides everything. Replaces `POST /v1/screen/check`, on-device text extraction and on-device reel detection.

## Connection

- One WebSocket per capture session: `wss://<host>/v1/live` (`ws://` on the local network).
- The phone sends `hello` first, then `check` on each tap. In `tap` mode it streams only while the state is not `hidden`; in `auto` mode it streams the whole session.
- On close, the phone hides the verdict and reconnects after 1 s, then 2 s, 4 s, up to 10 s. The server treats each connection as a new session.
- Invalid messages: the server closes with code 1008 and a reason. It never guesses.

## Phone → server

Text, once:

```json
{"type": "hello", "protocol": 1, "platform": "ios"}
```

`platform` is `"ios"`, `"android"` or `"web"`. Optional `"access_token"`: the signed-in user's access token (from `POST /v1/auth/sign-in`, `/v1/auth/refresh` or `/v1/auth/google/session`). With it, the server saves the session's fact checks under that user; an invalid token closes the socket with 1008. Without it, the session is anonymous. Optional `"include_triage"` (boolean, default `true`): set `"include_triage": false` to skip claim topic and danger triage and omit those fields from verdicts. Optional `"mode"`, `"tap"` (default) or `"auto"`. In `auto` the server also starts a check by itself: while `hidden`, once it has heard 5 s of speech since the screen last jumped to a new reel. It checks each reel once. A changed mode takes a new connection.

Text, when the person taps the pill:

```json
{"type": "check"}
```

The server accepts it only while the state is `hidden` and ignores it otherwise. Any other text closes the socket with 1008.

Binary, in `tap` mode only while the last `display` state is not `hidden`, in `auto` mode always: `[kind: 1 byte][captured_at_ms: 8 bytes, unsigned big-endian, since capture start][payload]`

| kind | Payload | Rate |
| --- | --- | --- |
| `0x01` audio | Played-back app audio, 16 kHz mono signed 16-bit little-endian PCM, no header | about 200 ms per message |
| `0x02` screenshot | Full-screen JPEG, 400 px wide, quality 0.6 | 1 per second; drop extra frames |

In `tap` mode the phone sends nothing while `hidden`: no audio, no screenshots, and the server ignores frames that arrive then. The phone never sends microphone audio.

## Server → phone

Text, when what the phone should show changes, and every 2 s repeating the current state as a heartbeat:

```json
{"type": "display", "state": "hidden"}
{"type": "display", "state": "listening", "target_label": "Vídeo · @creator", "source_app": "TikTok", "screen_kind": "reel"}
{"type": "display", "state": "verdict", "verdict": "red", "claim": "…", "reason": "…", "sources": [{"title": "…", "url": "https://…", "quote": "…"}], "target_label": "Tuit · @handle", "source_app": "X / Twitter", "screen_kind": "feed"}
```

`verdict` is `"green"`, `"amber"` or `"red"`. `sources` is the evidence behind the verdict, most relevant first; it is an empty list when there is none. `quote` is a sentence copied from that page and confirmed on it, or `""`. Both `listening` and `verdict` messages may include optional `"target_label"` (Catalan attribution such as `"Tuit · @handle"`, `"Comentari · @handle"`, `"Vídeo · @creator"`, `"Post · 3Cat"`), `"source_app"`, and `"screen_kind"` on all platforms (`ios`, `android`, `web`) whenever non-empty. A `verdict` message may also include optional `"topic"`, `"danger_level"`, and `"danger_score"` (`0`–`100`) fields when `"include_triage"` is `true` (default) and a topic applies; these fields are non-mandatory, so clients that only use `verdict`, `claim`, and `reason` can ignore them. `claim` and `reason` are always in Catalan: a claim heard in Spanish or English is translated. The phone shows the last `display` message exactly. With no message for 5 s, or a closed socket, it shows `hidden`.

## Server rules

The server owns every state and timing; the phone only sends `check` and renders `display`.

- `check` while `hidden`: send `listening` at once and run exactly one check.
- The check classifies the first screenshot after the tap. A `feed` post (X/Twitter, comments, Reddit, Threads, news) is checked from its visible text with no audio. Anything else waits for 5 s of audible speech (digital silence is skipped), then checks the transcript together with the visible text.
- Send `verdict` with the result, then `hidden` 4 s later.
- No checkable claim, a failed check, or no verdict 15 s after the tap: send a green `verdict` with claim `"Cap afirmació a verificar"`, reason `"No hem sentit cap afirmació que es pugui comprovar."` and no sources, then `hidden` 4 s later. Every tap ends in a verdict.
- The server never checks without a `check` and does not track whether the reel changed after the tap.
- Screenshots and audio live only in memory and are dropped after the check. Never store, log or forward a frame to anything but the screen classifier.
- Live verification uses single-call grounded fact-checking (`gpt-4.1` with automatic `gemini-3.5-flash-lite` failover) and answers in Catalan.
