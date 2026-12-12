from concurrent.futures import ThreadPoolExecutor

import httpx
from pydantic import BaseModel, HttpUrl, ValidationError

from .domain import ClaimTopic, EvidenceSnippet, FactCheckError, trusted_search_domains

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
REQUEST_TIMEOUT_SECONDS = 8.0
CONNECT_TIMEOUT_SECONDS = 3.0
RESULTS_PER_CLAIM = 5
HTTP_CLIENT = httpx.Client(
    timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
)


class TavilyResult(BaseModel):
    title: str
    url: HttpUrl
    content: str


class TavilySearchResponse(BaseModel):
    results: tuple[TavilyResult, ...]


def search_claim(
    claim_text: str, topic: ClaimTopic, *, api_key: str
) -> tuple[EvidenceSnippet, ...]:
    try:
        response = HTTP_CLIENT.post(
            TAVILY_SEARCH_URL,
            json={
                "query": claim_text,
                "search_depth": "basic",
                "max_results": RESULTS_PER_CLAIM,
                "include_domains": list(trusted_search_domains(topic)),
            },
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        parsed = TavilySearchResponse.model_validate_json(response.content)
    except httpx.HTTPError as error:
        raise FactCheckError("The Tavily search request failed.") from error
    except ValidationError as error:
        raise FactCheckError("Tavily returned an invalid search response.") from error
    return tuple(
        EvidenceSnippet(title=result.title, url=str(result.url), summary=result.content)
        for result in parsed.results
    )


def search_trusted_sources(
    claims: tuple[str, ...], topic: ClaimTopic, *, api_key: str
) -> tuple[tuple[EvidenceSnippet, ...], ...]:
    with ThreadPoolExecutor(max_workers=max(1, len(claims))) as executor:
        return tuple(
            executor.map(lambda claim: search_claim(claim, topic, api_key=api_key), claims)
        )
