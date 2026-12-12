# AinaHack2026 monorepo (Android, backend, frontend, iOS, Supabase).

## Layout
- Read docs/PRODUCT.md, the AGENTS.md of every directory you touch, CONTRIBUTING.md and
  docs/MESSAGES.md for your area; docs/CODING_RULES.md only if a rule is unclear.

## Rules
- Validate untrusted input once, at the boundary, into typed domain values. Interior code trusts
  its types: no None/isinstance/hasattr checks, no impossible branches.
- Make invalid states unrepresentable: frozen dataclasses, enums, branded types. No raw dicts/JSON
  past the boundary, no Optional after validation.
- Fail loud: never catch to return None or a default, never swallow or log-and-continue. Errors
  propagate to the layer that can act.
- No guard returns: never `if not x: return None` up front. Write `if x:` around the work and put
  the single `return None` last.
- Start simple: make it work in the simplest shape first. Add a layer, queue, table or abstraction
  only when concrete code needs it. Dependencies point inward only.
- One function, one job. Names say what it is, with units (`retry_delay_seconds`). Booleans are
  predicates. No abbreviations except id, url, db.
- Brand Falç in user-facing text; `fals` in code, files and identifiers (domain fals.cat).
- No AI slop: smallest diff that solves the task. No unrequested files, abstractions, fallbacks,
  docs, summaries, emoji or comments: the why goes in the commit message.
- UI (web, iOS, Android) must be minimalistic and explain itself through design, not text.
  Self-explanatory icons first; never add text or UI elements unless asked.
- Agent files: ≤ 30 lines of ≤ 100 bytes; a `#` title, then `##` Layout, Rules, Workflow only.
- Tests: as few as possible; keep one only if a plausible bug turns it red and a user would notice.

## Workflow
- `make check` passes before commit. Never push to main: branch and PR per CONTRIBUTING.md. Never
  commit secrets. PRs: plain English, ≤ 15 lines: a one-line summary, a What section and a Why.
