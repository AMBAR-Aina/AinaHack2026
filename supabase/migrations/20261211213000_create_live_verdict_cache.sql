create table public.live_verdict_cache (
    reel_identity text primary key check (btrim(reel_identity) <> ''),
    verdict text not null check (verdict in ('green', 'amber', 'red')),
    claim text not null check (btrim(claim) <> ''),
    reason text not null check (btrim(reason) <> ''),
    updated_at timestamptz not null default now()
);

create index live_verdict_cache_updated_at_idx on public.live_verdict_cache (updated_at desc);

alter table public.live_verdict_cache enable row level security;

create policy "Public read live_verdict_cache"
    on public.live_verdict_cache
    for select
    using (true);
