# CI/CD: GitHub Actions.

## Workflow
- CI jobs run the Makefile's check targets; change the checks there, not in the YAML. The python
  job runs agent-file, workflow and backend checks; frontend runs escape-hatch and frontend checks.
- android.yml runs ktlint and lintDebug on android/ changes; ios.yml lints with swift-format and
  builds on ios/ changes; migrate.yml applies supabase/migrations on main; smoke.yml checks prod.
- Required checks in rulesets/main.json are CI job ids: rename both together.
- Pin actions to a major version; Dependabot bumps them and all dependencies weekly.
- Secrets and variables: README, "After Use this template", step 4.
