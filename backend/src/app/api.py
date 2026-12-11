import asyncio
import logging
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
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
RSS_CACHE_TTL = timedelta(seconds=120)
RSS_RERANK_MIN_SCORE = 0.25
RSS_CONTEXT_LIMIT = 4
MIN_SCREEN_VISIBILITY = 0.25
MIN_SCREEN_TEXT_CHARS = 20
LIVE_KEEPALIVE_SECONDS = 2.0
LIVE_VERDICT_CACHE_TTL = timedelta(minutes=30)
LIVE_VERDICT_CACHE_MAX_ITEMS = 256
FACT_CHECK_CACHE_TTL = timedelta(minutes=30)
FACT_CHECK_CACHE_MAX_ITEMS = 512
WS_POLICY_VIOLATION_CODE = 1008
WS_INTERNAL_ERROR_CODE = 1011
WS_MAX_REASON_CHARS = 120

type EngineKind = Literal["openai", "bsc"]
type ResponseLanguage = Literal["match", "ca"]
type SttKind = Literal["elevenlabs", "bsc-ca", "bsc"]
type FactCheckCacheKey = tuple[EngineKind, bool, bool, ResponseLanguage, str]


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
    stt: SttKind = "elevenlabs"
    language_code: str = ""
    fast_gate: bool = False
    use_rss_context: bool = True


class TranscriptionOptions(BaseModel):
    stt: SttKind = "elevenlabs"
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


_NEWS_CACHE: list[NewsCache] = []
_LIVE_VERDICT_CACHE: dict[str, tuple[datetime, CachedVerdictRecord]] = {}
_FACT_CHECK_CACHE: dict[FactCheckCacheKey, tuple[datetime, FactCheck]] = {}


def get_warm_news_articles(now: datetime) -> tuple[NewsArticle, ...]:
    if _NEWS_CACHE and now - _NEWS_CACHE[0].fetched_at < RSS_CACHE_TTL:
        return _NEWS_CACHE[0].articles
    return ()


def get_cached_news_articles(now: datetime) -> tuple[NewsArticle, ...]:
    warm = get_warm_news_articles(now)
    if warm:
        return warm
    articles = fetch_news_articles()
    _NEWS_CACHE[:] = [NewsCache(fetched_at=now, articles=articles)]
    return articles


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


def normalize_fact_check_cache_key(
    engine: EngineKind,
    *,
    fast_gate: bool,
    include_triage: bool,
    response_language: ResponseLanguage,
    text: str,
) -> FactCheckCacheKey:
    normalized = " ".join(text.split()).casefold()
    return (engine, fast_gate, include_triage, response_language, normalized)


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
        user=get_user(config, access_token=credentials.credentials),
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
        return get_user(config, access_token=credentials.credentials).id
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


def select_rss_articles(
    text: str,
    articles: tuple[NewsArticle, ...],
    settings: Settings,
) -> tuple[NewsArticle, ...]:
    if not articles:
        return ()
    bsc_key = settings.bsc_api_key.get_secret_value()
    if bsc_key:
        bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
        documents = tuple(
            f"{article.title}. {article.summary}" if article.summary else article.title
            for article in articles
        )
        ranked = rerank_texts(text, documents, config=bsc_config, top_n=RSS_CONTEXT_LIMIT)
        return tuple(
            articles[item.index]
            for item in ranked
            if item.relevance_score >= RSS_RERANK_MIN_SCORE and item.index < len(articles)
        )
    return select_relevant_articles_by_keywords(text, articles, limit=RSS_CONTEXT_LIMIT)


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


