-- One row per real checked claim, shaped like analytics.synthetic_detections for the Tauler.
create view analytics.real_detections as
select
    fact_check_claims.id,
    fact_checks.created_at as detected_at,
    fact_checks.user_id,
    fact_checks.source_kind,
    fact_checks.topic,
    fact_check_claims.verdict,
    fact_check_claims.claim_text
from public.fact_checks
join public.fact_check_claims on fact_check_claims.fact_check_id = fact_checks.id;

grant select on analytics.real_detections to analytics_reader;
