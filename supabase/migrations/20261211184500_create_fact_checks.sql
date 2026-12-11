create table public.fact_checks (
    id uuid primary key default gen_random_uuid(),
    input_text text not null check (btrim(input_text) <> ''),
    source_kind text not null check (source_kind in ('text', 'audio', 'rss')),
    created_at timestamptz not null default now()
);

create table public.fact_check_claims (
    id uuid primary key default gen_random_uuid(),
    fact_check_id uuid not null references public.fact_checks (id) on delete cascade,
    position integer not null check (position >= 0),
    claim_text text not null check (btrim(claim_text) <> ''),
    verdict text not null check (verdict in ('green', 'amber', 'red')),
    reason text not null check (btrim(reason) <> ''),
    suggested_rewrite text not null default '',
    sources jsonb not null default '[]'::jsonb check (jsonb_typeof(sources) = 'array'),
    unique (fact_check_id, position)
);

create index fact_checks_created_at_idx on public.fact_checks (created_at desc);
create index fact_check_claims_fact_check_id_idx on public.fact_check_claims (fact_check_id);

alter table public.fact_checks enable row level security;
alter table public.fact_check_claims enable row level security;

create policy "Public read fact_checks"
    on public.fact_checks
    for select
    using (true);

create policy "Public read fact_check_claims"
    on public.fact_check_claims
    for select
    using (true);
