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

`platform` is `"ios"`, `"android"` or `"web"`. Optional `"access_token"`: the signed-in user's token from `POST /v1/auth/sign-in`. With it, the server saves the session's fact checks under that user; an invalid token closes the socket with 1008. Without it, the session is anonymous. Optional `"include_triage"` (boolean, default `true`): set `"include_triage": false` to skip claim topic and danger triage and omit those fields from verdicts.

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
{"type": "display", "state": "listening"}
{"type": "display", "state": "verdict", "verdict": "red", "claim": "…", "reason": "…", "sources": [{"title": "…", "url": "https://…"}]}
```

`verdict` is `"green"`, `"amber"` or `"red"`. `sources` is the evidence behind the verdict, most relevant first; it is an empty list when there is none. A `verdict` message may also include optional `"topic"`, `"danger_level"`, and `"danger_score"` (`0`–`100`) fields when `"include_triage"` is `true` (default) and a topic applies; these fields are non-mandatory, so clients that only use `verdict`, `claim`, and `reason` can ignore them. The phone shows the last `display` message exactly. With no message for 5 s, or a closed socket, it shows `hidden`.

## Server rules

- Screenshots and audio live only in memory and are dropped after use. Never store, log or forward a frame to anything but the screen classifier.
- Each screenshot is classified as `reel`, `story`, `feed`, `messages` or `other`, and each reel gets an identity. The vision model runs only when the picture changes.
- BSC `catdecide-1` decides whether the current reel has a checkable claim. On phones a reel is checked only once 8 s of its audio has been heard, never from the caption alone, and again on the last 14 s as new audio arrives, until a verdict lands. Reasons are in Catalan.
- A verdict belongs to one reel and is kept by its identity for the rest of the session; it is never shared between sessions. Send `verdict` only while that reel is on screen; send `hidden` the moment it leaves, or once its check finds nothing to verify. A new reel starts `hidden`; send `listening` only while a check of the reel on screen runs. Never show a colour on a timer.
