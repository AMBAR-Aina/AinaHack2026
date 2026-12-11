import asyncio
import base64
import binascii
import hashlib
import logging
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Annotated, Literal

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
)
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.responses import Response
from starlette.websockets import WebSocketDisconnect

from .application import (
    FactCheckStore,
    answer_analytics_question,
    answer_spoken_analytics_question,
    build_analytics_dashboard,
    check_and_store_audio_facts,
    check_and_store_facts,
    check_facts,
    fetch_recent_fact_checks,
)
from .bsc_client import (
    DEFAULT_BSC_BASE_URL,
    BscCheckOptions,
    BscConfig,
    EvidenceSnippet,
    check_with_bsc,
    choose_key_moment_and_slop,
    evaluate_extracted_claims,
    has_verifiable_claim,
    rerank_texts,
    transcribe_with_bsc,
    triage_text_with_catdecide,
)
from .db import (
    RECENT_LIVE_VERDICT_LIMIT,
    SupabaseConfig,
    get_cached_live_verdict,
    is_admin,
    list_fact_checks,
    list_recent_cached_live_verdicts,
    run_analytics_query,
    save_cached_live_verdict,
    save_fact_check,
)
from .domain import (
    AnalyticsAnswer,
    AnalyticsPanel,
    AnalyticsQuery,
    AnalyticsResult,
    AudioRecording,
    AuthenticationError,
    AuthSession,
    AuthUser,
    EmptyQuestionError,
    EvidenceLink,
    FactCheck,
    FactCheckError,
    LiveBinaryFrame,
    LiveDisplay,
    LivePlatform,
    LiveProtocolError,
    ScreenAction,
    ScreenApp,
    ScreenCandidate,
    ScreenCheckResult,
    ScreenClassification,
    SourceKind,
    StorageError,
    StoredFactCheck,
    TextTriage,
    Verdict,
    VerdictDisplay,
)
from .elevenlabs_transcription import transcribe_with_elevenlabs
from .live_session import (
    CachedVerdictRecord,
    LiveDisplayMeta,
    LiveSession,
    LiveSessionServices,
    display_to_payload,
    find_best_cached_verdict,
    parse_binary_frame,
    parse_hello,
)
from .openai_analytics_planner import plan_analytics_query
from .openai_fact_checker import SupplementalContext, check_with_openai
from .rss_news import NewsArticle, fetch_news_articles, select_relevant_articles_by_keywords
from .screen_classifier import classify_screen_with_gemini, classify_screen_with_openai
from .supabase_auth import (
    SupabaseAuthConfig,
    get_user,
    google_sign_in_url,
    refresh_session,
    sign_in,
    sign_up,
)

LOGGER = logging.getLogger(__name__)
MAX_AUDIO_BYTES = 4 * 1024 * 1024
RSS_CACHE_TTL = timedelta(seconds=300)
RSS_STALE_MAX_TTL = timedelta(minutes=30)
RSS_RERANK_MIN_SCORE = 0.25
RSS_RERANK_CANDIDATE_LIMIT = 8
RSS_DIRECT_VERDICT_MIN_SCORE = 0.75
RSS_DIRECT_MIN_VERDICT_PROBABILITY = 0.75
RSS_CONTEXT_LIMIT = 4
MIN_SCREEN_VISIBILITY = 0.25
MIN_SCREEN_TEXT_CHARS = 20
LIVE_KEEPALIVE_SECONDS = 2.0
LIVE_VERDICT_CACHE_TTL = timedelta(minutes=30)
LIVE_VERDICT_CACHE_MAX_ITEMS = 256
LIVE_REMOTE_SYNC_TTL = timedelta(seconds=30)
FACT_CHECK_CACHE_TTL = timedelta(minutes=30)
FACT_CHECK_CACHE_MAX_ITEMS = 512
AUTH_USER_CACHE_TTL = timedelta(minutes=2)
AUTH_USER_CACHE_MAX_ITEMS = 256
JWT_SEGMENT_COUNT = 3
BASE64_BLOCK_SIZE = 4
MILLISECONDS_PER_SECOND = 1000.0
WS_POLICY_VIOLATION_CODE = 1008
WS_INTERNAL_ERROR_CODE = 1011
WS_MAX_REASON_CHARS = 120

type EngineKind = Literal["openai", "bsc"]
type ResponseLanguage = Literal["match", "ca"]
type SttKind = Literal["elevenlabs", "bsc-ca", "bsc"]


@dataclass(frozen=True)
class FactCheckerOptions:
    engine: EngineKind = "openai"
    fast_gate: bool = False
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]
    engine: EngineKind = "openai"
    fast_gate: bool = False
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


class AudioCheckOptions(BaseModel):
    engine: EngineKind = "openai"
    stt: SttKind = "bsc"
    language_code: str = ""
    fast_gate: bool = False
    use_rss_context: bool = True


class TranscriptionOptions(BaseModel):
    stt: SttKind = "bsc"
    language_code: str = ""


class TranscriptionResponse(BaseModel):
    text: str


class SignInRequest(BaseModel):
    email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=320)]
    password: Annotated[SecretStr, Field(min_length=1)]


class SignUpRequest(SignInRequest):
    password: Annotated[SecretStr, Field(min_length=6)]


class RefreshRequest(BaseModel):
    refresh_token: Annotated[str, Field(min_length=1)]


class MeResponse(BaseModel):
    id: str
    email: str
    is_admin: bool


