# AinaHack2026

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

## Setup notes

- `make setup`, then `make repo-bootstrap` once (repo admin): squash-only merges, auto-deleted branches, the `main` ruleset. Rulesets on a private repo need a paid GitHub plan.
- Vercel project is connected to this GitHub repo (`[tool.vercel]` in `pyproject.toml`). Client-side routes need a rewrite to `/index.html` in a `vercel.json`.
- GitHub repo settings: variable `SITE_URL` (production URL, for `smoke.yml`), secret `VERCEL_AUTOMATION_BYPASS_SECRET` (for `preview.yml`), and secret `SUPABASE_DB_URL` (before the first migration).

## Layout

| Path | What |
| --- | --- |
| `backend/src/app/api.py` | FastAPI app, the `/v1` routes, serves the built page |
| `frontend/` | React site; `src/api.ts` is the typed client for `/v1` |
| `supabase/migrations/` | SQL migrations, applied on push to main |
| `android/` | Kotlin Android app that runs beside Instagram; build with `cd android && ./gradlew assembleDebug` |
| `.github/` | CI, preview and production checks, the `main` ruleset |

Rules: `AGENTS.md` in each directory, explained in [docs/CODING_RULES.md](docs/CODING_RULES.md). PR workflow: [CONTRIBUTING.md](CONTRIBUTING.md).
