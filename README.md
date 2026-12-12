# Falç

Catalan fact-checking in real time. Falç listens to the videos you scroll and tells you whether
what they say is true, misleading or false, with the source. Creators run their script through
the Estudi before publishing. Try it at [fals.cat](https://fals.cat).

[![Falç demo](https://img.youtube.com/vi/-Sb3vQkUm6E/maxresdefault.jpg)](https://youtu.be/-Sb3vQkUm6E)

## Architecture

```
iOS · Android · Chrome · Estudi
        │  WebSocket /v1/live (audio + screenshots) · REST /v1/fact-checks
        ▼
FastAPI ── Supabase (auth, Postgres)
        │
        ├─ speech-to-text
        ├─ triage: checkable? which topic?
        ├─ claim extraction
        ├─ evidence: Catalan news feeds + web search
        ├─ verdict + reason (+ rewrite in the Estudi)
        └─ quote confirmed on the source page
```

- **Clients:** an iOS app (screen broadcast, verdict in the Dynamic Island), an Android app that
  runs beside Instagram, a Chrome extension for X, and the React site with the Estudi.
- **Live:** phones stream app audio and one screenshot per second over
  [the live protocol](docs/LIVE_PROTOCOL.md). The server spots reels, skips ones it has already
  checked by audio fingerprint, and decides what the phone shows. Frames stay in memory.
- **Fact engine:** a staged pipeline with swappable providers per step, set in
  `backend/src/app/fact_engine.toml`. Claims without evidence are dropped, not guessed.
- **Backend layers** point inward: `domain.py` (pure types and rules) ← one adapter per external
  service ← `application.py` (use cases) ← `api.py` (routes). `lint-imports` enforces it.
- **Deploy:** one Vercel project serves the API and the built site; `main` deploys to production.

## Run

```
make setup     # install everything, enable the pre-commit hook
make dev-api   # API on :8000
make dev-web   # site on http://localhost:5173, proxies /v1 to the API
make check     # format, lint, typecheck, build: what CI runs
```

Needs uv, pnpm and make. Copy `.env.example` to `.env` and fill in the keys first.

**iOS:** `brew install xcodegen`, then `cd ios && xcodegen generate` and run `Fals` on an iPhone
with iOS 27, or install it from [TestFlight](https://testflight.apple.com/join/x5Rkqh9f). For a
local backend, run `UVICORN_HOST=0.0.0.0 make dev-api` and set `LIVE_URL` to
`ws://<your-Mac-LAN-IP>:8000/v1/live`.

**Android:** `cd android && ./gradlew assembleDebug`.

## Layout

| Path | What |
| --- | --- |
| `backend/` | FastAPI app and the fact engine |
| `frontend/` | React site and the Estudi; `src/api.ts` is the typed `/v1` client |
| `ios/`, `android/` | Phone apps |
| `extension/` | Chrome extension for X |
| `supabase/migrations/` | SQL migrations, applied on push to main |

Rules live in each directory's `AGENTS.md`; the PR workflow is in [CONTRIBUTING.md](CONTRIBUTING.md).
