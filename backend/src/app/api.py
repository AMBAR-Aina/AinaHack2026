from collections.abc import Callable
from functools import cache, partial
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings

from .application import check_facts
from .domain import FactCheck, FactCheckError
from .openai_fact_checker import check_with_openai


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]


class Settings(BaseSettings):
    openai_api_key: Annotated[SecretStr, Field(min_length=1)]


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


app = FastAPI(title="AinaHack2026")


@app.exception_handler(FactCheckError)
def handle_fact_check_error(_request: Request, error: FactCheckError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.get("/v1/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/v1/fact-checks")
def create_fact_check(
    request: FactCheckRequest,
    fact_checker: Annotated[Callable[[str], FactCheck], Depends(get_fact_checker)],
) -> FactCheck:
    return check_facts(request.text, fact_checker)


app.frontend("/", directory="frontend/dist")
