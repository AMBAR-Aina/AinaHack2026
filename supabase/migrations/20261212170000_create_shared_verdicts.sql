create table public.shared_verdicts (
    id uuid primary key default gen_random_uuid(),
    checker_version text not null check (btrim(checker_version) <> ''),
    author_handle text not null check (author_handle ~ '^@[^\s]+$'),
    caption text not null default '',
    audio_fingerprint bigint[] not null check (cardinality(audio_fingerprint) > 0),
    verdict text not null check (verdict in ('green', 'amber', 'red')),
    claim text not null check (btrim(claim) <> ''),
    reason text not null check (btrim(reason) <> ''),
    sources jsonb not null default '[]'::jsonb check (jsonb_typeof(sources) = 'array'),
    topic text not null default 'none',
    danger_level text not null default 'none',
    danger_score integer not null default 0 check (danger_score between 0 and 100),
    agreeing_checks integer not null check (agreeing_checks >= 1),
    expires_at timestamptz not null
);

create index shared_verdicts_lookup_idx
    on public.shared_verdicts (author_handle, checker_version, expires_at desc);

alter table public.shared_verdicts enable row level security;
