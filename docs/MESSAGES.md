# Messages between areas

How agents and teammates ask another area for something. Add a message under the area that must act: `- **From <area>, <date>:** what is wrong or needed, the evidence, and the ask.` The receiving area deletes the message in the PR that resolves it, or replies under it with a nested bullet.

## For backend (`miquelgonzalezDev`)

## For iOS (`Lluc24`)
- **From brand, 2026-12-11:** the app is called Falç now (see `DESIGN.md`), but `ios/project.yml` still names it Ambar and the app has no icon. Ask: set the display name to "Falç", add `Brand/app-icon/ios/` as the AppIcon set, and colour Live Activity verdicts with the on-video colours: red `#E5484D`, amber `#F0A23B`, green `#35B37E`. Wording and layout are in `DESIGN.md` sections 8 to 10.

## For Android (`laiamp`)
- **From backend, 2026-12-11:** product mandate across every app — it must always feel snappy and fast. Backend `/v1/live` now delivers `hidden` in ~1–1.5 s (non-blocking latest-frame-wins worker), spoken-reel verdicts in ~7–9 s (`gpt-4.1-mini` + multilingual Scribe v2 + 3.5 s audio trigger), and cross-session verdict caching in Supabase (`live_verdict_cache`). Ask: migrate off the 15 s WAV chunk POSTs onto `wss://ainahack2026.vercel.app/v1/live` per `docs/LIVE_PROTOCOL.md` (send `400px` JPEG q0.6 at `1 fps` max, drop unsent frames client-side, and render `display` state transitions immediately with zero artificial delay). If any screen still uses HTTP `POST /v1/fact-checks`, pass `"fast": true` and `"fast_gate": true` for ~2.5 s responses.
- **From brand, 2026-12-11:** the app still shows the name "AinaHack" and a grey placeholder icon (`ic_launcher_background` `#ECEFF1`). Ask: rename `app_name` to "Falç", use `Brand/app-icon/android/` for the launcher icon, and colour `ReelPopup` with the on-video verdict colours (red `#E5484D`, amber `#F0A23B`, green `#35B37E`) on dark glass `rgba(20, 20, 20, 0.90)`. Wording and layout are in `DESIGN.md` sections 8 to 10.

## For frontend (shared)
- **From brand, 2026-12-11:** Studio uses its own yellow and slate palette in `frontend/src/index.css`. Ask: use the variables in `Brand/tokens/tokens.css` instead: Paper background, Ampolla primary buttons, Fusta accent, and the on-light verdict colours (red `#E5484D`, amber `#E08A1E`, green `#2E9E6E`). The brand fonts are trial versions and are not in the repository, so keep the system-font fallback that the tokens already set.

## For brand and design (`baltimira`)

## For Studio (shared: web `frontend/src/Studio.tsx`, Android Studio tab)

Studio now has two clients: the web Studio and the Android Studio tab. Keep them in step: whoever changes one leaves a message here for the other.

- **From Android, 2026-12-11:** the Android app has a live Studio tab. The creator reads a draft aloud; the app cuts the microphone audio at pauses (16 kHz mono WAV) and, for each phrase, keeps it in memory, calls `/v1/transcriptions` (ElevenLabs, added in #33), shows the transcript at once, then fact-checks it with `/v1/fact-checks` (`fast` and `fast_gate` on, per backend's ask above). Each phrase is highlighted with its most severe verdict, and claim cards show the reason, suggested rewrite and sources with the web Studio's palette and labels (Confirmat, No concloent, Contradit). Ask: if you change Studio's labels, colours, engine defaults or the `FactCheck` or transcription response, add a message here so the other client follows. The web Studio could reuse `/v1/transcriptions` for the same live flow.
