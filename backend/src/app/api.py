import asyncio
import base64
import binascii
import hashlib
import logging
import secrets
import threading
import time
import tomllib
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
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
from pydantic import BaseModel, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.responses import Response
from starlette.websockets import WebSocketDisconnect

from .application import (
    BackgroundPersistence,
    FactCheckChannel,
    FactCheckChannelName,
    FactCheckChannelRequest,
    FactCheckEngine,
    FactCheckOptions,
    FactCheckProvider,
    FactCheckProviderFactory,
    FactCheckStore,
    NoPersistence,
    PersistencePolicy,
    StagedEngine,
    SyncPersistence,
    answer_analytics_question,
    answer_spoken_analytics_question,
    apply_pipeline_limits,
    build_analytics_dashboard,
    confirm_source_quotes,
    fetch_recent_fact_checks,
    run_staged_fact_check,
    run_with_failover,
)
from .bsc_client import (
    DEFAULT_BSC_BASE_URL,
    BscConfig,
    choose_key_moment_and_slop,
    explain_claim,
    extract_claims,
    judge_claim_with_catdecide,
    select_evidence_with_rerank,
    transcribe_with_bsc,
    triage_text_with_catdecide,
)
from .db import (
    SupabaseConfig,
    fetch_admin_metrics,
    find_shared_verdicts,
    insert_shared_verdict,
    is_admin,
    list_fact_checks,
    run_analytics_query,
    save_fact_check,
    save_tester_request,
    update_shared_verdict,
)
from .domain import (
    SHARED_VERDICT_LIFETIME,
    AdminMetrics,
    AnalyticsAnswer,
    AnalyticsPanel,
    AnalyticsQuery,
    AnalyticsResult,
    AudioRecording,
    AuthenticationError,
    AuthSession,
    AuthUser,
    CatdecideDecision,
    ClaimToExplain,
    ClaimTopic,
    DecisionModel,
    EmptyQuestionError,
    EngineConfig,
    EvidenceLink,
    EvidenceMode,
    EvidenceSnippet,
    Explanation,
    FactCheck,
    FactCheckError,
    FactEngineConfig,
    GptDecision,
    GroundedCheckOptions,
    JevDecision,
    LanguageModels,
    LiveBinaryFrame,
    LiveDisplay,
    LivePlatform,
    LiveProtocolError,
    NoEvidencePolicy,
    PipelineConfig,
    ResponseLanguage,
    ScreenAction,
    ScreenApp,
    ScreenCandidate,
    ScreenCheckResult,
    ScreenClassification,
    SourceKind,
    StorageError,
    StoredFactCheck,
    SupplementalContext,
    TextTriage,
    Verdict,
)
from .elevenlabs_realtime_transcription import open_elevenlabs_speech_stream
from .elevenlabs_transcription import transcribe_with_elevenlabs
from .gemini_fact_checker import check_with_gemini
from .live_session import (
    NO_SHARED_VERDICTS,
    LiveDisplayMeta,
    LiveSession,
    LiveSessionServices,
    SharedVerdictStore,
    SpeechStream,
    display_to_payload,
    parse_binary_frame,
    parse_hello,
)
from .openai_analytics_planner import plan_analytics_query
from .openai_fact_checker import (
    check_with_openai,
    explain_claim_with_openai,
    extract_claims_with_openai,
    search_web_evidence,
)
from .openai_transcription import transcribe_with_openai
from .rss_news import NewsArticle, fetch_news_articles, select_relevant_articles_by_keywords
from .screen_classifier import classify_screen_with_gemini, classify_screen_with_openai
from .source_pages import read_page_text
from .supabase_auth import (
    SupabaseAuthConfig,
    exchange_code,
    get_user,
    google_sign_in_url,
    refresh_session,
    sign_in,
    sign_up,
)
from .tavily_search import search_trusted_sources
from .typesafe_jev import (
    DEFAULT_TYPESAFE_BASE_URL,
    JevConfig,
    judge_claim_with_jev,
    select_evidence_with_jev,
    triage_text_with_jev,
)

LOGGER = logging.getLogger(__name__)
LIVE_SESSION_TAG: ContextVar[str] = ContextVar("live_session_tag", default="")
BASE_LOG_RECORD_FACTORY = logging.getLogRecordFactory()


def make_tagged_log_record(*args: object, **kwargs: object) -> logging.LogRecord:
    record = BASE_LOG_RECORD_FACTORY(*args, **kwargs)
    session_tag = LIVE_SESSION_TAG.get()
    if session_tag:
        record.msg = f"[{session_tag}] {record.msg}"
    return record


