# Supabase: schema, RLS and scheduled jobs for the single Postgres database.

## Rules
- migrations/: SQL only, forward-only, one change per file named `YYYYMMDDHHMMSS_<change>.sql`.
  Never edit an applied one.
- Every table has a primary key, NOT NULL by default, CHECK constraints for invariants and
  explicit foreign keys.
- RLS on for every table: public read where intended, writes only through the service role.
- Users read their own fact checks; admins (rows in `public.admins`) read all. Add one in the SQL
  editor: `insert into public.admins (user_id) select id from auth.users where email = '<email>';`

## Workflow
- Rows: in the repo root `set -a; . ./.env; K=$SUPABASE_SERVICE_ROLE_KEY`, then
  `curl "$SUPABASE_URL/rest/v1/fact_checks?user_id=eq.<id>&order=created_at.desc"`
  `-H "apikey: $K" -H "Authorization: Bearer $K"`. Without both headers RLS returns `[]`.
- A user id's email: same headers on `$SUPABASE_URL/auth/v1/admin/users/<id>`. SQL: the SQL
  editor in Supabase org Ambar-Aina, project ainahack2026.
