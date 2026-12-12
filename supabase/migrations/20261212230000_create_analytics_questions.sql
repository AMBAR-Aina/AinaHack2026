-- Questions asked on the Tauler and the Demo dashboard; read and written only by the backend.
create table public.analytics_questions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    dataset text not null check (dataset in ('synthetic', 'real')),
    question text not null check (btrim(question) <> ''),
    query jsonb not null check (jsonb_typeof(query) = 'object'),
    asked_at timestamptz not null
);

create index analytics_questions_user_id_dataset_asked_at_idx
    on public.analytics_questions (user_id, dataset, asked_at desc);

alter table public.analytics_questions enable row level security;