logging.setLogRecordFactory(make_tagged_log_record)
logging.getLogger("httpx").setLevel(logging.WARNING)


def start_live_session_log(platform: LivePlatform, user_id: str | None) -> None:
    LIVE_SESSION_TAG.set(
        f"live {platform.value} {secrets.token_hex(3)} user={user_id or 'anonymous'}"
    )
    LOGGER.info("live_start")


MAX_AUDIO_BYTES = 4 * 1024 * 1024
RSS_CACHE_TTL = timedelta(seconds=300)
RSS_STALE_MAX_TTL = timedelta(minutes=30)
RSS_CONTEXT_LIMIT = 4
FACT_ENGINE_CONFIG_PATH = Path(__file__).with_name("fact_engine.toml")
MIN_SCREEN_VISIBILITY = 0.25
MIN_SCREEN_TEXT_CHARS = 20
LIVE_KEEPALIVE_SECONDS = 2.0
AUTH_USER_CACHE_TTL = timedelta(minutes=2)
AUTH_USER_CACHE_MAX_ITEMS = 256
JWT_SEGMENT_COUNT = 3
BASE64_BLOCK_SIZE = 4
MILLISECONDS_PER_SECOND = 1000.0
WS_POLICY_VIOLATION_CODE = 1008
WS_INTERNAL_ERROR_CODE = 1011
WS_MAX_REASON_CHARS = 120

type SttKind = Literal["auto", "openai", "elevenlabs", "bsc-ca", "bsc"]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]
    engine: FactCheckEngine = "openai"
    fast_gate: bool = False
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


class AudioCheckOptions(BaseModel):
    engine: FactCheckEngine = "openai"
    stt: SttKind = "auto"
    language_code: str = ""
    fast_gate: bool = False
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


class TranscriptionOptions(BaseModel):
    stt: SttKind = "auto"
    language_code: str = ""


class TranscriptionResponse(BaseModel):
    text: str


class SignInRequest(BaseModel):
    email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=320)]
    password: Annotated[SecretStr, Field(min_length=1)]


class TesterRequestBody(BaseModel):
    email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=320)]


class SignUpRequest(SignInRequest):
    password: Annotated[SecretStr, Field(min_length=6)]


class RefreshRequest(BaseModel):
    refresh_token: Annotated[str, Field(min_length=1)]


class GoogleCodeRequest(BaseModel):
    auth_code: Annotated[str, Field(min_length=1)]
    code_verifier: Annotated[str, Field(min_length=43, max_length=128)]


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
    engine: FactCheckEngine = "openai"
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: Annotated[SecretStr, Field(min_length=1)]
    gemini_api_key: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")
    elevenlabs_api_key: SecretStr = SecretStr("")
    live_stt_streaming: bool = False
    bsc_api_key: SecretStr = SecretStr("")
    bsc_api_base_url: str = DEFAULT_BSC_BASE_URL
    typesafe_api_key: SecretStr = SecretStr("")
    typesafe_api_base_url: str = DEFAULT_TYPESAFE_BASE_URL
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_anon_key: str = ""


class PipelineFile(BaseModel, extra="forbid"):
    max_claims: Annotated[int, Field(ge=1)]
    max_sources_per_claim: Annotated[int, Field(ge=1)]
    no_evidence: NoEvidencePolicy


class ModelsFile(BaseModel, extra="forbid"):
    jev: Annotated[str, Field(min_length=1)]
    catdecide: Annotated[str, Field(min_length=1)]
    rerank: Annotated[str, Field(min_length=1)]


class EngineFile(BaseModel, extra="forbid"):
    decision: Literal["gpt", "jev", "catdecide"]
    evidence: EvidenceMode
    llm: Annotated[str, Field(min_length=1)]
    llm_fast: Annotated[str, Field(min_length=1)]


class EnginesFile(BaseModel, extra="forbid"):
    openai: EngineFile
    bsc: EngineFile

    @model_validator(mode="after")
    def bsc_has_no_gpt_decision(self) -> "EnginesFile":
        if self.bsc.decision == "gpt":
            raise ValueError("engines.bsc.decision cannot be gpt: only OpenAI runs that path.")
        return self


class FactEngineFile(BaseModel, extra="forbid"):
    pipeline: PipelineFile
    models: ModelsFile
    engines: EnginesFile


