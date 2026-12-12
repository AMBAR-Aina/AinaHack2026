# Falç

Code name `fals`; domain fals.cat.

FastAPI backend, React frontend, Supabase migrations, deployed on Vercel as one project.

```
make setup     # install everything, enable the pre-commit hook
make dev-api   # API on :8000
make dev-web   # page on http://localhost:5173, proxies /v1 to the API
make check     # format, lint, typecheck, build: the targets CI runs
make fix       # auto-format and auto-fix
```

Needs uv, pnpm and make.

From the repository root, copy `.env.example` to the gitignored `.env` and fill in the API keys before running `make dev-api`.

## iOS

On a Mac, run `brew install xcodegen`, then `cd ios && xcodegen generate`. Open `Fals.xcodeproj` in Xcode 27 (the signing team is preset) and run `Fals` on a physical iPhone with iOS 27. Teammates can instead install the app, Falç, via [TestFlight](https://testflight.apple.com/join/x5Rkqh9f) or the GitHub release IPA.

For a local demo, configure `.env` as above and run `UVICORN_HOST=0.0.0.0 make dev-api` from the repository root. Set the app target's `LIVE_URL` to `ws://<your-Mac-LAN-IP>:8000/v1/live` and put both devices on the same Wi-Fi. `localhost` on the phone is the phone itself. Allow Local Network access when prompted.

In Falç, start verification and confirm full-display sharing in the system picker. Switch to an app playing audio. Falç streams app audio and one screenshot per second to the `/v1/live` endpoint ([docs/LIVE_PROTOCOL.md](docs/LIVE_PROTOCOL.md)); the verdict appears in the Dynamic Island or on the Lock Screen. Return to Falç and stop verification to end the capture.

## Setup notes

- `make setup`, then `make repo-bootstrap` once (repo admin): squash-only merges, auto-deleted branches, the `main` ruleset. Rulesets on a private repo need a paid GitHub plan.
- Vercel project `ainahack2026` (team `falc-ad0822b7`) is connected to this GitHub repo (`[tool.vercel]` in `pyproject.toml`); `vercel.json` deploys only `main`. Client-side routes need a rewrite to `/index.html` in a `vercel.json`.
- GitHub repo settings: variable `SITE_URL` (production URL, for `smoke.yml`) and secret `SUPABASE_DB_URL` (before the first migration).

## Layout

| Path | What |
| --- | --- |
| `backend/src/app/api.py` | FastAPI app, the `/v1` routes, serves the built page |
| `frontend/` | React site; `src/api.ts` is the typed client for `/v1` |
| `supabase/migrations/` | SQL migrations, applied on push to main |
| `android/` | Kotlin Android app that runs beside Instagram; build with `cd android && ./gradlew assembleDebug` |
| `ios/` | SwiftUI fact-check mode and Live Activity; generate with `cd ios && xcodegen generate` |
| `.github/` | CI, preview and production checks, the `main` ruleset |

Rules: `AGENTS.md` in each directory, explained in [docs/CODING_RULES.md](docs/CODING_RULES.md). PR workflow: [CONTRIBUTING.md](CONTRIBUTING.md).
