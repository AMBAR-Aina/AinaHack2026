# Frontend: React, Vite, TypeScript strict, pnpm, TanStack Query, Tailwind.

## Layout
- Start flat in src/. Split into folders, or add a layer, only when concrete code needs it.
- Pure types and functions stay free of React and fetch.
- api.ts does the I/O: the client for the backend /v1 routes, parsed with zod. Components never
  call fetch; they use TanStack Query hooks over it.

## Rules
- Root AGENTS.md rules apply to TypeScript too.
- Components have typed props. Accessible markup. No `any`, no non-null `!`, no `as` casts except
  `as const`: biome rejects them.

## Workflow
- Biome owns lint and format; `make check` (biome ci, tsc) passes before commit.