def to_decision_model(
    decision: Literal["gpt", "jev", "catdecide"], models: ModelsFile
) -> DecisionModel:
    if decision == "jev":
        return JevDecision(model=models.jev)
    if decision == "catdecide":
        return CatdecideDecision(model=models.catdecide, rerank_model=models.rerank)
    return GptDecision()


def to_engine_config(engine: EngineFile, models: ModelsFile) -> EngineConfig:
    return EngineConfig(
        decision=to_decision_model(engine.decision, models),
        evidence=engine.evidence,
        llm=LanguageModels(standard=engine.llm, fast=engine.llm_fast),
    )


@cache
def get_fact_engine_config() -> FactEngineConfig:
    parsed = FactEngineFile.model_validate(
        tomllib.loads(FACT_ENGINE_CONFIG_PATH.read_text(encoding="utf-8"))
    )
    return FactEngineConfig(
        pipeline=PipelineConfig(
            max_claims=parsed.pipeline.max_claims,
            max_sources_per_claim=parsed.pipeline.max_sources_per_claim,
            no_evidence=parsed.pipeline.no_evidence,
        ),
        openai=to_engine_config(parsed.engines.openai, parsed.models),
        bsc=to_engine_config(parsed.engines.bsc, parsed.models),
    )


@dataclass
class NewsCache:
    fetched_at: datetime
    articles: tuple[NewsArticle, ...]


class _JwtExpiryClaims(BaseModel):
    exp: int | None = None


_NEWS_CACHE: list[NewsCache] = []
_RSS_REFRESH_LOCK = threading.Lock()
_RSS_REFRESH_ACTIVE: list[bool] = [False]
_AUTH_USER_CACHE: dict[tuple[str, str], tuple[datetime, AuthUser]] = {}
_AUTH_CACHE_LOCK = threading.Lock()
FACT_CHECK_CHANNEL = FactCheckChannel()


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


@dataclass(frozen=True)
class BackgroundFactCheckSave:
    user_id: str | None
    input_text: str
    source_kind: SourceKind
    fact_check: FactCheck
    now: datetime


