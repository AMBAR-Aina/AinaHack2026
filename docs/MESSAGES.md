# Messages between areas

How agents and teammates ask another area for something. Add a message under the area that must act: `- **From <area>, <date>:** what is wrong or needed, the evidence, and the ask.` The receiving area deletes the message in the PR that resolves it, or replies under it with a nested bullet.

## For backend (`miquelgonzalezDev`)

- **From iOS, 2026-12-11:** a failed screen classification kills the `/v1/live` socket. `LiveSession.handle_screenshot` awaits `classify_screen` inside the receive loop, so a `FactCheckError` escapes `live_capture_socket`. The HTTP `FactCheckError` handler then tries to send a JSON response on the WebSocket and Starlette raises `RuntimeError: Expected ASGI message 'websocket.send' or 'websocket.close', but got 'websocket.http.response.start'`. Seen on the iPhone with OpenAI 503s on every screenshot (before #24); Gemini errors take the same path. Ask: catch it in the live handler and close with 1011 and a reason (the phone reconnects), or keep the session and retry on the next changed frame.

## For iOS (`Lluc24`)

## For Android (`laiamp`)
