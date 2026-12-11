from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from .domain import (
    Claim,
    EvidenceLink,
    FactCheck,
    SourceKind,
    StorageError,
    StoredFactCheck,
    Verdict,
    VerdictDisplay,
)

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
HTTP_CLIENT = httpx.Client(
    timeout=TIMEOUT,
    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
)


@dataclass(frozen=True)
class SupabaseConfig:
    url: str
    service_role_key: str
    anon_key: str


class StoredSourceRow(BaseModel, extra="forbid"):
    title: str
    url: str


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


class LiveVerdictCacheRow(BaseModel):
    reel_identity: str
    verdict: Verdict
    claim: str
    reason: str


INSERTED_ROWS_ADAPTER = TypeAdapter(list[InsertedFactCheckRow])
FACT_CHECK_ROWS_ADAPTER = TypeAdapter(list[FactCheckRow])
LIVE_VERDICT_ROWS_ADAPTER = TypeAdapter(list[LiveVerdictCacheRow])
IS_ADMIN_ADAPTER = TypeAdapter(bool)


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
        "sources": [{"title": link.title, "url": link.url} for link in claim.sources],
    }


def row_to_claim(row: ClaimRow) -> Claim:
    return Claim(
        text=row.claim_text,
        verdict=row.verdict,
        reason=row.reason,
        suggested_rewrite=row.suggested_rewrite,
        sources=tuple(EvidenceLink(title=link.title, url=link.url) for link in row.sources),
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


def get_cached_live_verdict(
    config: SupabaseConfig,
    *,
    reel_identity: str,
) -> VerdictDisplay | None:
    base_url = config.url.rstrip("/")
    try:
        response = HTTP_CLIENT.get(
            f"{base_url}/rest/v1/live_verdict_cache",
            headers=supabase_headers(config),
            params={
                "select": "reel_identity,verdict,claim,reason",
                "reel_identity": f"eq.{reel_identity}",
                "limit": "1",
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        rows = LIVE_VERDICT_ROWS_ADAPTER.validate_json(response.content)
    except httpx.HTTPError as error:
        raise StorageError("Failed to look up cached live verdict in Supabase.") from error
    except ValidationError as error:
        raise StorageError("Supabase returned an invalid cached live verdict row.") from error
    if rows:
        row = rows[0]
        return VerdictDisplay(verdict=row.verdict, claim=row.claim, reason=row.reason)
    return None


def save_cached_live_verdict(
    config: SupabaseConfig,
    *,
    reel_identity: str,
    display: VerdictDisplay,
    now: datetime,
) -> None:
    base_url = config.url.rstrip("/")
    headers = {**supabase_headers(config), "Prefer": "resolution=merge-duplicates"}
    try:
        response = HTTP_CLIENT.post(
            f"{base_url}/rest/v1/live_verdict_cache",
            headers=headers,
            json={
                "reel_identity": reel_identity,
                "verdict": display.verdict.value,
                "claim": display.claim,
                "reason": display.reason,
                "updated_at": now.isoformat(),
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise StorageError("Failed to save cached live verdict to Supabase.") from error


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
