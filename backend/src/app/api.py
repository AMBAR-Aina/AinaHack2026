from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from .application import (
    FactCheckStore,
    check_and_store_audio_facts,
    check_and_store_facts,
    check_audio_facts,
    check_facts,
    fetch_recent_fact_checks,
)
from .bsc_client import (
    DEFAULT_BSC_BASE_URL,
    BscConfig,
    EvidenceSnippet,
    check_with_bsc,
    choose_key_moment_and_slop,
    has_verifiable_claim,
    rerank_texts,
    transcribe_with_bsc,
)
from .db import SupabaseConfig, list_fact_checks, save_fact_check
from .domain import (
    AudioRecording,
    EvidenceLink,
    FactCheck,
    FactCheckError,
    ScreenAction,
    ScreenApp,
    ScreenCandidate,
    ScreenCheckResult,
    SourceKind,
    StorageError,
    StoredFactCheck,
)
from .elevenlabs_transcription import transcribe_with_elevenlabs
from .openai_fact_checker import check_with_openai
from .rss_news import NewsArticle, fetch_news_articles, select_relevant_articles_by_keywords

MAX_AUDIO_BYTES = 4 * 1024 * 1024
RSS_CACHE_TTL = timedelta(seconds=120)
RSS_RERANK_MIN_SCORE = 0.25
RSS_CONTEXT_LIMIT = 4
MIN_SCREEN_VISIBILITY = 0.25
MIN_SCREEN_TEXT_CHARS = 20

type EngineKind = Literal["openai", "bsc"]
type SttKind = Literal["elevenlabs", "bsc-ca", "bsc"]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]
    engine: EngineKind = "openai"
    fast_gate: bool = False
    use_rss_context: bool = True


class AudioCheckOptions(BaseModel):
    engine: EngineKind = "openai"
    stt: SttKind = "elevenlabs"
    language_code: str = ""
    fast_gate: bool = False
    use_rss_context: bool = True


class FactCheckHistoryResponse(BaseModel):
    checks: tuple[StoredFactCheck, ...]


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
    elevenlabs_api_key: SecretStr = SecretStr("")
    bsc_api_key: SecretStr = SecretStr("")
    bsc_api_base_url: str = DEFAULT_BSC_BASE_URL
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")


@dataclass
class NewsCache:
    fetched_at: datetime
    articles: tuple[NewsArticle, ...]


_NEWS_CACHE: list[NewsCache] = []


def get_cached_news_articles(now: datetime) -> tuple[NewsArticle, ...]:
    if _NEWS_CACHE and now - _NEWS_CACHE[0].fetched_at < RSS_CACHE_TTL:
        return _NEWS_CACHE[0].articles
    articles = fetch_news_articles()
    _NEWS_CACHE[:] = [NewsCache(fetched_at=now, articles=articles)]
    return articles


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
    if not settings.supabase_url or not service_role_key:
        raise HTTPException(status_code=503, detail="Fact-check storage is not configured.")
    return SupabaseConfig(url=settings.supabase_url, service_role_key=service_role_key)


