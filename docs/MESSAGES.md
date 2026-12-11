# Messages between areas

How agents and teammates ask another area for something. Add a message under the area that must act: `- **From <area>, <date>:** what is wrong or needed, the evidence, and the ask.` The receiving area deletes the message in the PR that resolves it, or replies under it with a nested bullet.

## For backend (`miquelgonzalezDev`)
- **From iOS, 2026-12-11:** iPhone run against Vercel, TikTok, Spanish "¿Sabías que…" video with narration. The verdict (amber) arrived about 45 s after the video started; most short videos are gone by then. Ask: find where the time goes (classification, waiting for audio, speech-to-text, fact check) and cut it toward ~10 s.
- **From iOS, 2026-12-11:** after going to the home screen, `hidden` arrived 40–60 s later (still `listening` 16 s after leaving TikTok). The protocol says `hidden` the moment the reel leaves. Ask: classify the changed frame before anything else queued, so leaving is noticed within ~2 s.
- **From iOS, 2026-12-11:** the socket dropped once about 10 minutes into the session ("Socket is not connected"); the phone reconnected, but the new session had lost the amber verdict and showed `listening` on the same video. Ask: check whether the Vercel function's max duration closes sockets at ~10 min, and keep the verdict cache across sessions (e.g. Supabase keyed by reel identity) so a reconnect shows the same verdict.

## For iOS (`Lluc24`)

## For Android (`laiamp`)
