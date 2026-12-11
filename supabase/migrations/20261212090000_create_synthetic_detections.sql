-- Made-up detections for the analytics dashboard (issue #58); real fact checks stay private.
create schema analytics;

create table analytics.synthetic_detections (
    id bigint generated always as identity primary key,
    detected_at timestamptz not null,
    platform text not null check (platform in ('instagram', 'tiktok', 'twitter', 'youtube', 'web')),
    client text not null check (client in ('extension', 'android', 'ios', 'studio')),
    source_kind text not null check (source_kind in ('text', 'audio')),
    topic text not null check (
        topic in ('politics', 'health', 'climate', 'economy', 'immigration', 'technology', 'sports')
    ),
    language text not null check (language in ('ca', 'es', 'en')),
    verdict text not null check (verdict in ('green', 'amber', 'red')),
    claim_text text not null check (btrim(claim_text) <> ''),
    views integer not null check (views >= 0)
);

create index synthetic_detections_detected_at_idx on analytics.synthetic_detections (detected_at);

select setseed(0.2026);

insert into analytics.synthetic_detections
    (detected_at, platform, client, source_kind, topic, language, verdict, claim_text, views)
with draws as (
    select
        random() as time_draw,
        random() as client_draw,
        random() as platform_draw,
        random() as kind_draw,
        random() as topic_draw,
        random() as language_draw,
        random() as verdict_draw,
        random() as claim_draw,
        random() as views_draw,
        random() as spike_draw
    from generate_series(1, 3000)
),
dimensions as (
    select
        draws.*,
        case
            when client_draw < 0.40 then 'android'
            when client_draw < 0.65 then 'extension'
            when client_draw < 0.88 then 'ios'
            else 'studio'
        end as client,
        case
            when topic_draw < 0.24 then 'politics'
            when topic_draw < 0.42 then 'health'
            when topic_draw < 0.56 then 'climate'
            when topic_draw < 0.69 then 'economy'
            when topic_draw < 0.81 then 'immigration'
            when topic_draw < 0.92 then 'technology'
            else 'sports'
        end as topic
    from draws
),
detections as (
    select
        dimensions.*,
        case
            when topic = 'politics' and spike_draw < 0.45
                then now() - interval '30 days' + (spike_draw - 0.225) * interval '12 days'
            else now() - (1 - sqrt(time_draw)) * interval '90 days'
        end as detected_at,
        case
            when client = 'extension' then
                case
                    when platform_draw < 0.45 then 'twitter'
                    when platform_draw < 0.75 then 'youtube'
                    else 'web'
                end
            when platform_draw < 0.62 then 'instagram'
            else 'tiktok'
        end as platform,
        case
            when client = 'extension' then case when kind_draw < 0.75 then 'text' else 'audio' end
            when client = 'studio' then case when kind_draw < 0.55 then 'text' else 'audio' end
            when kind_draw < 0.8 then 'audio'
            else 'text'
        end as source_kind,
        case
            when language_draw < 0.62 then 'ca'
            when language_draw < 0.91 then 'es'
            else 'en'
        end as language,
        case
            when verdict_draw < case topic
                when 'immigration' then 0.60
                when 'health' then 0.55
                when 'politics' then 0.45
                when 'climate' then 0.40
                when 'economy' then 0.30
                when 'technology' then 0.25
                else 0.15
            end then 'red'
            when verdict_draw < 0.80 then 'amber'
            else 'green'
        end as verdict
    from dimensions
)
select
    detected_at,
    platform,
    client,
    source_kind,
    topic,
    language,
    verdict,
    (case topic
        when 'politics' then array[
            'El Parlament ha aprovat retallar un 40% el pressupost d''educació.',
            'Més de la meitat dels vots per correu s''han perdut a Barcelona.',
            'El govern ha pujat l''IVA de la llum al 30%.'
        ]
        when 'health' then array[
            'La vacuna de la grip altera l''ADN de qui se la posa.',
            'Beure aigua calenta amb llimona cura la covid.',
            'Els hospitals catalans tanquen les urgències a la nit des d''aquest mes.'
        ]
        when 'climate' then array[
            'El Delta de l''Ebre ha guanyat terreny al mar els últims deu anys.',
            'Els embassaments catalans estan al 90% de capacitat.',
            'Les ones de calor a Catalunya eren igual de freqüents fa cinquanta anys.'
        ]
        when 'economy' then array[
            'L''atur a Catalunya ha baixat per sota del 3%.',
            'El preu del lloguer a Barcelona ha baixat un 25% aquest any.',
            'Les pensions es congelaran fins al 2030.'
        ]
        when 'immigration' then array[
            'Els immigrants reben 2.000 euros al mes en ajudes.',
            'La meitat dels delictes a Catalunya els cometen estrangers sense papers.',
            'Cada setmana arriben 10.000 persones en pastera a la costa catalana.'
        ]
        when 'technology' then array[
            'El 5G provoca mals de cap a les escoles.',
            'WhatsApp començarà a cobrar 5 euros al mes a tots els usuaris.',
            'La intel·ligència artificial ja escriu la meitat de les notícies dels diaris.'
        ]
        else array[
            'El Barça ha fitxat Haaland per 300 milions.',
            'La Lliga prohibirà parlar català als estadis.',
            'Catalunya acollirà els Jocs Olímpics d''hivern del 2030.'
        ]
    end)[1 + floor(claim_draw * 3)::int] as claim_text,
    floor(exp(4 + views_draw * 9) * case verdict when 'red' then 1.8 else 1 end)::integer as views
from detections;

alter table analytics.synthetic_detections enable row level security;

create role analytics_reader nologin;
grant usage on schema analytics to analytics_reader;
grant select on analytics.synthetic_detections to analytics_reader;
grant analytics_reader to postgres, service_role;

create policy "Analytics reader reads synthetic_detections"
    on analytics.synthetic_detections
    for select
    to analytics_reader
    using (true);

-- Runs one read-only statement as analytics_reader, at most 2000 rows; the authenticator
-- session's statement_timeout (8s) bounds it. Only send SQL compiled from a typed spec, never
-- raw LLM text: the session user can still set_config('role', ...) to any API role.
create function public.run_analytics_query(query text)
    returns json
    language plpgsql
    volatile
    set role = analytics_reader
    set search_path = analytics, pg_catalog
as $$
declare
    result json;
begin
    set local transaction_read_only = on;
    execute format(
        'select coalesce(json_agg(row_to_json(limited)), ''[]''::json) '
        'from (select * from (%s) as answer limit 2000) as limited',
        query
    ) into result;
    return result;
end;
$$;

revoke execute on function public.run_analytics_query(text) from public, anon, authenticated;
grant execute on function public.run_analytics_query(text) to service_role;
