from functools import cache

import anthropic
from pydantic import BaseModel, ValidationError

from .domain import AnalyticsDataset, AnalyticsQuery, FactCheckError
from .openai_analytics_planner import (
    REAL_INSTRUCTIONS,
    SYNTHETIC_INSTRUCTIONS,
    PlannedQuery,
    RealPlannedQuery,
    real_to_analytics_query,
    to_analytics_query,
)

TIMEOUT_SECONDS = 30.0
MAX_OUTPUT_TOKENS = 4096


@cache
def claude_client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=1)


def request_plan[Plan: BaseModel](
    question: str, instructions: str, plan_model: type[Plan], *, model: str, api_key: str
) -> Plan:
    try:
        response = claude_client(api_key).beta.messages.parse(
            model=model,
            max_tokens=MAX_OUTPUT_TOKENS,
            system=instructions,
            messages=[{"role": "user", "content": question}],
            output_format=plan_model,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.APIStatusError as error:
        raise FactCheckError(f"Claude analytics planning failed ({error.status_code}).") from error
    except anthropic.APIConnectionError as error:
        raise FactCheckError("Claude analytics planning could not connect.") from error
    except ValidationError as error:
        raise FactCheckError("Claude returned an invalid analytics query plan.") from error
    if response.stop_reason != "refusal" and response.parsed_output is not None:
        return response.parsed_output
    raise FactCheckError(f"Claude did not return a query plan ({response.stop_reason}).")


def plan_analytics_query_with_claude(
    question: str, dataset: AnalyticsDataset, *, model: str, api_key: str
) -> AnalyticsQuery:
    if dataset == AnalyticsDataset.REAL:
        return real_to_analytics_query(
            request_plan(
                question, REAL_INSTRUCTIONS, RealPlannedQuery, model=model, api_key=api_key
            )
        )
    return to_analytics_query(
        request_plan(question, SYNTHETIC_INSTRUCTIONS, PlannedQuery, model=model, api_key=api_key)
    )