def build_supplemental_context(
    text: str,
    settings: Settings,
    options: FactCheckerOptions,
) -> SupplementalContext:
    if options.use_rss_context:
        if options.fast:
            warm_articles = get_warm_news_articles(datetime.now(UTC))
            matched = select_relevant_articles_by_keywords(
                text,
                warm_articles,
                limit=RSS_CONTEXT_LIMIT,
            )
        else:
            articles = get_cached_news_articles(datetime.now(UTC))
            matched = select_rss_articles(text, articles, settings)
        if matched:
            extra_evidence, extra_context = format_rss_context(matched)
            return SupplementalContext(evidence=extra_evidence, text=extra_context)
    return SupplementalContext()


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
        return check_with_openai(
            text,
            api_key=openai_key,
            context=build_supplemental_context(text, settings, options),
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
    if stt == "elevenlabs":
        api_key = settings.elevenlabs_api_key.get_secret_value()
        if not api_key:
            raise HTTPException(status_code=503, detail="Audio transcription is not configured.")
        return lambda audio: transcribe_with_elevenlabs(
            audio,
            api_key=api_key,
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


app = FastAPI(title="AinaHack2026")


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
    now = datetime.now(UTC)
    cache_key = normalize_fact_check_cache_key(
        request.engine,
        fast_gate=request.fast_gate,
        include_triage=request.include_triage,
        response_language=request.response_language,
        text=request.text,
    )
    if request.fast:
        cached = get_cached_fact_check(cache_key, now)
        if cached is not None:
            return cached
    fact_checker = build_fact_checker(
        settings,
        FactCheckerOptions(
            engine=request.engine,
            fast_gate=request.fast_gate,
            use_rss_context=request.use_rss_context,
            fast=request.fast,
            response_language=request.response_language,
            include_triage=request.include_triage,
        ),
    )
    if request.fast:
        result = check_facts(request.text, fact_checker)
        put_cached_fact_check(cache_key, result, now)
        if result.claims:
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
    return check_and_store_facts(
        request.text,
        SourceKind.TEXT,
        fact_checker,
        make_store(config, user_id),
    )


# Studio streams a recording as pause-delimited chunks: it shows each transcript as it arrives
# and fact-checks it through /v1/fact-checks.
@app.post("/v1/transcriptions")
def create_transcription(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[TranscriptionOptions, Depends()],
) -> TranscriptionResponse:
    transcribe = build_transcriber(
        settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    return TranscriptionResponse(text=transcribe(read_media(audio)))


@app.post("/v1/fact-checks/audio")
def create_audio_fact_check(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[AudioCheckOptions, Depends()],
    user_id: Annotated[str | None, Depends(get_optional_user_id)],
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
) -> FactCheck:
    recording = read_media(audio)
    transcribe = build_transcriber(
        settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    fact_checker = build_fact_checker(
        settings,
        FactCheckerOptions(
            engine=options.engine,
            fast_gate=options.fast_gate,
            use_rss_context=options.use_rss_context,
        ),
    )
    return check_and_store_audio_facts(
        recording,
        transcribe,
        fact_checker,
        make_store(config, user_id),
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
    has_elevenlabs = bool(settings.elevenlabs_api_key.get_secret_value())
    stt_kind: SttKind = "elevenlabs" if has_elevenlabs else "bsc"
    transcribe = build_transcriber(settings, stt=stt_kind, language_code="")
    fact_checker = build_fact_checker(
        settings,
        FactCheckerOptions(
            engine="openai",
            fast_gate=False,
            use_rss_context=True,
            fast=True,
            include_triage=False,
        ),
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
        return check_facts(text, fact_checker)

    def lookup_memory_verdict(reel_identity: str, visible_text: str) -> VerdictDisplay | None:
        return get_memory_live_verdict(reel_identity, visible_text, datetime.now(UTC))

    def load_cached_verdict(reel_identity: str, visible_text: str) -> VerdictDisplay | None:
        now = datetime.now(UTC)
        cached = get_memory_live_verdict(reel_identity, visible_text, now)
        if cached is not None:
            return cached
        if supabase_config is not None:
            recent_rows = list_recent_cached_live_verdicts(
                supabase_config,
                limit=RECENT_LIVE_VERDICT_LIMIT,
            )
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
            if len(recent_rows) >= RECENT_LIVE_VERDICT_LIMIT:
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

    def persist_fact_check(text: str, fact_check: FactCheck) -> None:
        if supabase_config is not None:
            save_fact_check(
                supabase_config,
                user_id=user_id,
                input_text=text,
                source_kind=SourceKind.AUDIO,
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
                    get_user,
                    get_supabase_auth_config(settings),
                    access_token=hello.access_token,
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
