create function public.admin_metrics()
    returns json
    language sql
    stable
    set search_path = ''
as $$
    select json_build_object(
        'users', (select count(*) from auth.users),
        'fact_checks', (select count(*) from public.fact_checks),
        'anonymous_fact_checks', (select count(*) from public.fact_checks where user_id is null),
        'audio_fact_checks', (select count(*) from public.fact_checks where source_kind = 'audio'),
        'green_claims', (select count(*) from public.fact_check_claims where verdict = 'green'),
        'amber_claims', (select count(*) from public.fact_check_claims where verdict = 'amber'),
        'red_claims', (select count(*) from public.fact_check_claims where verdict = 'red'),
        'shared_verdicts', (select count(*) from public.shared_verdicts),
        'pending_tester_requests',
            (select count(*) from public.tester_requests where status = 'pending'),
        'hourly_fact_checks', (
            select json_agg(json_build_object('hour', hour, 'count', checks) order by hour)
            from (
                select hour, count(fact_checks.id) as checks
                from generate_series(
                    date_trunc('hour', now()) - interval '47 hours',
                    date_trunc('hour', now()),
                    interval '1 hour'
                ) as hour
                left join public.fact_checks
                    on date_trunc('hour', fact_checks.created_at) = hour
                group by hour
            ) as hourly
        )
    );
$$;

revoke execute on function public.admin_metrics() from public, anon, authenticated;
grant execute on function public.admin_metrics() to service_role;
