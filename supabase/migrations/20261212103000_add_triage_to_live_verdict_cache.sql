alter table public.live_verdict_cache
    add column topic text not null default 'none',
    add column danger_level text not null default 'none',
    add column danger_score integer not null default 0 check (danger_score between 0 and 100);
