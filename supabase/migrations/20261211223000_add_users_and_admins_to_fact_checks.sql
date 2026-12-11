-- Null user_id: checks from clients without a login (iOS and the live widget), visible only to admins.
alter table public.fact_checks
    add column user_id uuid references auth.users (id) on delete cascade;

create index fact_checks_user_id_created_at_idx on public.fact_checks (user_id, created_at desc);

create table public.admins (
    user_id uuid primary key references auth.users (id) on delete cascade,
    created_at timestamptz not null default now()
);

alter table public.admins enable row level security;

-- Security definer so policies can read public.admins, which has no policies of its own.
create function public.is_admin()
    returns boolean
    language sql
    stable
    security definer
    set search_path = ''
as $$
    select exists (select 1 from public.admins where user_id = (select auth.uid()));
$$;

revoke execute on function public.is_admin() from public, anon;
grant execute on function public.is_admin() to authenticated;

drop policy "Public read fact_checks" on public.fact_checks;
drop policy "Public read fact_check_claims" on public.fact_check_claims;

create policy "Owners and admins read fact_checks"
    on public.fact_checks
    for select
    to authenticated
    using (user_id = (select auth.uid()) or (select public.is_admin()));

create policy "Owners and admins read fact_check_claims"
    on public.fact_check_claims
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.fact_checks
            where fact_checks.id = fact_check_claims.fact_check_id
        )
    );
