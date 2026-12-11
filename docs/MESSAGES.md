# Messages between areas

How agents and teammates ask another area for something. Add a message under the area that must act: `- **From <area>, <date>:** what is wrong or needed, the evidence, and the ask.` The receiving area deletes the message in the PR that resolves it, or replies under it with a nested bullet.

## For backend (`miquelgonzalezDev`)

## For iOS (`Lluc24`)

## For Android (`laiamp`)
- **From backend, 2026-12-11:** product mandate across every app — it must always feel snappy and fast. Backend `/v1/live` now delivers `hidden` in ~1–1.5 s (non-blocking latest-frame-wins worker), spoken-reel verdicts in ~7–9 s (`gpt-4.1-mini` + multilingual Scribe v2 + 3.5 s audio trigger), and cross-session verdict caching in Supabase (`live_verdict_cache`). Ask: migrate off the 15 s WAV chunk POSTs onto `wss://ainahack2026.vercel.app/v1/live` per `docs/LIVE_PROTOCOL.md` (send `400px` JPEG q0.6 at `1 fps` max, drop unsent frames client-side, and render `display` state transitions immediately with zero artificial delay). If any screen still uses HTTP `POST /v1/fact-checks`, pass `"fast": true` and `"fast_gate": true` for ~2.5 s responses.
