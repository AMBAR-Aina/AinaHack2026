from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from .domain import (
    AnalyticsDataset,
    AnalyticsMetric,
    AnalyticsPoint,
    AnalyticsQuery,
    AnalyticsResult,
    AskedQuestion,
    Claim,
    EvidenceLink,
    FactCheck,
    QuestionNotFoundError,
    SourceKind,
    StorageError,
    StoredFactCheck,
    TesterRequest,
    TesterRequestStatus,
    TimeBucket,
    Verdict,
    links_to_json,
)

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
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
    AnalyticsMetric.USERS: "count(distinct user_id)",
}
ANALYTICS_TABLES: dict[AnalyticsDataset, str] = {
    AnalyticsDataset.SYNTHETIC: "synthetic_detections",
    AnalyticsDataset.REAL: "real_detections",
}
TIME_BUCKET_LABEL_FORMATS: dict[TimeBucket, str] = {
    TimeBucket.HOUR: "YYYY-MM-DD HH24:00",
    TimeBucket.DAY: "YYYY-MM-DD",
    TimeBucket.WEEK: "YYYY-MM-DD",
    TimeBucket.MONTH: "YYYY-MM-DD",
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
        "claim_text": claim.catalan_text,
        "verdict": claim.verdict.value,
        "reason": claim.reason,
        "suggested_rewrite": claim.suggested_rewrite,
        "sources": links_to_json(claim.sources),
    }


def row_to_claim(row: ClaimRow) -> Claim:
    return Claim(
        text=row.claim_text,
        catalan_text=row.claim_text,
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
                "topic": fact_check.topic.value,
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


def sql_text_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def compile_analytics_sql(query: AnalyticsQuery, dataset: AnalyticsDataset, now: datetime) -> str:
    """Pre: query satisfies AnalyticsQuery's contract and uses only the dataset's columns.
    Post: one SELECT over the dataset's analytics table returning label, series and value."""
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
        label_format = TIME_BUCKET_LABEL_FORMATS[query.time_bucket]
        label_sql = (
            f"to_char(date_trunc('{query.time_bucket.value}', detected_at), '{label_format}')"
        )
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
        f"from {ANALYTICS_TABLES[dataset]}\n"
        f"where {where_sql}\n"
        f"{tail_sql}"
    ).strip()


def run_analytics_query(
    config: SupabaseConfig,
    *,
    query: AnalyticsQuery,
    dataset: AnalyticsDataset,
    now: datetime,
) -> AnalyticsResult:
    sql = compile_analytics_sql(query, dataset, now)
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


ANALYTICS_QUERY_ADAPTER = TypeAdapter(AnalyticsQuery)
ASKED_QUESTION_ROWS_ADAPTER = TypeAdapter(list[AskedQuestion])
ASKED_QUESTION_COLUMNS = "id,question,query,asked_at"


def save_analytics_question(  # noqa: PLR0913
    config: SupabaseConfig,
    *,
    user_id: str,
    dataset: AnalyticsDataset,
    question: str,
    query: AnalyticsQuery,
    now: datetime,
) -> None:
    try:
        response = HTTP_CLIENT.post(
            f"{config.url.rstrip('/')}/rest/v1/analytics_questions",
            headers=supabase_headers(config),
            json={
                "user_id": user_id,
                "dataset": dataset.value,
                "question": question,
                "query": ANALYTICS_QUERY_ADAPTER.dump_python(query, mode="json"),
                "asked_at": now.isoformat(),
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to save the question to Supabase.") from error


def select_analytics_questions(
    config: SupabaseConfig, params: dict[str, str]
) -> tuple[AskedQuestion, ...]:
    try:
        response = HTTP_CLIENT.get(
            f"{config.url.rstrip('/')}/rest/v1/analytics_questions",
            headers=supabase_headers(config),
            params={"select": ASKED_QUESTION_COLUMNS, **params},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        return tuple(ASKED_QUESTION_ROWS_ADAPTER.validate_json(response.content))
    except httpx.HTTPError as error:
        raise StorageError("Failed to read questions from Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid question row.") from error


def list_analytics_questions(
    config: SupabaseConfig, *, user_id: str, dataset: AnalyticsDataset, limit: int
) -> tuple[AskedQuestion, ...]:
    return select_analytics_questions(
        config,
        {
            "user_id": f"eq.{user_id}",
            "dataset": f"eq.{dataset.value}",
            "order": "asked_at.desc",
            "limit": str(limit),
        },
    )


def find_analytics_question(
    config: SupabaseConfig, *, user_id: str, dataset: AnalyticsDataset, question_id: str
) -> AskedQuestion:
    questions = select_analytics_questions(
        config,
        {
            "id": f"eq.{question_id}",
            "user_id": f"eq.{user_id}",
            "dataset": f"eq.{dataset.value}",
        },
    )
    if len(questions) == 1:
        return questions[0]
    raise QuestionNotFoundError(f"No question {question_id} in your history.")
