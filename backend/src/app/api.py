from collections.abc import Callable
from datetime import datetime
from functools import cache, partial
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
from .db import SupabaseConfig, list_fact_checks, save_fact_check
from .domain import (
    AudioRecording,
    FactCheck,
    FactCheckError,
    SourceKind,
    StorageError,
    StoredFactCheck,
)
from .elevenlabs_transcription import transcribe_with_elevenlabs
from .openai_fact_checker import check_with_openai

MAX_AUDIO_BYTES = 4 * 1024 * 1024


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]


class FactCheckHistoryResponse(BaseModel):
    checks: tuple[StoredFactCheck, ...]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: Annotated[SecretStr, Field(min_length=1)]
    elevenlabs_api_key: SecretStr = SecretStr("")
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")


@cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        raise HTTPException(status_code=503, detail="Fact checking is not configured.") from error


def get_fact_checker(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Callable[[str], FactCheck]:
    return partial(check_with_openai, api_key=settings.openai_api_key.get_secret_value())


def get_transcriber(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Callable[[AudioRecording], str]:
    api_key = settings.elevenlabs_api_key.get_secret_value()
    if not api_key:
        raise HTTPException(status_code=503, detail="Audio transcription is not configured.")
    return partial(transcribe_with_elevenlabs, api_key=api_key)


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


def read_audio(upload: UploadFile) -> AudioRecording:
    media_type = upload.content_type
    if media_type is None or not media_type.startswith("audio/"):
        raise HTTPException(status_code=415, detail="Expected an audio file.")
    content = upload.file.read(MAX_AUDIO_BYTES + 1)
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio files must be at most 4 MiB.")
    if not content:
        raise HTTPException(status_code=422, detail="The audio file is empty.")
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
    fact_checker: Annotated[Callable[[str], FactCheck], Depends(get_fact_checker)],
) -> FactCheck:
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
    transcribe: Annotated[Callable[[AudioRecording], str], Depends(get_transcriber)],
    fact_checker: Annotated[Callable[[str], FactCheck], Depends(get_fact_checker)],
) -> FactCheck:
    recording = read_audio(audio)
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


app.frontend("/", directory="frontend/dist")