@dataclass(frozen=True)
class SignedInUser:
    user: AuthUser
    access_token: str


class FactCheckHistoryResponse(BaseModel):
    checks: tuple[StoredFactCheck, ...]


class AnalyticsQuestionRequest(BaseModel):
    question: Annotated[str, Field(pattern=r"\S", max_length=500)]


class AnalyticsDashboardResponse(BaseModel):
    panels: tuple[AnalyticsPanel, ...]


class NewsResponse(BaseModel):
    articles: tuple[NewsArticle, ...]


class ScreenCandidateRequest(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=128)]
    text: Annotated[str, Field(pattern=r"\S")]
    visibility: Annotated[float, Field(ge=0.0, le=1.0)] = 1.0
    has_audio: bool = False


class ScreenCheckRequest(BaseModel):
    app: ScreenApp = ScreenApp.OTHER
    candidates: Annotated[tuple[ScreenCandidateRequest, ...], Field(min_length=1, max_length=8)]
    seen_ids: tuple[str, ...] = ()
    detect_slop: bool = True
    engine: EngineKind = "openai"
    use_rss_context: bool = True


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: Annotated[SecretStr, Field(min_length=1)]
    gemini_api_key: SecretStr = SecretStr("")
    elevenlabs_api_key: SecretStr = SecretStr("")
    bsc_api_key: SecretStr = SecretStr("")
    bsc_api_base_url: str = DEFAULT_BSC_BASE_URL
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_anon_key: str = ""


@dataclass
class NewsCache:
    fetched_at: datetime
    articles: tuple[NewsArticle, ...]


@dataclass(frozen=True)
class FactCheckCacheKey:
    engine: EngineKind
    fast: bool
    fast_gate: bool
    use_rss_context: bool
    include_triage: bool
    response_language: ResponseLanguage
    stripped_text: str


@dataclass
class _InFlightFactCheck:
    done: threading.Event = field(default_factory=threading.Event)
    result: FactCheck | None = None
    error: FactCheckError | None = None


class _JwtExpiryClaims(BaseModel):
    exp: int | None = None


_NEWS_CACHE: list[NewsCache] = []
_RSS_REFRESH_LOCK = threading.Lock()
_RSS_REFRESH_ACTIVE: list[bool] = [False]
_LIVE_VERDICT_CACHE: dict[str, tuple[datetime, CachedVerdictRecord]] = {}
_LIVE_REMOTE_SYNC_AT: list[datetime] = []
_FACT_CHECK_CACHE: dict[FactCheckCacheKey, tuple[datetime, FactCheck]] = {}
_FACT_CHECK_LOCK = threading.Lock()
_IN_FLIGHT_FACT_CHECKS: dict[FactCheckCacheKey, _InFlightFactCheck] = {}
_AUTH_USER_CACHE: dict[tuple[str, str], tuple[datetime, AuthUser]] = {}
_AUTH_CACHE_LOCK = threading.Lock()


def refresh_news_cache(now: datetime) -> tuple[NewsArticle, ...]:
    started_at = time.perf_counter()
    articles = fetch_news_articles()
    _NEWS_CACHE[:] = [NewsCache(fetched_at=now, articles=articles)]
    refresh_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
    LOGGER.info("rss_refresh articles=%d refresh_ms=%.1f", len(articles), refresh_ms)
    return articles


def _background_news_worker() -> None:
    try:
        refresh_news_cache(datetime.now(UTC))
    except FactCheckError as error:
        LOGGER.warning("Background RSS refresh failed: %s", error)
    finally:
        with _RSS_REFRESH_LOCK:
            _RSS_REFRESH_ACTIVE[0] = False


def trigger_background_news_refresh() -> None:
    should_start = False
    with _RSS_REFRESH_LOCK:
        if not _RSS_REFRESH_ACTIVE[0]:
            _RSS_REFRESH_ACTIVE[0] = True
            should_start = True
    if should_start:
        threading.Thread(target=_background_news_worker, daemon=True).start()


def get_warm_news_articles(now: datetime) -> tuple[NewsArticle, ...]:
    if _NEWS_CACHE:
        age = now - _NEWS_CACHE[0].fetched_at
        if age >= RSS_CACHE_TTL:
            trigger_background_news_refresh()
        if age < RSS_STALE_MAX_TTL:
            return _NEWS_CACHE[0].articles
    else:
        trigger_background_news_refresh()
    return ()


def get_cached_news_articles(now: datetime) -> tuple[NewsArticle, ...]:
    if _NEWS_CACHE and now - _NEWS_CACHE[0].fetched_at < RSS_CACHE_TTL:
        return _NEWS_CACHE[0].articles
    return refresh_news_cache(now)


def get_memory_live_verdict(
    reel_identity: str,
    visible_text: str,
    now: datetime,
) -> VerdictDisplay | None:
    expired_keys = [
        key
        for key, (cached_at, _record) in _LIVE_VERDICT_CACHE.items()
        if now - cached_at >= LIVE_VERDICT_CACHE_TTL
    ]
    for key in expired_keys:
        _LIVE_VERDICT_CACHE.pop(key, None)
    exact = _LIVE_VERDICT_CACHE.get(reel_identity)
    if exact is not None:
        return exact[1].display
    matched = find_best_cached_verdict(
        reel_identity,
        visible_text,
        (record for _cached_at, record in _LIVE_VERDICT_CACHE.values()),
    )
    if matched is not None:
        put_memory_live_verdict(
            reel_identity,
            visible_text or matched.visible_text,
            matched.display,
            now,
        )
        return matched.display
    return None