def save_fact_check_background(
    config: SupabaseConfig,
    record: BackgroundFactCheckSave,
) -> None:
    try:
        save_fact_check(
            config,
            user_id=record.user_id,
            input_text=record.input_text,
            source_kind=record.source_kind,
            fact_check=record.fact_check,
            now=record.now,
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


def get_jev_config(settings: Settings, model: str) -> JevConfig:
    api_key = settings.typesafe_api_key.get_secret_value()
    if not api_key:
        raise HTTPException(status_code=503, detail="TypeSafe Jev is not configured.")
    return JevConfig(base_url=settings.typesafe_api_base_url, api_key=api_key, model=model)


def get_optional_supabase_config(settings: Settings) -> SupabaseConfig | None:
    service_role_key = settings.supabase_service_role_key.get_secret_value()
    if settings.supabase_url and service_role_key:
        return SupabaseConfig(
            url=settings.supabase_url,
            service_role_key=service_role_key,
            anon_key=settings.supabase_anon_key,
        )
    return None


def get_supabase_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupabaseConfig:
    config = get_optional_supabase_config(settings)
    if config is None or not config.anon_key:
        raise HTTPException(status_code=503, detail="Fact-check storage is not configured.")
    return config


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
    user = get_verified_user(config, access_token=credentials.credentials, now=datetime.now(UTC))
    LOGGER.info("user=%s", user.id)
    return SignedInUser(user=user, access_token=credentials.credentials)


def get_optional_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str | None:
    if credentials:
        config = get_supabase_auth_config(settings)
        user_id = get_verified_user(
            config,
            access_token=credentials.credentials,
            now=datetime.now(UTC),
        ).id
        LOGGER.info("user=%s", user_id)
        return user_id
    LOGGER.info("user=anonymous")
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


@dataclass(frozen=True)
class FactCheckContext:
    settings: Settings
    user_id: str | None
    supabase_config: SupabaseConfig | None
    background_tasks: BackgroundTasks


def get_fact_check_context(
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    user_id: Annotated[str | None, Depends(get_optional_user_id)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> FactCheckContext:
    return FactCheckContext(
        settings=settings,
        user_id=user_id,
        supabase_config=config,
        background_tasks=background_tasks,
    )


def get_optional_fact_check_context(
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    user_id: Annotated[str | None, Depends(get_optional_user_id)],
) -> FactCheckContext:
    return FactCheckContext(
        settings=settings,
        user_id=user_id,
        supabase_config=get_optional_supabase_config(settings),
        background_tasks=background_tasks,
    )


def build_persistence_policy(
    *,
    config: SupabaseConfig | None,
    user_id: str | None,
    fast: bool,
    schedule_background: Callable[[Callable[[], None]], None],
) -> PersistencePolicy:
    if config is not None:
        if fast:

            def save_in_background(
                input_text: str,
                source_kind: SourceKind,
                fact_check: FactCheck,
                now: datetime,
            ) -> None:
                record = BackgroundFactCheckSave(
                    user_id=user_id,
                    input_text=input_text,
                    source_kind=source_kind,
                    fact_check=fact_check,
                    now=now,
                )
                schedule_background(lambda: save_fact_check_background(config, record))

            return BackgroundPersistence(save=save_in_background, claims_only=True)
        return SyncPersistence(store=make_store(config, user_id))
    return NoPersistence()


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


def build_supplemental_context(
    text: str,
    options: FactCheckOptions,
) -> SupplementalContext:
    if options.use_rss_context:
        now = datetime.now(UTC)
        articles = get_warm_news_articles(now) if options.fast else get_cached_news_articles(now)
        matched = select_relevant_articles_by_keywords(
            text,
            articles,
            limit=RSS_CONTEXT_LIMIT,
        )
        if matched:
            extra_evidence, extra_context = format_rss_context(matched)
            return SupplementalContext(evidence=extra_evidence, text=extra_context)
    return SupplementalContext()


def load_rss_snippets(options: FactCheckOptions) -> tuple[EvidenceSnippet, ...]:
    now = datetime.now(UTC)
    articles = get_warm_news_articles(now) if options.fast else get_cached_news_articles(now)
    return tuple(
        EvidenceSnippet(
            title=f"{article.source}: {article.title}",
            url=article.url,
            summary=article.summary or article.title,
        )
        for article in articles
    )


def no_web_evidence(
    claims: tuple[str, ...], _topic: ClaimTopic
) -> tuple[tuple[EvidenceSnippet, ...], ...]:
    return tuple(() for _claim in claims)


def build_language_model_steps(
    settings: Settings,
    engine_name: Literal["openai", "bsc"],
    models: LanguageModels,
    options: FactCheckOptions,
) -> tuple[Callable[[str], tuple[str, ...]], Callable[[ClaimToExplain], Explanation]]:
    explain_model = models.pick(fast=options.fast)
    if engine_name == "openai":
        openai_key = settings.openai_api_key.get_secret_value()

        def extract_with_openai(text: str) -> tuple[str, ...]:
            return extract_claims_with_openai(text, api_key=openai_key, model=models.fast)

        def explain_with_openai(item: ClaimToExplain) -> Explanation:
            return explain_claim_with_openai(
                item,
                api_key=openai_key,
                model=explain_model,
                response_language=options.response_language,
            )

        return extract_with_openai, explain_with_openai
    bsc_config = get_bsc_config(settings)

    def extract_with_bsc(text: str) -> tuple[str, ...]:
        return extract_claims(text, config=bsc_config, model=models.fast)

    def explain_with_bsc(item: ClaimToExplain) -> Explanation:
        return explain_claim(
            item,
            config=bsc_config,
            model=explain_model,
            response_language=options.response_language,
        )

    return extract_with_bsc, explain_with_bsc


type DecisionSteps = tuple[
    Callable[[str], TextTriage],
    Callable[[str, tuple[EvidenceSnippet, ...]], tuple[EvidenceSnippet, ...]],
    Callable[[str, tuple[EvidenceSnippet, ...]], Verdict],
]


def build_jev_steps(settings: Settings, decision: JevDecision, limit: int) -> DecisionSteps:
    jev_config = get_jev_config(settings, decision.model)

    def triage(text: str) -> TextTriage:
        return triage_text_with_jev(text, config=jev_config)

    def select(
        claim_text: str, candidates: tuple[EvidenceSnippet, ...]
    ) -> tuple[EvidenceSnippet, ...]:
        return select_evidence_with_jev(claim_text, candidates, config=jev_config, limit=limit)

    def judge(claim_text: str, evidence: tuple[EvidenceSnippet, ...]) -> Verdict:
        return judge_claim_with_jev(claim_text, evidence, config=jev_config)

    return triage, select, judge


def build_catdecide_steps(
    settings: Settings, decision: CatdecideDecision, limit: int
) -> DecisionSteps:
    bsc_config = get_bsc_config(settings)

    def triage(text: str) -> TextTriage:
        return triage_text_with_catdecide(text, config=bsc_config, model=decision.model)

    def select(
        claim_text: str, candidates: tuple[EvidenceSnippet, ...]
    ) -> tuple[EvidenceSnippet, ...]:
        return select_evidence_with_rerank(
            claim_text, candidates, config=bsc_config, model=decision.rerank_model, limit=limit
        )

    def judge(claim_text: str, evidence: tuple[EvidenceSnippet, ...]) -> Verdict:
        return judge_claim_with_catdecide(
            claim_text, evidence, config=bsc_config, model=decision.model
        )

    return triage, select, judge


def build_staged_engine(
    settings: Settings,
    engine_name: Literal["openai", "bsc"],
    engine: EngineConfig,
    decision: JevDecision | CatdecideDecision,
    options: FactCheckOptions,
) -> StagedEngine:
    limit = get_fact_engine_config().pipeline.max_sources_per_claim
    triage, select, judge = (
        build_jev_steps(settings, decision, limit)
        if isinstance(decision, JevDecision)
        else build_catdecide_steps(settings, decision, limit)
    )
    extract, explain = build_language_model_steps(settings, engine_name, engine.llm, options)
    search_web: Callable[[tuple[str, ...], ClaimTopic], tuple[tuple[EvidenceSnippet, ...], ...]] = (
        no_web_evidence
    )
    if engine.evidence == EvidenceMode.RSS_AND_WEB:
        openai_key = settings.openai_api_key.get_secret_value()
        search_model = engine.llm.pick(fast=options.fast)

        def search_web_with_openai(
            claims: tuple[str, ...], _topic: ClaimTopic
        ) -> tuple[tuple[EvidenceSnippet, ...], ...]:
            return search_web_evidence(
                claims, api_key=openai_key, model=search_model, fast=options.fast
            )

        search_web = search_web_with_openai
    if engine.evidence == EvidenceMode.RSS_AND_TAVILY:
        tavily_key = settings.tavily_api_key.get_secret_value()

        def search_web_with_tavily(
            claims: tuple[str, ...], topic: ClaimTopic
        ) -> tuple[tuple[EvidenceSnippet, ...], ...]:
            return search_trusted_sources(claims, topic, api_key=tavily_key)

        search_web = search_web_with_tavily

    def load_rss_evidence() -> tuple[EvidenceSnippet, ...]:
        return load_rss_snippets(options) if options.use_rss_context else ()

    return StagedEngine(
        triage=triage,
        extract_claims=extract,
        load_rss_evidence=load_rss_evidence,
        search_web=search_web,
        select_evidence=select,
        judge=judge,
        explain=explain,
    )


def build_engine_checker(
    settings: Settings,
    engine_name: Literal["openai", "bsc"],
    options: FactCheckOptions,
) -> Callable[[str], FactCheck]:
    config = get_fact_engine_config()
    engine = config.openai if engine_name == "openai" else config.bsc
    decision = engine.decision
    if isinstance(decision, GptDecision):
        openai_key = settings.openai_api_key.get_secret_value()

        def check_grounded(text: str) -> FactCheck:
            grounded_options = GroundedCheckOptions(
                context=build_supplemental_context(text, options),
                fast=options.fast,
                response_language=options.response_language,
                include_triage=options.include_triage,
                web_search=engine.evidence == EvidenceMode.RSS_AND_WEB,
                keep_unsourced_amber=config.pipeline.no_evidence == NoEvidencePolicy.AMBER,
            )
            return confirm_source_quotes(
                apply_pipeline_limits(
                    check_with_openai(
                        text, api_key=openai_key, options=grounded_options, models=engine.llm
                    ),
                    config.pipeline,
                ),
                read_page_text,
            )

        return check_grounded
    staged_engine = build_staged_engine(settings, engine_name, engine, decision, options)

    def check_staged(text: str) -> FactCheck:
        return run_staged_fact_check(
            text,
            engine=staged_engine,
            pipeline=config.pipeline,
            include_triage=options.include_triage,
        )

    return check_staged


def build_fact_check_providers(
    settings: Settings,
    options: FactCheckOptions,
) -> FactCheckProviderFactory:
    if options.engine == "bsc":
        bsc_checker = build_engine_checker(settings, "bsc", options)

        def bsc_providers(_text: str) -> tuple[FactCheckProvider, ...]:
            return (("bsc", bsc_checker),)

        return bsc_providers

    openai_key = settings.openai_api_key.get_secret_value()
    gemini_key = settings.gemini_api_key.get_secret_value()

    def grounded_providers(text: str) -> tuple[FactCheckProvider, ...]:
        grounded_options = GroundedCheckOptions(
            context=build_supplemental_context(text, options),
            fast=options.fast,
            response_language=options.response_language,
            include_triage=options.include_triage,
        )
        openai_providers: list[FactCheckProvider] = (
            [("openai", build_engine_checker(settings, "openai", options))] if openai_key else []
        )
        gemini_providers: list[FactCheckProvider] = (
            [
                (
                    "gemini",
                    lambda raw: check_with_gemini(
                        raw,
                        api_key=gemini_key,
                        options=grounded_options,
                    ),
                )
            ]
            if gemini_key
            else []
        )
        if options.engine == "gemini":
            return (*gemini_providers, *openai_providers)
        return (*openai_providers, *gemini_providers)

    return grounded_providers


def run_fact_check_through_channel(
    settings: Settings,
    request: FactCheckChannelRequest,
) -> FactCheck:
    return FACT_CHECK_CHANNEL.check(
        request,
        build_fact_check_providers(settings, request.options),
    ).fact_check


def run_audio_fact_check_through_channel(
    settings: Settings,
    *,
    recording: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    request: FactCheckChannelRequest,
) -> FactCheck:
    return FACT_CHECK_CHANNEL.check_audio(
        recording,
        transcribe=transcribe,
        request=request,
        build_providers=build_fact_check_providers(settings, request.options),
    ).fact_check


def build_transcriber(
    settings: Settings,
    *,
    stt: SttKind,
    language_code: str,
) -> Callable[[AudioRecording], str]:
    if stt in {"bsc", "bsc-ca"}:
        bsc_config = get_bsc_config(settings)
        model_name = "whisper-large-v3-ca" if stt == "bsc-ca" else "whisper"
        return lambda audio: transcribe_with_bsc(audio, config=bsc_config, model=model_name)

    elevenlabs_key = settings.elevenlabs_api_key.get_secret_value()
    bsc_key = settings.bsc_api_key.get_secret_value()
    openai_key = settings.openai_api_key.get_secret_value()

    available: dict[str, Callable[[AudioRecording], str]] = {}
    if elevenlabs_key:
        available["elevenlabs"] = lambda audio: transcribe_with_elevenlabs(
            audio,
            api_key=elevenlabs_key,
            language_code=language_code,
        )
    if bsc_key:
        bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
        available["bsc-ca"] = lambda audio: transcribe_with_bsc(
            audio,
            config=bsc_config,
            model="whisper-large-v3-ca",
        )
    if openai_key:
        available["openai"] = lambda audio: transcribe_with_openai(
            audio,
            api_key=openai_key,
            language_code=language_code,
        )

    order_by_kind: dict[str, tuple[str, ...]] = {
        "auto": ("elevenlabs", "bsc-ca", "openai"),
        "elevenlabs": ("elevenlabs", "bsc-ca", "openai"),
        "openai": ("openai", "elevenlabs", "bsc-ca"),
    }
    providers = tuple((name, available[name]) for name in order_by_kind[stt] if name in available)
    if not providers:
        raise HTTPException(status_code=503, detail="Audio transcription is not configured.")
    return lambda audio: run_with_failover(providers, audio, stage="stt")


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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_fact_engine_config()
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


@app.post("/v1/tester-requests", status_code=204)
def create_tester_request(
    request: TesterRequestBody,
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> None:
    save_tester_request(config, email=request.email.lower(), now=datetime.now(UTC))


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
    code_challenge: Annotated[str | None, Query(min_length=43, max_length=128)] = None,
) -> RedirectResponse:
    return RedirectResponse(
        google_sign_in_url(config, redirect_to=redirect_to, code_challenge=code_challenge)
    )


@app.post("/v1/auth/google/session")
def exchange_google_code(
    request: GoogleCodeRequest,
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> AuthSession:
    return exchange_code(config, auth_code=request.auth_code, code_verifier=request.code_verifier)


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


@app.get("/v1/admin/metrics")
def get_admin_metrics(
    signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> AdminMetrics:
    if is_admin(config, access_token=signed_in.access_token):
        return fetch_admin_metrics(config)
    raise HTTPException(status_code=403, detail="Only admins can read the metrics.")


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
    context: Annotated[FactCheckContext, Depends(get_fact_check_context)],
) -> FactCheck:
    options = FactCheckOptions(
        engine=request.engine,
        use_rss_context=request.use_rss_context,
        fast=request.fast,
        response_language=request.response_language,
        include_triage=request.include_triage,
    )
    persistence = build_persistence_policy(
        config=context.supabase_config,
        user_id=context.user_id,
        fast=request.fast,
        schedule_background=context.background_tasks.add_task,
    )
    return run_fact_check_through_channel(
        context.settings,
        FactCheckChannelRequest(
            channel=FactCheckChannelName.TEXT,
            text=request.text,
            source_kind=SourceKind.TEXT,
            options=options,
            persistence=persistence,
        ),
    )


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
    options: Annotated[AudioCheckOptions, Depends()],
    context: Annotated[FactCheckContext, Depends(get_fact_check_context)],
) -> FactCheck:
    recording = read_media(audio)
    transcribe = build_transcriber(
        context.settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    checker_options = FactCheckOptions(
        engine=options.engine,
        use_rss_context=options.use_rss_context,
        fast=options.fast,
        response_language=options.response_language,
        include_triage=options.include_triage,
    )
    persistence = build_persistence_policy(
        config=context.supabase_config,
        user_id=context.user_id,
        fast=options.fast,
        schedule_background=context.background_tasks.add_task,
    )
    return run_audio_fact_check_through_channel(
        context.settings,
        recording=recording,
        transcribe=transcribe,
        request=FactCheckChannelRequest(
            channel=FactCheckChannelName.AUDIO,
            text="",
            source_kind=SourceKind.AUDIO,
            options=checker_options,
            persistence=persistence,
        ),
    )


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
    context: Annotated[FactCheckContext, Depends(get_optional_fact_check_context)],
) -> ScreenCheckResult:
    eligible = filter_screen_candidates(request.candidates, request.seen_ids)
    if eligible:
        bsc_config = get_bsc_config(context.settings)
        selected_id, chooser_confidence, slop = choose_key_moment_and_slop(
            eligible,
            detect_slop=request.detect_slop,
            config=bsc_config,
        )
        chosen = next((item for item in eligible if item.id == selected_id), None)
        if chosen is not None:
            options = FactCheckOptions(
                engine=request.engine,
                use_rss_context=request.use_rss_context,
                fast=request.fast,
                response_language=request.response_language,
                include_triage=request.include_triage,
            )
            persistence = build_persistence_policy(
                config=context.supabase_config,
                user_id=context.user_id,
                fast=request.fast,
                schedule_background=context.background_tasks.add_task,
            )
            fact_check = run_fact_check_through_channel(
                context.settings,
                FactCheckChannelRequest(
                    channel=FactCheckChannelName.SCREEN,
                    text=chosen.text,
                    source_kind=SourceKind.TEXT,
                    options=options,
                    persistence=persistence,
                ),
            )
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
    openai_key = settings.openai_api_key.get_secret_value()
    providers: list[tuple[str, Callable[[bytes], ScreenClassification]]] = []
    if gemini_key:
        providers.append(
            (
                "gemini",
                lambda jpeg_bytes: classify_screen_with_gemini(jpeg_bytes, api_key=gemini_key),
            )
        )
    if openai_key:
        providers.append(
            (
                "openai",
                lambda jpeg_bytes: classify_screen_with_openai(jpeg_bytes, api_key=openai_key),
            )
        )
    return lambda jpeg_bytes: run_with_failover(
        tuple(providers),
        jpeg_bytes,
        stage="screen_classifier",
    )


LIVE_CHECKER_VERSION = "live-openai-fast-ca-1"
USE_SHARED_VERDICTS = False


def build_shared_verdict_store(config: SupabaseConfig | None) -> SharedVerdictStore:
    if config is not None:
        return SharedVerdictStore(
            find=lambda author_handle: find_shared_verdicts(
                config,
                author_handle=author_handle,
                checker_version=LIVE_CHECKER_VERSION,
                now=datetime.now(UTC),
            ),
            insert=lambda reel, display: insert_shared_verdict(
                config,
                reel=reel,
                display=display,
                checker_version=LIVE_CHECKER_VERSION,
                expires_at=datetime.now(UTC) + SHARED_VERDICT_LIFETIME,
            ),
            update=lambda shared: update_shared_verdict(
                config,
                shared=shared,
                expires_at=datetime.now(UTC) + SHARED_VERDICT_LIFETIME,
            ),
        )
    return NO_SHARED_VERDICTS


@dataclass(frozen=True)
class LiveServiceContext:
    platform: LivePlatform
    user_id: str | None
    include_triage: bool
    schedule_background: Callable[[Callable[[], None]], None]


def build_live_services(
    settings: Settings,
    websocket: WebSocket,
    context: LiveServiceContext,
) -> LiveSessionServices:
    transcribe = build_transcriber(settings, stt="auto", language_code="")
    live_checker_options = FactCheckOptions(
        engine="openai",
        use_rss_context=False,
        fast=True,
        response_language="ca",
        include_triage=context.include_triage,
    )
    supabase_config = get_optional_supabase_config(settings)
    persistence = build_persistence_policy(
        config=supabase_config,
        user_id=context.user_id,
        fast=True,
        schedule_background=context.schedule_background,
    )

    def check_live_text(text: str, source_kind: SourceKind) -> FactCheck:
        return run_fact_check_through_channel(
            settings,
            FactCheckChannelRequest(
                channel=FactCheckChannelName.LIVE,
                text=text,
                source_kind=source_kind,
                options=live_checker_options,
                persistence=persistence,
            ),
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
                    platform=context.platform,
                    meta=meta,
                    include_triage=context.include_triage,
                )
            )

    return LiveSessionServices(
        classify_screen=build_screen_classifier(settings),
        transcribe_audio=transcribe,
        check_text=check_live_text,
        send_display=send_display,
        open_speech_stream=build_speech_stream_opener(settings),
        shared_verdicts=(
            build_shared_verdict_store(supabase_config)
            if USE_SHARED_VERDICTS
            else NO_SHARED_VERDICTS
        ),
    )


def build_speech_stream_opener(
    settings: Settings,
) -> Callable[[], Awaitable[SpeechStream]] | None:
    elevenlabs_key = settings.elevenlabs_api_key.get_secret_value()
    if settings.live_stt_streaming and not elevenlabs_key:
        raise HTTPException(status_code=503, detail="Streaming transcription is not configured.")
    if settings.live_stt_streaming:
        return lambda: open_elevenlabs_speech_stream(api_key=elevenlabs_key)
    return None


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


def make_live_background_scheduler(
    loop: asyncio.AbstractEventLoop,
) -> tuple[set[asyncio.Task[None]], Callable[[Callable[[], None]], None]]:
    persist_tasks: set[asyncio.Task[None]] = set()

    def spawn_persist(work: Callable[[], None]) -> None:
        task = asyncio.create_task(asyncio.to_thread(work))
        persist_tasks.add(task)
        task.add_done_callback(persist_tasks.discard)

    def schedule_background(work: Callable[[], None]) -> None:
        if not loop.is_closed():
            loop.call_soon_threadsafe(spawn_persist, work)

    return persist_tasks, schedule_background


async def close_live_socket(websocket: WebSocket, code: int, reason: str) -> None:
    LOGGER.warning("live_closed code=%d reason=%s", code, reason)
    await websocket.close(code=code, reason=reason[:WS_MAX_REASON_CHARS])


@app.websocket("/v1/live")
async def live_capture_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        settings = get_settings()
    except HTTPException as error:
        await close_live_socket(websocket, WS_POLICY_VIOLATION_CODE, str(error.detail))
        return

    persist_tasks, schedule_live_background = make_live_background_scheduler(
        asyncio.get_running_loop()
    )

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
        start_live_session_log(platform, user_id)
        services = build_live_services(
            settings,
            websocket,
            LiveServiceContext(
                platform=platform,
                user_id=user_id,
                include_triage=hello.include_triage,
                schedule_background=schedule_live_background,
            ),
        )
    except WebSocketDisconnect:
        return
    except (LiveProtocolError, AuthenticationError, HTTPException) as error:
        reason = error.detail if isinstance(error, HTTPException) else str(error)
        await close_live_socket(websocket, WS_POLICY_VIOLATION_CODE, str(reason))
        return
    except StorageError as error:
        await close_live_socket(websocket, WS_INTERNAL_ERROR_CODE, str(error))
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
        await close_live_socket(websocket, WS_POLICY_VIOLATION_CODE, str(error))
    except (FactCheckError, StorageError) as error:
        await close_live_socket(websocket, WS_INTERNAL_ERROR_CODE, str(error))
    finally:
        for task in (keepalive_task, screenshot_task, receive_task, *persist_tasks):
            task.cancel()
        await asyncio.gather(
            keepalive_task,
            screenshot_task,
            receive_task,
            *persist_tasks,
            return_exceptions=True,
        )
        await session.close()


app.frontend("/", directory="frontend/dist")
