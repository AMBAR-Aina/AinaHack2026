import asyncio
import base64
import binascii
import hashlib
import logging
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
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

from .app_store_connect import (
    AppStoreConnectConfig,
    add_team_members_to_internal_group,
    invite_to_team,
)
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
    SyncPersistence,
    answer_analytics_question,
    answer_spoken_analytics_question,
    build_analytics_dashboard,
    fetch_recent_fact_checks,
    run_with_failover,
)
from .bsc_client import (
    DEFAULT_BSC_BASE_URL,
    BscCheckOptions,
    BscConfig,
    EvidenceSnippet,
    check_with_bsc,
    choose_key_moment_and_slop,
    transcribe_with_bsc,
)
from .db import (
    SupabaseConfig,
    is_admin,
    list_fact_checks,
    run_analytics_query,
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
    GroundedCheckOptions,
    LiveBinaryFrame,
    LiveDisplay,
    LivePlatform,
    LiveProtocolError,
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
)
from .elevenlabs_transcription import transcribe_with_elevenlabs
from .gemini_fact_checker import check_with_gemini
from .live_session import (
    LiveDisplayMeta,
    LiveSession,
    LiveSessionServices,
    display_to_payload,
    parse_binary_frame,
    parse_hello,
)
from .openai_analytics_planner import plan_analytics_query
from .openai_fact_checker import check_with_openai
from .openai_transcription import transcribe_with_openai
from .rss_news import NewsArticle, fetch_news_articles, select_relevant_articles_by_keywords
from .screen_classifier import classify_screen_with_gemini, classify_screen_with_openai
from .supabase_auth import (
    SupabaseAuthConfig,
    exchange_code,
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
RSS_CONTEXT_LIMIT = 4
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
FALS_APP_ID = "6846203537"
INTERNAL_TESTER_GROUP_ID = "1beacd5d-15f4-4a77-9a77-13a125b156ab"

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


class TesterInviteRequest(BaseModel):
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
    elevenlabs_api_key: SecretStr = SecretStr("")
    bsc_api_key: SecretStr = SecretStr("")
    bsc_api_base_url: str = DEFAULT_BSC_BASE_URL
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_anon_key: str = ""
    app_store_connect_key_id: str = ""
    app_store_connect_issuer_id: str = ""
    app_store_connect_private_key: SecretStr = SecretStr("")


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


def get_app_store_connect_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AppStoreConnectConfig:
    if (
        not settings.app_store_connect_key_id
        or not settings.app_store_connect_issuer_id
        or not settings.app_store_connect_private_key.get_secret_value()
    ):
        raise HTTPException(status_code=503, detail="Tester invites are not configured.")
    return AppStoreConnectConfig(
        key_id=settings.app_store_connect_key_id,
        issuer_id=settings.app_store_connect_issuer_id,
        private_key=settings.app_store_connect_private_key.get_secret_value(),
        app_id=FALS_APP_ID,
        internal_group_id=INTERNAL_TESTER_GROUP_ID,
    )


def get_signed_in_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    config: Annotated[SupabaseAuthConfig, Depends(get_supabase_auth_config)],
) -> SignedInUser:
    return SignedInUser(
        user=get_verified_user(config, access_token=credentials.credentials, now=datetime.now(UTC)),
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


def build_fact_check_providers(
    settings: Settings,
    options: FactCheckOptions,
) -> FactCheckProviderFactory:
    if options.engine == "bsc":
        bsc_config = get_bsc_config(settings)

        def bsc_providers(_text: str) -> tuple[FactCheckProvider, ...]:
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
            bsc_options = BscCheckOptions(
                evidence_snippets=snippets,
                response_language=options.response_language,
                include_triage=options.include_triage,
            )
            return (
                ("bsc", lambda raw: check_with_bsc(raw, config=bsc_config, options=bsc_options)),
            )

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
        providers: list[FactCheckProvider] = []
        if options.engine == "gemini":
            if gemini_key:
                providers.append(
                    (
                        "gemini",
                        lambda raw: check_with_gemini(
                            raw,
                            api_key=gemini_key,
                            options=grounded_options,
                        ),
                    )
                )
            if openai_key:
                providers.append(
                    (
                        "openai",
                        lambda raw: check_with_openai(
                            raw,
                            api_key=openai_key,
                            options=grounded_options,
                        ),
                    )
                )
        else:
            if openai_key:
                providers.append(
                    (
                        "openai",
                        lambda raw: check_with_openai(
                            raw,
                            api_key=openai_key,
                            options=grounded_options,
                        ),
                    )
                )
            if gemini_key:
                providers.append(
                    (
                        "gemini",
                        lambda raw: check_with_gemini(
                            raw,
                            api_key=gemini_key,
                            options=grounded_options,
                        ),
                    )
                )
        return tuple(providers)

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


@app.post("/v1/testers", status_code=204)
def create_tester_invite(
    request: TesterInviteRequest,
    config: Annotated[AppStoreConnectConfig, Depends(get_app_store_connect_config)],
) -> None:
    invite_to_team(config, datetime.now(UTC), request.email)


@app.post("/v1/testers/sync", status_code=204)
def sync_internal_testers(
    config: Annotated[AppStoreConnectConfig, Depends(get_app_store_connect_config)],
) -> None:
    add_team_members_to_internal_group(config, datetime.now(UTC))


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
        use_rss_context=True,
        fast=True,
        response_language="ca",
        include_triage=context.include_triage,
    )
    persistence = build_persistence_policy(
        config=get_optional_supabase_config(settings),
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


@app.websocket("/v1/live")
async def live_capture_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        settings = get_settings()
    except HTTPException as error:
        await websocket.close(code=WS_POLICY_VIOLATION_CODE, reason=str(error.detail))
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
