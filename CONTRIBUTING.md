# Contributing
- Never push to main or force-push. One small PR per task: branch from fresh `origin/main` as `<type>/<short-description>`, e.g. `feat/health-endpoint`. Rebase on `origin/main` before the first push.
- Touch only your area. If a task needs a shared contract change (`backend/src/app/domain.py` once introduced, `frontend/src/api.ts`, or `supabase/migrations/`), land it in its own PR before dependent changes.
- PR title is a Conventional Commit (`feat(api): add health endpoint`); it becomes the squash commit on main.
- `make check` passes locally (pre-commit hook) and in CI. CI must be green.
- No approval required; reviews are optional, but resolve every review thread opened. Merge = squash only; the branch is deleted.
- Repo settings live in .github/rulesets and `make repo-bootstrap`; change them there, not in the UI.
- Need something from another area? Open a GitHub issue as [docs/MESSAGES.md](docs/MESSAGES.md) describes; the owner closes it with `Fixes #<n>` in the PR that resolves it.

## Repo setup
- `make repo-bootstrap` once (repo admin): squash-only merges, auto-deleted branches, the `main` ruleset. Rulesets on a private repo need a paid GitHub plan.
- Vercel project `ainahack2026` (team `falc-ad0822b7`) is connected to this repo (`[tool.vercel]` in `pyproject.toml`); `vercel.json` deploys only `main`.
- GitHub settings: variable `SITE_URL` (production URL, for `smoke.yml`) and secret `SUPABASE_DB_URL` (before the first migration).
