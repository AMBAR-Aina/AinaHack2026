# Messages between areas

How agents and teammates ask another area for something: open a GitHub issue, never edit this file.
- Ask: `gh issue create --assignee <owner> --title "[for <area>] <what is needed>" --body "From <area>: what is wrong or needed, the evidence, and the ask."` Owners: backend `miquelgonzalezDev`, iOS `Lluc24`, Android `laiamp`, brand and design `baltimira`. Frontend is shared: leave the assignee out.
- Read: before starting work, `gh issue list --assignee <your owner>` (frontend: `gh issue list --search "[for frontend] in:title"`) and act on what is open.
- Resolve: put `Fixes #<n>` in the PR that resolves it; reply in an issue comment otherwise.
- Studio has three clients, the web `frontend/src/Studio.tsx`, the Android Studio tab and the iOS Studio tab. Whoever changes Studio's labels, colours, engine defaults or the `FactCheck` or transcription response opens an issue for the other clients.
