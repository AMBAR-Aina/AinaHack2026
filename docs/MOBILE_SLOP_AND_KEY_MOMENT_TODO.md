# TODO: Real-Time AI Slop Filter & Key Moment Chooser (Android & Apple)

Inspired by Jev-powered Twitter/X AI slop filters (`slop-filter`), powered by BSC's `catdecide-1` (~0.4s per multi-question decision, $0 on the BSC Hackathon API).

## Backend Contract (Shared)

Add `POST /v1/screen/check` accepting visible screen candidates:

```json
{
  "app": "twitter | instagram | tiktok | browser",
  "candidates": [
    { "id": "c1", "text": "...", "visibility": 0.85, "has_audio": true }
  ],
  "seen_ids": ["c0"],
  "detect_slop": true
}
```

Single `catdecide-1` call evaluates all candidates in ~0.4s:
1. **Slop check** (`Sí / No` per candidate or top candidate): detects engagement-bait / AI-generated filler.
2. **Key Moment Chooser** (`Opcions: c1; c2; ...; Cap`): picks the single visible item with a verifiable factual claim (ignoring memes/banter like jokes about matcha).
3. Runs the fact-check engine only on the chosen `selected_id` (returns `action: "skip"` if none).

---

## Android (`android/` — Laia)

Fully doable natively over the official X and Instagram apps using the existing accessibility overlay architecture:

- [ ] Extend `InstagramWatcherService` (or generalize to a multi-app watcher) to listen to `com.twitter.android` in addition to `com.instagram.android`.
- [ ] On scroll settle (~800ms debounce), traverse visible `AccessibilityNodeInfo` text blocks + `getBoundsInScreen()` to compute `visibility` (fraction inside screen bounds) and extract candidate `{ id, text, visibility, has_audio }`.
- [ ] Deduplicate with a rolling in-memory `seen_ids` hash set so already-checked tweets/reels are skipped.
- [ ] Post visible candidates to `POST /v1/screen/check`.
- [ ] **UI overlays (`TYPE_ACCESSIBILITY_OVERLAY`)**:
  - **Fact-check verdict**: keep the Semàfor popup quiet/dim on `action: "skip"`; light up Green / Amber / Red when a key moment is verified (tap to expand reason + sources, or tap while idle to force-check).
  - **AI Slop filter (X/Twitter)**: draw a translucent `"AI Slop · Tap to show"` scrim or pill anchored to the flagged tweet's screen rect when `slop_probability >= 0.70` (dismiss/update on scroll).

---

## Apple (`ios/` — Lluc)

iOS sandboxing prevents drawing overlays directly on top of third-party native apps (`X`, `Instagram`), so split by surface:

### 1. Native X / Instagram Apps (`ScreenCaptureKit` + `ActivityKit` Live Activity)
- [ ] Keep raw screen frames strictly on-device (per `ios/AGENTS.md`, never upload frames).
- [ ] Run on-device **Apple Vision OCR (`VNRecognizeTextRequest`)** on throttled `ScreenCaptureKit` frames (~1 frame / 1.5s when screen changes) to extract visible text blocks + bounding-box area (`visibility`).
- [ ] Send only the extracted text candidates (and/or audio transcript chunks) to `POST /v1/screen/check`.
- [ ] Surface the chosen key moment's **Semàfor verdict** (Green / Amber / Red + short reason) and/or **AI Slop badge** in the **Dynamic Island / Live Activity** (staying compact/idle on `action: "skip"`).

### 2. Mobile Safari & macOS Safari (`x.com` / News Sites — Full Inline Blur)
- [ ] Add a lightweight **Safari Web Extension** target (Manifest V3) to the Xcode project for `x.com` (and news sites).
- [ ] Observe visible `<article>` tweets with `IntersectionObserver`, send batches to `POST /v1/screen/check` (no API keys in client — backend holds `BSC_API_KEY`).
- [ ] Blur or collapse tweets above the AI-slop threshold with a `"SLOP · Show"` toggle and attach inline Green / Amber / Red Semàfor pills to verified factual tweets.