def put_memory_live_verdict(
    reel_identity: str,
    visible_text: str,
    display: VerdictDisplay,
    now: datetime,
) -> None:
    if len(_LIVE_VERDICT_CACHE) >= LIVE_VERDICT_CACHE_MAX_ITEMS:
        oldest_key = min(_LIVE_VERDICT_CACHE, key=lambda key: _LIVE_VERDICT_CACHE[key][0])
        _LIVE_VERDICT_CACHE.pop(oldest_key, None)
    _LIVE_VERDICT_CACHE[reel_identity] = (
        now,
        CachedVerdictRecord(
            reel_identity=reel_identity,
            display=display,
            visible_text=visible_text,
        ),
    )


def make_fact_check_cache_key(options: FactCheckerOptions, text: str) -> FactCheckCacheKey:
    return FactCheckCacheKey(
        engine=options.engine,
        fast=options.fast,
        fast_gate=options.fast_gate,
        use_rss_context=options.use_rss_context,
        include_triage=options.include_triage,
        response_language=options.response_language,
        stripped_text=text.strip(),
    )


def get_cached_fact_check(
    key: FactCheckCacheKey,
    now: datetime,
) -> FactCheck | None:
    entry = _FACT_CHECK_CACHE.get(key)
    if entry is not None:
        cached_at, fact_check = entry
        if now - cached_at < FACT_CHECK_CACHE_TTL:
            return fact_check
        _FACT_CHECK_CACHE.pop(key, None)
    return None


def put_cached_fact_check(
    key: FactCheckCacheKey,
    fact_check: FactCheck,
    now: datetime,
) -> None:
    if len(_FACT_CHECK_CACHE) >= FACT_CHECK_CACHE_MAX_ITEMS:
        oldest_key = min(_FACT_CHECK_CACHE, key=lambda item: _FACT_CHECK_CACHE[item][0])
        _FACT_CHECK_CACHE.pop(oldest_key, None)
    _FACT_CHECK_CACHE[key] = (now, fact_check)


def extract_jwt_expiry(access_token: str) -> datetime | None:
    segments = access_token.split(".")
    expiry: datetime | None = None
    if len(segments) == JWT_SEGMENT_COUNT:
        payload_segment = segments[1]
        padding = "=" * (-len(payload_segment) % BASE64_BLOCK_SIZE)
        try:
            decoded = base64.urlsafe_b64decode(payload_segment + padding)
            claims = _JwtExpiryClaims.model_validate_json(decoded)
        except (binascii.Error, ValueError, ValidationError):
            claims = _JwtExpiryClaims()
        if claims.exp is not None and claims.exp > 0:
            expiry = datetime.fromtimestamp(claims.exp, UTC)
    return expiry


def get_verified_user(
    config: SupabaseAuthConfig,
    *,
    access_token: str,
    now: datetime,
) -> AuthUser:
    token_digest = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    cache_key = (config.url, token_digest)
    with _AUTH_CACHE_LOCK:
        cached_entry = _AUTH_USER_CACHE.get(cache_key)
        if cached_entry is not None:
            expires_at, cached_user = cached_entry
            if now < expires_at:
                return cached_user
            _AUTH_USER_CACHE.pop(cache_key, None)
    user = get_user(config, access_token=access_token)
    expires_at = now + AUTH_USER_CACHE_TTL
    jwt_expiry = extract_jwt_expiry(access_token)
    if jwt_expiry is not None and jwt_expiry < expires_at:
        expires_at = jwt_expiry
    if now < expires_at:
        with _AUTH_CACHE_LOCK:
            if len(_AUTH_USER_CACHE) >= AUTH_USER_CACHE_MAX_ITEMS:
                oldest_key = min(_AUTH_USER_CACHE, key=lambda item: _AUTH_USER_CACHE[item][0])
                _AUTH_USER_CACHE.pop(oldest_key, None)
            _AUTH_USER_CACHE[cache_key] = (expires_at, user)
    return user


def save_fact_check_background(  # noqa: PLR0913
    config: SupabaseConfig,
    *,
    user_id: str | None,
    input_text: str,
    source_kind: SourceKind,
    fact_check: FactCheck,
    now: datetime,
) -> None:
    try:
        save_fact_check(
            config,
            user_id=user_id,
            input_text=input_text,
            source_kind=source_kind,
            fact_check=fact_check,
            now=now,
        )
    except StorageError as error:
        LOGGER.warning("Background fact-check persistence failed: %s", error)


@cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        raise HTTPException(status_code=503, detail="Fact checking is not configured.") from error


def get_bsc_config(settings: Settings) -> BscConfig:
    api_key = settings.bsc_api_key.get_secret_value()
    if not api_key:
        raise HTTPException(status_code=503, detail="BSC AINA API is not configured.")
    return BscConfig(base_url=settings.bsc_api_base_url, api_key=api_key)


def get_supabase_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupabaseConfig:
    service_role_key = settings.supabase_service_role_key.get_secret_value()
    if not settings.supabase_url or not service_role_key or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Fact-check storage is not configured.")
    return SupabaseConfig(
        url=settings.supabase_url,
        service_role_key=service_role_key,
        anon_key=settings.supabase_anon_key,
    )


