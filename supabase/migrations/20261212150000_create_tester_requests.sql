create table public.tester_requests (
    email text primary key check (email = lower(email) and email ~ '^[^@[:space:]]+@[^@[:space:]]+$'),
    requested_at timestamptz not null,
    status text not null check (status in ('pending', 'invited', 'rejected'))
);

alter table public.tester_requests enable row level security;
