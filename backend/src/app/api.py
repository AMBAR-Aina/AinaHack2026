from typing import Annotated, Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .application import check_facts
from .domain import FactCheck


class HealthResponse(BaseModel):
    status: Literal["ok"]


class FactCheckRequest(BaseModel):
    text: Annotated[str, Field(pattern=r"\S")]


app = FastAPI(title="AinaHack2026")


@app.get("/v1/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/v1/fact-checks")
def create_fact_check(request: FactCheckRequest) -> FactCheck:
    return check_facts(request.text)


app.frontend("/", directory="frontend/dist")