def get_supabase_auth_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupabaseAuthConfig:
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Sign-in is not configured.")
    return SupabaseAuthConfig(url=settings.supabase_url, anon_key=settings.supabase_anon_key)


def get_signed_in_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> SignedInUser:
    return SignedInUser(
        user=get_verified_user(
            config,
            access_token=credentials.credentials,
            now=datetime.now(UTC),
        ),
        access_token=credentials.credentials,
    )


def get_optional_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str | None:
    if credentials:
        config = get_supabase_auth_config(settings)
        return get_verified_user(
            config,
            access_token=credentials.credentials,
            now=datetime.now(UTC),
        ).id
    return None


def make_store(config: SupabaseConfig, user_id: str | None) -> FactCheckStore:
    def store(
        input_text: str,
        source_kind: SourceKind,
        fact_check: FactCheck,
        now: datetime,
    ) -> StoredFactCheck:
        return save_fact_check(
            config,
            user_id=user_id,
            input_text=input_text,
            source_kind=source_kind,
            fact_check=fact_check,
            now=now,
        )

    return store


def rank_rss_articles(
    text: str,
    articles: tuple[NewsArticle, ...],
    settings: Settings,
) -> tuple[tuple[NewsArticle, ...], float]:
    if articles:
        candidates = select_relevant_articles_by_keywords(
            text,
            articles,
            limit=RSS_RERANK_CANDIDATE_LIMIT,
            min_overlap=1,
        )
        if candidates:
            bsc_key = settings.bsc_api_key.get_secret_value()
            if bsc_key:
                bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
                documents = tuple(
                    f"{article.title}. {article.summary}" if article.summary else article.title
                    for article in candidates
                )
                ranked = rerank_texts(text, documents, config=bsc_config, top_n=RSS_CONTEXT_LIMIT)
                matched = tuple(
                    candidates[item.index]
                    for item in ranked
                    if item.relevance_score >= RSS_RERANK_MIN_SCORE and item.index < len(candidates)
                )
                top_score = max((item.relevance_score for item in ranked), default=0.0)
                return matched, top_score
            return (
                select_relevant_articles_by_keywords(text, candidates, limit=RSS_CONTEXT_LIMIT),
                0.0,
            )
    return (), 0.0


def select_rss_articles(
    text: str,
    articles: tuple[NewsArticle, ...],
    settings: Settings,
) -> tuple[NewsArticle, ...]:
    return rank_rss_articles(text, articles, settings)[0]


def format_rss_context(articles: tuple[NewsArticle, ...]) -> tuple[tuple[EvidenceLink, ...], str]:
    evidence_links = tuple(
        EvidenceLink(title=f"{article.source}: {article.title}", url=article.url)
        for article in articles
    )
    lines = [
        f"- [{article.source}] {article.title} ({article.published_at}) — {article.summary} | URL: {article.url}"
        for article in articles
    ]
    return evidence_links, "\n".join(lines)


def attach_triage(fact_check: FactCheck, triage: TextTriage) -> FactCheck:
    if fact_check.claims:
        return FactCheck(
            claims=fact_check.claims,
            topic=triage.topic,
            danger_level=triage.danger_level,
            danger_score=triage.danger_score,
        )
    return FactCheck(claims=())


def resolve_rss_evidence_and_direct_check(
    text: str,
    settings: Settings,
    options: FactCheckerOptions,
) -> tuple[SupplementalContext, FactCheck | None]:
    if options.use_rss_context:
        now = datetime.now(UTC)
        articles = get_warm_news_articles(now) if options.fast else get_cached_news_articles(now)
        matched, top_score = rank_rss_articles(text, articles, settings)
        if matched:
            extra_evidence, extra_context = format_rss_context(matched)
            context = SupplementalContext(evidence=extra_evidence, text=extra_context)
            bsc_key = settings.bsc_api_key.get_secret_value()
            if bsc_key and top_score >= RSS_DIRECT_VERDICT_MIN_SCORE:
                bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
                snippets = tuple(
                    EvidenceSnippet(
                        title=f"{item.source}: {item.title}",
                        url=item.url,
                        summary=item.summary or item.title,
                    )
                    for item in matched
                )
                claims = evaluate_extracted_claims(
                    text,
                    config=bsc_config,
                    options=BscCheckOptions(
                        evidence_snippets=snippets,
                        response_language=options.response_language,
                        include_triage=False,
                        minimum_verdict_probability=RSS_DIRECT_MIN_VERDICT_PROBABILITY,
                    ),
                )
                if claims and all(
                    claim.verdict != Verdict.AMBER and bool(claim.sources) for claim in claims
                ):
                    LOGGER.info(
                        "rss_direct_verdict top_score=%.3f claims=%d",
                        top_score,
                        len(claims),
                    )
                    return context, FactCheck(claims=claims)
            return context, None
    return SupplementalContext(), None


