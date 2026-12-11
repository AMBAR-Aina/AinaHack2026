alter table public.live_verdict_cache
    add column sources jsonb not null default '[]'::jsonb;
