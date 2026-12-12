from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from .domain import (
    AdminMetrics,
    AnalyticsMetric,
    AnalyticsPoint,
    AnalyticsQuery,
    AnalyticsResult,
    Claim,
    ClaimTopic,
    DangerLevel,
    EvidenceLink,
    FactCheck,
    ReelObservation,
    SharedVerdict,
    SourceKind,
    StorageError,
    StoredFactCheck,
    TesterRequest,
    TesterRequestStatus,
    TimeBucket,
    Verdict,
    VerdictDisplay,
    links_to_json,
)

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
SHARED_VERDICT_LOOKUP_TIMEOUT = httpx.Timeout(3.0, connect=2.0)
MAX_SHARED_VERDICT_CANDIDATES = 20
SHARED_VERDICT_COLUMNS = (
    "id,author_handle,caption,audio_fingerprint,verdict,claim,reason,sources,"
    "topic,danger_level,danger_score,agreeing_checks"
)
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=TIMEOUT,
    limits=httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)


@dataclass(frozen=True)
class SupabaseConfig:
    url: str
    service_role_key: str
    anon_key: str


class StoredSourceRow(BaseModel, extra="forbid"):
    title: str
    url: str
    quote: str = ""


class ClaimRow(BaseModel):
    position: int
    claim_text: str
    verdict: Verdict
    reason: str
    suggested_rewrite: str
    sources: tuple[StoredSourceRow, ...]


class InsertedFactCheckRow(BaseModel):
    id: str
    created_at: datetime


class FactCheckRow(BaseModel):
    id: str
    input_text: str
    source_kind: SourceKind
    created_at: datetime
    fact_check_claims: tuple[ClaimRow, ...] = ()


def source_rows_to_links(rows: tuple[StoredSourceRow, ...]) -> tuple[EvidenceLink, ...]:
    return tuple(EvidenceLink(title=row.title, url=row.url, quote=row.quote) for row in rows)


INSERTED_ROWS_ADAPTER = TypeAdapter(list[InsertedFactCheckRow])
FACT_CHECK_ROWS_ADAPTER = TypeAdapter(list[FactCheckRow])
IS_ADMIN_ADAPTER = TypeAdapter(bool)
ADMIN_METRICS_ADAPTER = TypeAdapter(AdminMetrics)


class AnalyticsRow(BaseModel, extra="forbid"):
    label: str
    series: str
    value: float


ANALYTICS_ROWS_ADAPTER = TypeAdapter(list[AnalyticsRow])
ANALYTICS_METRIC_SQL: dict[AnalyticsMetric, str] = {
    AnalyticsMetric.DETECTIONS: "count(*)",
    AnalyticsMetric.VIEWS: "coalesce(sum(views), 0)",
    AnalyticsMetric.FALSE_SHARE: (
        "coalesce(round(100.0 * count(*) filter (where verdict = 'red') "
        "/ nullif(count(*), 0), 1), 0)"
    ),
}


def supabase_headers(config: SupabaseConfig) -> dict[str, str]:
    return {
        "apikey": config.service_role_key,
        "Authorization": f"Bearer {config.service_role_key}",
        "Content-Type": "application/json",
    }


def user_headers(config: SupabaseConfig, access_token: str) -> dict[str, str]:
    return {
        "apikey": config.anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }


def claim_to_row(fact_check_id: str, position: int, claim: Claim) -> dict[str, object]:
    return {
        "fact_check_id": fact_check_id,
        "position": position,
        "claim_text": claim.text,
        "verdict": claim.verdict.value,
        "reason": claim.reason,
        "suggested_rewrite": claim.suggested_rewrite,
        "sources": links_to_json(claim.sources),
    }


def row_to_claim(row: ClaimRow) -> Claim:
    return Claim(
        text=row.claim_text,
        verdict=row.verdict,
        reason=row.reason,
        suggested_rewrite=row.suggested_rewrite,
        sources=source_rows_to_links(row.sources),
    )


def row_to_stored_fact_check(row: FactCheckRow) -> StoredFactCheck:
    ordered_claims = sorted(row.fact_check_claims, key=lambda item: item.position)
    return StoredFactCheck(
        id=row.id,
        input_text=row.input_text,
        source_kind=row.source_kind,
        created_at=row.created_at,
        claims=tuple(row_to_claim(claim_row) for claim_row in ordered_claims),
    )