def build_fact_checker(
    settings: Settings,
    options: FactCheckerOptions,
) -> Callable[[str], FactCheck]:
    if options.engine == "bsc":
        bsc_config = get_bsc_config(settings)

        def run_bsc(text: str) -> FactCheck:
            snippets: tuple[EvidenceSnippet, ...] = ()
            if options.use_rss_context:
                articles = get_cached_news_articles(datetime.now(UTC))
                snippets = tuple(
                    EvidenceSnippet(
                        title=f"{article.source}: {article.title}",
                        url=article.url,
                        summary=article.summary or article.title,
                    )
                    for article in articles
                )
            return check_with_bsc(
                text,
                config=bsc_config,
                options=BscCheckOptions(
                    evidence_snippets=snippets,
                    response_language=options.response_language,
                    include_triage=options.include_triage,
                ),
            )

        return run_bsc

    openai_key = settings.openai_api_key.get_secret_value()
    bsc_key = settings.bsc_api_key.get_secret_value()

    def run_openai_check(text: str) -> FactCheck:
        context, direct_fact_check = resolve_rss_evidence_and_direct_check(
            text,
            settings,
            options,
        )
        if direct_fact_check is not None:
            return direct_fact_check
        return check_with_openai(
            text,
            api_key=openai_key,
            context=context,
            fast=options.fast,
            response_language=options.response_language,
        )

    def run_openai(text: str) -> FactCheck:
        if bsc_key:
            bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
            if options.include_triage:
                if options.fast_gate:
                    triage = triage_text_with_catdecide(text, config=bsc_config)
                    if triage.is_verifiable:
                        return attach_triage(run_openai_check(text), triage)
                    return FactCheck(claims=())
                with ThreadPoolExecutor(max_workers=2) as executor:
                    triage_future = executor.submit(
                        triage_text_with_catdecide,
                        text,
                        config=bsc_config,
                    )
                    openai_future = executor.submit(run_openai_check, text)
                    fact_check = openai_future.result()
                    triage = triage_future.result()
                return attach_triage(fact_check, triage)
            if options.fast_gate and not has_verifiable_claim(text, config=bsc_config):
                return FactCheck(claims=())
        return run_openai_check(text)

    return run_openai


def build_transcriber(
    settings: Settings,
    *,
    stt: SttKind,
    language_code: str,
) -> Callable[[AudioRecording], str]:
    bsc_key = settings.bsc_api_key.get_secret_value()
    elevenlabs_key = settings.elevenlabs_api_key.get_secret_value()
    use_elevenlabs = stt == "elevenlabs" or (stt == "bsc" and not bsc_key and bool(elevenlabs_key))
    if use_elevenlabs:
        if not elevenlabs_key:
            raise HTTPException(status_code=503, detail="Audio transcription is not configured.")
        return lambda audio: transcribe_with_elevenlabs(
            audio,
            api_key=elevenlabs_key,
            language_code=language_code,
        )
    bsc_config = get_bsc_config(settings)
    model_name = "whisper-large-v3-ca" if stt == "bsc-ca" else "whisper"
    return lambda audio: transcribe_with_bsc(audio, config=bsc_config, model=model_name)


def read_media(upload: UploadFile) -> AudioRecording:
    media_type = upload.content_type
    if media_type is None or not media_type.startswith(("audio/", "video/")):
        raise HTTPException(status_code=415, detail="Expected an audio or video file.")
    content = upload.file.read(MAX_AUDIO_BYTES + 1)
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Media files must be at most 4 MiB.")
    if not content:
        raise HTTPException(status_code=422, detail="The media file is empty.")
    return AudioRecording(content=content, media_type=media_type)


def run_single_flight_fact_check(
    text: str,
    settings: Settings,
    options: FactCheckerOptions,
) -> tuple[FactCheck, bool]:
    stripped = text.strip()
    if stripped:
        now = datetime.now(UTC)
        cache_key = make_fact_check_cache_key(options, stripped)
        flight: _InFlightFactCheck | None = None
        existing: _InFlightFactCheck | None = None
        with _FACT_CHECK_LOCK:
            cached = get_cached_fact_check(cache_key, now)
            if cached is not None:
                return cached, True
            existing = _IN_FLIGHT_FACT_CHECKS.get(cache_key)
            if existing is None:
                flight = _InFlightFactCheck()
                _IN_FLIGHT_FACT_CHECKS[cache_key] = flight
        if existing is not None:
            existing.done.wait()
            if existing.error is not None:
                raise existing.error
            if existing.result is not None:
                return existing.result, True
        if flight is not None:
            checker = build_fact_checker(settings, options)
            try:
                result = check_facts(stripped, checker)
            except FactCheckError as error:
                flight.error = error
                with _FACT_CHECK_LOCK:
                    _IN_FLIGHT_FACT_CHECKS.pop(cache_key, None)
                flight.done.set()
                raise
            completed_at = datetime.now(UTC)
            with _FACT_CHECK_LOCK:
                put_cached_fact_check(cache_key, result, completed_at)
                _IN_FLIGHT_FACT_CHECKS.pop(cache_key, None)
            flight.result = result
            flight.done.set()
            return result, False
    return FactCheck(claims=()), True


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    trigger_background_news_refresh()
    yield


app = FastAPI(title="AinaHack2026", lifespan=lifespan)