def make_store(config: SupabaseConfig) -> FactCheckStore:
    def store(
        input_text: str,
        source_kind: SourceKind,
        fact_check: FactCheck,
        now: datetime,
    ) -> StoredFactCheck:
        return save_fact_check(
            config,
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


def build_fact_checker(
    settings: Settings,
    *,
    engine: EngineKind,
    fast_gate: bool,
    use_rss_context: bool,
) -> Callable[[str], FactCheck]:
    if engine == "bsc":
        bsc_config = get_bsc_config(settings)

        def run_bsc(text: str) -> FactCheck:
            snippets: tuple[EvidenceSnippet, ...] = ()
            if use_rss_context:
                articles = get_cached_news_articles(datetime.now(UTC))
                snippets = tuple(
                    EvidenceSnippet(
                        title=f"{article.source}: {article.title}",
                        url=article.url,
                        summary=article.summary or article.title,
                    )
                    for article in articles
                )
            return check_with_bsc(text, config=bsc_config, evidence_snippets=snippets)

        return run_bsc

    openai_key = settings.openai_api_key.get_secret_value()
    bsc_key = settings.bsc_api_key.get_secret_value()

    def run_openai(text: str) -> FactCheck:
        if fast_gate and bsc_key:
            bsc_config = BscConfig(base_url=settings.bsc_api_base_url, api_key=bsc_key)
            if not has_verifiable_claim(text, config=bsc_config):
                return FactCheck(claims=())
        extra_evidence: tuple[EvidenceLink, ...] = ()
        extra_context = ""
        if use_rss_context:
            articles = get_cached_news_articles(datetime.now(UTC))
            matched = select_rss_articles(text, articles, settings)
            if matched:
                extra_evidence, extra_context = format_rss_context(matched)
        return check_with_openai(
            text,
            api_key=openai_key,
            extra_evidence=extra_evidence,
            extra_context=extra_context,
        )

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
    if media_type is None or not (
        media_type.startswith("audio/") or media_type.startswith("video/")
    ):
        raise HTTPException(status_code=415, detail="Expected an audio or video file.")
    content = upload.file.read(MAX_AUDIO_BYTES + 1)
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Media files must be at most 4 MiB.")
    if not content:
        raise HTTPException(status_code=422, detail="The media file is empty.")
    return AudioRecording(content=content, media_type=media_type)


app = FastAPI(title="AinaHack2026")


@app.exception_handler(FactCheckError)
def handle_fact_check_error(_request: Request, error: FactCheckError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.exception_handler(StorageError)
def handle_storage_error(_request: Request, error: StorageError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.get("/v1/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/v1/news")
def get_news() -> NewsResponse:
    return NewsResponse(articles=get_cached_news_articles(datetime.now(UTC)))


@app.get("/v1/fact-checks")
def get_fact_checks(
    config: Annotated[SupabaseConfig, Depends(get_supabase_config)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> FactCheckHistoryResponse:
    checks = fetch_recent_fact_checks(
        limit,
        lambda max_rows: list_fact_checks(config, limit=max_rows),
    )
    return FactCheckHistoryResponse(checks=checks)


@app.post("/v1/fact-checks")
def create_fact_check(
    request: FactCheckRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> FactCheck:
    fact_checker = build_fact_checker(
        settings,
        engine=request.engine,
        fast_gate=request.fast_gate,
        use_rss_context=request.use_rss_context,
    )
    service_role_key = settings.supabase_service_role_key.get_secret_value()
    if settings.supabase_url and service_role_key:
        config = SupabaseConfig(url=settings.supabase_url, service_role_key=service_role_key)
        return check_and_store_facts(
            request.text,
            SourceKind.TEXT,
            fact_checker,
            make_store(config),
        )
    return check_facts(request.text, fact_checker)


@app.post("/v1/fact-checks/audio")
def create_audio_fact_check(
    audio: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
    options: Annotated[AudioCheckOptions, Depends()],
) -> FactCheck:
    recording = read_media(audio)
    transcribe = build_transcriber(
        settings,
        stt=options.stt,
        language_code=options.language_code,
    )
    fact_checker = build_fact_checker(
        settings,
        engine=options.engine,
        fast_gate=options.fast_gate,
        use_rss_context=options.use_rss_context,
    )
    service_role_key = settings.supabase_service_role_key.get_secret_value()
    if settings.supabase_url and service_role_key:
        config = SupabaseConfig(url=settings.supabase_url, service_role_key=service_role_key)
        return check_and_store_audio_facts(
            recording,
            transcribe,
            fact_checker,
            make_store(config),
        )
    return check_audio_facts(recording, transcribe, fact_checker)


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
                engine=request.engine,
                fast_gate=False,
                use_rss_context=request.use_rss_context,
            )
            service_role_key = settings.supabase_service_role_key.get_secret_value()
            if settings.supabase_url and service_role_key:
                config = SupabaseConfig(
                    url=settings.supabase_url,
                    service_role_key=service_role_key,
                )
                fact_check = check_and_store_facts(
                    chosen.text,
                    SourceKind.TEXT,
                    fact_checker,
                    make_store(config),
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


app.frontend("/", directory="frontend/dist")