def save_fact_check(  # noqa: PLR0913
    config: SupabaseConfig,
    *,
    user_id: str | None,
    input_text: str,
    source_kind: SourceKind,
    fact_check: FactCheck,
    now: datetime,
) -> StoredFactCheck:
    base_url = config.url.rstrip("/")
    headers = {**supabase_headers(config), "Prefer": "return=representation"}
    try:
        response = HTTP_CLIENT.post(
            f"{base_url}/rest/v1/fact_checks",
            headers=headers,
            json={
                "user_id": user_id,
                "input_text": input_text,
                "source_kind": source_kind.value,
                "created_at": now.isoformat(),
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        inserted_rows = INSERTED_ROWS_ADAPTER.validate_json(response.content)
        if len(inserted_rows) != 1:
            raise StorageError("Supabase did not return one inserted fact_check row.")
        inserted = inserted_rows[0]
        if fact_check.claims:
            claims_response = HTTP_CLIENT.post(
                f"{base_url}/rest/v1/fact_check_claims",
                headers=supabase_headers(config),
                json=[
                    claim_to_row(inserted.id, position, claim)
                    for position, claim in enumerate(fact_check.claims)
                ],
                timeout=TIMEOUT,
            )
            claims_response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to save fact check to Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid fact check row.") from error
    return StoredFactCheck(
        id=inserted.id,
        input_text=input_text,
        source_kind=source_kind,
        created_at=inserted.created_at,
        claims=fact_check.claims,
    )


class TesterRequestRow(BaseModel):
    email: str
    requested_at: datetime


TESTER_REQUEST_ROWS_ADAPTER = TypeAdapter(list[TesterRequestRow])


def save_tester_request(config: SupabaseConfig, *, email: str, now: datetime) -> None:
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/tester_requests",
            params={"on_conflict": "email"},
            headers={**supabase_headers(config), "Prefer": "resolution=ignore-duplicates"},
            json={
                "email": email,
                "requested_at": now.isoformat(),
                "status": TesterRequestStatus.PENDING.value,
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to save the tester request to Supabase.") from error


def list_pending_tester_requests(config: SupabaseConfig) -> tuple[TesterRequest, ...]:
    try:
        response = HTTP_CLIENT.get(
            f"{config.url.rstrip('/')}/rest/v1/tester_requests",
            params={
                "select": "email,requested_at",
                "status": f"eq.{TesterRequestStatus.PENDING.value}",
                "order": "requested_at",
            },
            headers=supabase_headers(config),
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        rows = TESTER_REQUEST_ROWS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to list tester requests from Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid tester request row.") from error
    return tuple(TesterRequest(email=row.email, requested_at=row.requested_at) for row in rows)


def set_tester_request_status(
    config: SupabaseConfig, *, email: str, status: TesterRequestStatus
) -> None:
    try:
        response = HTTP_CLIENT.patch(
            f"{config.url.rstrip('/')}/rest/v1/tester_requests",
            params={"email": f"eq.{email}"},
            headers=supabase_headers(config),
            json={"status": status.value},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to update the tester request in Supabase.") from error


def list_fact_checks(
    config: SupabaseConfig,
    *,
    access_token: str,
    limit: int,
) -> tuple[StoredFactCheck, ...]:
    base_url = config.url.rstrip("/")
    try:
        response = HTTP_CLIENT.get(
            f"{base_url}/rest/v1/fact_checks",
            headers=user_headers(config, access_token),
            params={
                "select": (
                    "id,input_text,source_kind,created_at,"
                    "fact_check_claims(position,claim_text,verdict,reason,suggested_rewrite,sources)"
                ),
                "order": "created_at.desc",
                "limit": str(limit),
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        rows = FACT_CHECK_ROWS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to list fact checks from Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned invalid fact check history rows.") from error
    return tuple(row_to_stored_fact_check(row) for row in rows)


def is_admin(config: SupabaseConfig, *, access_token: str) -> bool:
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/rpc/is_admin",
            headers=user_headers(config, access_token),
            json={},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        return IS_ADMIN_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to check the admin role in Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid admin role.") from error


def fetch_admin_metrics(config: SupabaseConfig) -> AdminMetrics:
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/rpc/admin_metrics",
            headers=supabase_headers(config),
            json={},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        return ADMIN_METRICS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to read the admin metrics from Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned invalid admin metrics.") from error


def sql_text_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def compile_analytics_sql(query: AnalyticsQuery, now: datetime) -> str:
    """Pre: query satisfies AnalyticsQuery's contract.
    Post: one SELECT over analytics.synthetic_detections returning label, series and value."""
    metric_sql = ANALYTICS_METRIC_SQL[query.metric]
    metric_label = sql_text_literal(query.metric.value)
    conditions = [
        f"detected_at >= {sql_text_literal(now.isoformat())}::timestamptz"
        f" - interval '{query.days_back} days'"
    ]
    for analytics_filter in query.filters:
        values_sql = ", ".join(sql_text_literal(value) for value in analytics_filter.values)
        conditions.append(f"{analytics_filter.dimension.value} in ({values_sql})")
    where_sql = "\n  and ".join(conditions)
    group_sql = query.group_by.value if query.group_by is not None else ""
    if query.time_bucket != TimeBucket.NONE:
        label_sql = f"to_char(date_trunc('{query.time_bucket.value}', detected_at), 'YYYY-MM-DD')"
        series_sql = group_sql or metric_label
        tail_sql = "group by 1, 2\norder by 1, 2"
    elif group_sql:
        label_sql = group_sql
        series_sql = metric_label
        tail_sql = f"group by 1, 2\norder by 3 desc\nlimit {query.limit}"
    else:
        label_sql = sql_text_literal("total")
        series_sql = metric_label
        tail_sql = ""
    return (
        f"select {label_sql} as label,\n"
        f"  {series_sql} as series,\n"
        f"  {metric_sql} as value\n"
        f"from synthetic_detections\n"
        f"where {where_sql}\n"
        f"{tail_sql}"
    ).strip()


def run_analytics_query(
    config: SupabaseConfig,
    *,
    query: AnalyticsQuery,
    now: datetime,
) -> AnalyticsResult:
    sql = compile_analytics_sql(query, now)
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/rpc/run_analytics_query",
            headers=supabase_headers(config),
            json={"query": sql},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        rows = ANALYTICS_ROWS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to run the analytics query in Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned invalid analytics rows.") from error
    return AnalyticsResult(
        sql=sql,
        points=tuple(
            AnalyticsPoint(label=row.label, series=row.series, value=row.value) for row in rows
        ),
    )


class SharedVerdictRow(BaseModel, extra="forbid"):
    id: str
    author_handle: str
    caption: str
    audio_fingerprint: tuple[int, ...]
    verdict: Verdict
    claim: str
    reason: str
    sources: tuple[StoredSourceRow, ...]
    topic: ClaimTopic
    danger_level: DangerLevel
    danger_score: int
    agreeing_checks: int


SHARED_VERDICT_ROWS_ADAPTER = TypeAdapter(list[SharedVerdictRow])


def row_to_shared_verdict(row: SharedVerdictRow) -> SharedVerdict:
    return SharedVerdict(
        id=row.id,
        reel=ReelObservation(
            author_handle=row.author_handle,
            caption=row.caption,
            audio_fingerprint=row.audio_fingerprint,
        ),
        display=VerdictDisplay(
            verdict=row.verdict,
            claim=row.claim,
            reason=row.reason,
            topic=row.topic,
            danger_level=row.danger_level,
            danger_score=row.danger_score,
            sources=source_rows_to_links(row.sources),
        ),
        agreeing_checks=row.agreeing_checks,
    )


def shared_verdict_to_row(
    reel: ReelObservation,
    display: VerdictDisplay,
    *,
    agreeing_checks: int,
    expires_at: datetime,
) -> dict[str, object]:
    return {
        "author_handle": reel.author_handle,
        "caption": reel.caption,
        "audio_fingerprint": list(reel.audio_fingerprint),
        "verdict": display.verdict.value,
        "claim": display.claim,
        "reason": display.reason,
        "sources": links_to_json(display.sources),
        "topic": display.topic.value,
        "danger_level": display.danger_level.value,
        "danger_score": display.danger_score,
        "agreeing_checks": agreeing_checks,
        "expires_at": expires_at.isoformat(),
    }


def find_shared_verdicts(
    config: SupabaseConfig,
    *,
    author_handle: str,
    checker_version: str,
    now: datetime,
) -> tuple[SharedVerdict, ...]:
    try:
        response = HTTP_CLIENT.get(
            f"{config.url.rstrip('/')}/rest/v1/shared_verdicts",
            params={
                "select": SHARED_VERDICT_COLUMNS,
                "author_handle": f"eq.{author_handle}",
                "checker_version": f"eq.{checker_version}",
                "expires_at": f"gt.{now.isoformat()}",
                "order": "expires_at.desc",
                "limit": str(MAX_SHARED_VERDICT_CANDIDATES),
            },
            headers=supabase_headers(config),
            timeout=SHARED_VERDICT_LOOKUP_TIMEOUT,
        )
        response.raise_for_status()
        rows = SHARED_VERDICT_ROWS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to look up shared verdicts in Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid shared verdict row.") from error
    return tuple(row_to_shared_verdict(row) for row in rows)


def insert_shared_verdict(
    config: SupabaseConfig,
    *,
    reel: ReelObservation,
    display: VerdictDisplay,
    checker_version: str,
    expires_at: datetime,
) -> None:
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/shared_verdicts",
            headers=supabase_headers(config),
            json={
                **shared_verdict_to_row(reel, display, agreeing_checks=1, expires_at=expires_at),
                "checker_version": checker_version,
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to save the shared verdict to Supabase.") from error


def update_shared_verdict(
    config: SupabaseConfig,
    *,
    shared: SharedVerdict,
    expires_at: datetime,
) -> None:
    try:
        response = HTTP_CLIENT.patch(
            f"{config.url.rstrip('/')}/rest/v1/shared_verdicts",
            params={"id": f"eq.{shared.id}"},
            headers=supabase_headers(config),
            json=shared_verdict_to_row(
                shared.reel,
                shared.display,
                agreeing_checks=shared.agreeing_checks,
                expires_at=expires_at,
            ),
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to update the shared verdict in Supabase.") from error