@app.middleware("http")
async def disable_html_cache(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if "text/html" in content_type:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(FactCheckError)
def handle_fact_check_error(_request: Request, error: FactCheckError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.exception_handler(StorageError)
def handle_storage_error(_request: Request, error: StorageError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.exception_handler(EmptyQuestionError)
def handle_empty_question_error(_request: Request, error: EmptyQuestionError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(error)})


@app.exception_handler(AuthenticationError)
def handle_authentication_error(_request: Request, error: AuthenticationError) -> JSONResponse:
    return JSONResponse(status_code=401, content={"detail": str(error)})


@app.get("/v1/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/v1/news")
def get_news() -> NewsResponse:
    return NewsResponse(articles=get_cached_news_articles(datetime.now(UTC)))


@app.post("/v1/auth/sign-up", status_code=204)
def create_account(
    request: SignUpRequest,
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> None:
    sign_up(config, email=request.email, password=request.password.get_secret_value())


@app.post("/v1/auth/sign-in")
def create_session(
    request: SignInRequest,
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> AuthSession:
    return sign_in(config, email=request.email, password=request.password.get_secret_value())


@app.get("/v1/auth/google")
def redirect_to_google(
    redirect_to: str,
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> RedirectResponse:
    return RedirectResponse(google_sign_in_url(config, redirect_to=redirect_to))


@app.post("/v1/auth/refresh")
def renew_session(
    request: RefreshRequest,
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> AuthSession:
    return refresh_session(config, refresh_token=request.refresh_token)


@app.get("/v1/me")
def get_me(
    signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> MeResponse:
    return MeResponse(
        id=signed_in.user.id,
        email=signed_in.user.email,
        is_admin=is_admin(config, access_token=signed_in.access_token),
    )


@app.get("/v1/fact-checks")
def get_fact_checks(
    signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> FactCheckHistoryResponse:
    checks = fetch_recent_fact_checks(
        limit,
        lambda max_rows: list_fact_checks(
            config,
            access_token=signed_in.access_token,
            limit=max_rows,
        ),
    )
    return FactCheckHistoryResponse(checks=checks)


@app.post("/v1/fact-checks")
def create_fact_check(
    request: FactCheckRequest,
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    user_id: Annotated[str | None, Depends(get_optional_user_id)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> FactCheck:
    started_at = time.perf_counter()
    now = datetime.now(UTC)
    options = FactCheckerOptions(
        engine=request.engine,
        fast_gate=request.fast_gate,
        use_rss_context=request.use_rss_context,
        fast=request.fast,
        response_language=request.response_language,
        include_triage=request.include_triage,
    )
    result, cache_hit = run_single_flight_fact_check(request.text, settings, options)
    total_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
    LOGGER.info(
        "fact_check engine=%s fast=%s gate=%s cache_hit=%s claims=%d total_ms=%.1f",
        request.engine,
        request.fast,
        request.fast_gate,
        cache_hit,
        len(result.claims),
        total_ms,
    )
    if request.fast:
        if not cache_hit and result.claims:
            background_tasks.add_task(
                save_fact_check_background,
                config,
                user_id=user_id,
                input_text=request.text,
                source_kind=SourceKind.TEXT,
                fact_check=result,
                now=now,
            )
        return result
    save_fact_check(
        config,
        user_id=user_id,
        input_text=request.text,
        source_kind=SourceKind.TEXT,
        fact_check=result,
        now=now,
    )
    return result


@app.post("/v1/transcriptions")
def create_transcription(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[TranscriptionOptions, Depends()],
) -> TranscriptionResponse:
    started_at = time.perf_counter()
    recording = read_media(audio)
    transcribe = build_transcriber(
        settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    text = transcribe(recording)
    stt_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
    LOGGER.info(
        "transcription stt=%s bytes=%d chars=%d stt_ms=%.1f",
        options.stt,
        len(recording.content),
        len(text),
        stt_ms,
    )
    return TranscriptionResponse(text=text)


@app.post("/v1/fact-checks/audio")
def create_audio_fact_check(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[AudioCheckOptions, Depends()],
    user_id: Annotated[str | None, Depends(get_optional_user_id)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> FactCheck:
    started_at = time.perf_counter()
    recording = read_media(audio)
    transcribe = build_transcriber(
        settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    checker_options = FactCheckerOptions(
        engine=options.engine,
        fast_gate=options.fast_gate,
        use_rss_context=options.use_rss_context,
    )
    result = check_and_store_audio_facts(
        recording,
        transcribe,
        lambda text: run_single_flight_fact_check(text, settings, checker_options)[0],
        make_store(config, user_id),
    )
    total_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
    LOGGER.info(
        "audio_fact_check engine=%s stt=%s claims=%d total_ms=%.1f",
        options.engine,
        options.stt,
        len(result.claims),
        total_ms,
    )
    return result


def build_analytics_runner(
    config: SupabaseConfig,
) -> Callable[[AnalyticsQuery, datetime], AnalyticsResult]:
    return lambda query, now: run_analytics_query(config, query=query, now=now)


def build_analytics_planner(settings: Settings) -> Callable[[str], AnalyticsQuery]:
    api_key = settings.openai_api_key.get_secret_value()
    return lambda question: plan_analytics_query(question, api_key=api_key)


@app.get("/v1/analytics/dashboard")
def get_analytics_dashboard(
    _signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> AnalyticsDashboardResponse:
    return AnalyticsDashboardResponse(
        panels=build_analytics_dashboard(build_analytics_runner(config))
    )


@app.post("/v1/analytics/questions")
def create_analytics_answer(
    request: AnalyticsQuestionRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> AnalyticsAnswer:
    return answer_analytics_question(
        request.question.strip(),
        build_analytics_planner(settings),
        build_analytics_runner(config),
    )


@app.post("/v1/analytics/questions/audio")
def create_spoken_analytics_answer(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[TranscriptionOptions, Depends()],
    _signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> AnalyticsAnswer:
    recording = read_media(audio)
    return answer_spoken_analytics_question(
        recording,
        build_transcriber(settings, stt=options.stt, language_code=options.language_code),
        build_analytics_planner(settings),
        build_analytics_runner(config),
    )


def filter_screen_candidates(
    candidates: tuple[ScreenCandidateRequest, ...],
    seen_ids: tuple[str, ...],
) -> tuple[ScreenCandidate, ...]:
    seen = set(seen_ids)
    return tuple(
        ScreenCandidate(
            id=item.id,
            text=item.text.strip(),
            visibility=item.visibility,
            has_audio=item.has_audio,
        )
        for item in candidates
        if item.id not in seen
        and item.visibility >= MIN_SCREEN_VISIBILITY
        and len(item.text.strip()) >= MIN_SCREEN_TEXT_CHARS
    )


@app.post("/v1/screen/check")
def create_screen_check(
    request: ScreenCheckRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScreenCheckResult:
    eligible = filter_screen_candidates(request.candidates, request.seen_ids)
    if eligible:
        bsc_config = get_bsc_config(settings)
        selected_id, chooser_confidence, slop = choose_key_moment_and_slop(
            eligible,
            detect_slop=request.detect_slop,
            config=bsc_config,
        )
        chosen = next((item for item in eligible if item.id == selected_id), None)
        if chosen is not None:
            fact_checker = build_fact_checker(
                settings,
                FactCheckerOptions(
                    engine=request.engine,
                    fast_gate=False,
                    use_rss_context=request.use_rss_context,
                ),
            )
            service_role_key = settings.supabase_service_role_key.get_secret_value()
            if settings.supabase_url and service_role_key:
                config = SupabaseConfig(
                    url=settings.supabase_url,
                    service_role_key=service_role_key,
                    anon_key=settings.supabase_anon_key,
                )
                fact_check = check_and_store_facts(
                    chosen.text,
                    SourceKind.TEXT,
                    fact_checker,
                    make_store(config, None),
                )
            else:
                fact_check = check_facts(chosen.text, fact_checker)
            return ScreenCheckResult(
                action=ScreenAction.CHECKED,
                selected_id=selected_id,
                chooser_confidence=chooser_confidence,
                slop=slop,
                fact_check=fact_check,
            )
        return ScreenCheckResult(
            action=ScreenAction.SKIP,
            selected_id="",
            chooser_confidence=chooser_confidence,
            slop=slop,
            fact_check=FactCheck(claims=()),
        )
    return ScreenCheckResult(
        action=ScreenAction.SKIP,
        selected_id="",
        chooser_confidence=0.0,
        slop=(),
        fact_check=FactCheck(claims=()),
    )


def build_screen_classifier(settings: Settings) -> Callable[[bytes], ScreenClassification]:
    gemini_key = settings.gemini_api_key.get_secret_value()
    if gemini_key:
        return lambda jpeg_bytes: classify_screen_with_gemini(jpeg_bytes, api_key=gemini_key)
    openai_key = settings.openai_api_key.get_secret_value()
    return lambda jpeg_bytes: classify_screen_with_openai(jpeg_bytes, api_key=openai_key)


def build_live_services(
    settings: Settings,
    websocket: WebSocket,
    *,
    platform: LivePlatform,
    user_id: str | None,
    include_triage: bool = True,
) -> LiveSessionServices:
    bsc_key = settings.bsc_api_key.get_secret_value()
    bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key) if bsc_key else None
    stt_kind: SttKind = "bsc" if bsc_config is not None else "elevenlabs"
    transcribe = build_transcriber(settings, stt=stt_kind, language_code="")
    live_checker_options = FactCheckerOptions(
        engine="openai",
        fast_gate=False,
        use_rss_context=True,
        fast=True,
        include_triage=False,
    )
    service_role_key = settings.supabase_service_role_key.get_secret_value()
    supabase_config = (
        SupabaseConfig(
            url=settings.supabase_url,
            service_role_key=service_role_key,
            anon_key=settings.supabase_anon_key,
        )
        if settings.supabase_url and service_role_key
        else None
    )

    def triage_claim(text: str) -> TextTriage:
        if bsc_config is not None:
            if include_triage:
                return triage_text_with_catdecide(text, config=bsc_config)
            return TextTriage(is_verifiable=has_verifiable_claim(text, config=bsc_config))
        return TextTriage(is_verifiable=True)

    def check_live_text(text: str) -> FactCheck:
        return run_single_flight_fact_check(text, settings, live_checker_options)[0]

    def lookup_memory_verdict(reel_identity: str, visible_text: str) -> VerdictDisplay | None:
        return get_memory_live_verdict(reel_identity, visible_text, datetime.now(UTC))

    def load_cached_verdict(reel_identity: str, visible_text: str) -> VerdictDisplay | None:
        now = datetime.now(UTC)
        cached = get_memory_live_verdict(reel_identity, visible_text, now)
        if cached is not None:
            return cached
        if supabase_config is not None:
            needs_recent_sync = (
                not _LIVE_REMOTE_SYNC_AT or now - _LIVE_REMOTE_SYNC_AT[0] >= LIVE_REMOTE_SYNC_TTL
            )
            if needs_recent_sync:
                recent_rows = list_recent_cached_live_verdicts(
                    supabase_config,
                    limit=RECENT_LIVE_VERDICT_LIMIT,
                )
                _LIVE_REMOTE_SYNC_AT[:] = [now]
                records = tuple(
                    CachedVerdictRecord(reel_identity=row.reel_identity, display=row.display)
                    for row in recent_rows
                )
                for record in records:
                    if record.reel_identity not in _LIVE_VERDICT_CACHE:
                        put_memory_live_verdict(record.reel_identity, "", record.display, now)
                matched = find_best_cached_verdict(reel_identity, visible_text, records)
                if matched is not None:
                    put_memory_live_verdict(reel_identity, visible_text, matched.display, now)
                    return matched.display
            if reel_identity:
                stored = get_cached_live_verdict(supabase_config, reel_identity=reel_identity)
                if stored is not None:
                    put_memory_live_verdict(reel_identity, visible_text, stored, now)
                    return stored
        return None

    def store_cached_verdict(
        reel_identity: str,
        visible_text: str,
        display: VerdictDisplay,
    ) -> None:
        now = datetime.now(UTC)
        put_memory_live_verdict(reel_identity, visible_text, display, now)
        if supabase_config is not None:
            save_cached_live_verdict(
                supabase_config,
                reel_identity=reel_identity,
                display=display,
                now=now,
            )

    def persist_fact_check(text: str, fact_check: FactCheck, source_kind: SourceKind) -> None:
        if supabase_config is not None:
            save_fact_check(
                supabase_config,
                user_id=user_id,
                input_text=text,
                source_kind=source_kind,
                fact_check=fact_check,
                now=datetime.now(UTC),
            )

    send_lock = asyncio.Lock()

    async def send_display(
        display: LiveDisplay,
        meta: LiveDisplayMeta,
    ) -> None:
        async with send_lock:
            await websocket.send_json(
                display_to_payload(
                    display,
                    platform=platform,
                    meta=meta,
                    include_triage=include_triage,
                )
            )

    return LiveSessionServices(
        classify_screen=build_screen_classifier(settings),
        transcribe_audio=transcribe,
        triage_claim=triage_claim,
        check_text=check_live_text,
        lookup_memory_verdict=lookup_memory_verdict,
        load_cached_verdict=load_cached_verdict,
        store_cached_verdict=store_cached_verdict,
        persist_fact_check=persist_fact_check,
        send_display=send_display,
    )


async def receive_live_hello(websocket: WebSocket) -> str:
    first_message = await websocket.receive()
    message_type = first_message.get("type")
    if message_type == "websocket.disconnect":
        raise WebSocketDisconnect
    raw_text = first_message.get("text")
    if not isinstance(raw_text, str):
        raise LiveProtocolError("First message must be a JSON hello text frame.")
    return raw_text


async def receive_live_binary_frame(websocket: WebSocket) -> LiveBinaryFrame | None:
    message = await websocket.receive()
    if message.get("type") == "websocket.disconnect":
        return None
    raw_bytes = message.get("bytes")
    if not isinstance(raw_bytes, bytes):
        raise LiveProtocolError("Expected binary audio or screenshot frame after hello.")
    return parse_binary_frame(raw_bytes)


@app.websocket("/v1/live")
async def live_capture_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        settings = get_settings()
    except HTTPException as error:
        await websocket.close(code=WS_POLICY_VIOLATION_CODE, reason=str(error.detail))
        return

    try:
        hello = parse_hello(await receive_live_hello(websocket))
        platform = hello.platform
        user_id = (
            (
                await asyncio.to_thread(
                    get_verified_user,
                    get_supabase_auth_config(settings),
                    access_token=hello.access_token,
                    now=datetime.now(UTC),
                )
            ).id
            if hello.access_token
            else None
        )
        services = build_live_services(
            settings,
            websocket,
            platform=platform,
            user_id=user_id,
            include_triage=hello.include_triage,
        )
    except WebSocketDisconnect:
        return
    except (LiveProtocolError, AuthenticationError, HTTPException) as error:
        reason = error.detail if isinstance(error, HTTPException) else str(error)
        await websocket.close(code=WS_POLICY_VIOLATION_CODE, reason=str(reason))
        return
    except StorageError as error:
        await websocket.close(code=WS_INTERNAL_ERROR_CODE, reason=str(error)[:WS_MAX_REASON_CHARS])
        return

    session = LiveSession(platform=platform, services=services)

    async def keepalive_loop() -> None:
        while True:
            await asyncio.sleep(LIVE_KEEPALIVE_SECONDS)
            await session.send_keepalive()

    async def receive_loop() -> None:
        while True:
            frame = await receive_live_binary_frame(websocket)
            if frame is None:
                break
            await session.handle_frame(frame)

    keepalive_task = asyncio.create_task(keepalive_loop())
    screenshot_task = asyncio.create_task(session.run_screenshot_worker())
    receive_task = asyncio.create_task(receive_loop())
    try:
        done, pending = await asyncio.wait(
            {receive_task, screenshot_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except LiveProtocolError as error:
        await websocket.close(
            code=WS_POLICY_VIOLATION_CODE,
            reason=str(error)[:WS_MAX_REASON_CHARS],
        )
    except (FactCheckError, StorageError) as error:
        await websocket.close(
            code=WS_INTERNAL_ERROR_CODE,
            reason=str(error)[:WS_MAX_REASON_CHARS],
        )
    finally:
        for task in (keepalive_task, screenshot_task, receive_task):
            task.cancel()
        await asyncio.gather(keepalive_task, screenshot_task, receive_task, return_exceptions=True)
        await session.close()


app.frontend("/", directory="frontend/dist")
