from dataclasses import dataclass
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .domain import (
    ClaimTopic,
    EvidenceSnippet,
    FactCheckError,
    TextTriage,
    Verdict,
    danger_level_from_score,
    format_evidence,
)

DEFAULT_TYPESAFE_BASE_URL = "https://api.typesafe.ai/v1"
MINIMUM_VERIFIABLE_PROBABILITY = 0.45
MINIMUM_RELEVANCE_PROBABILITY = 0.5
MAX_DANGER_SCORE = 100
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=httpx.Timeout(30.0, connect=5.0),
    limits=httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)

TOPIC_CRITERIA: dict[str, str] = {
    ClaimTopic.HEALTH.value: "Health and medicine",
    ClaimTopic.NUTRITION.value: "Nutrition and wellbeing",
    ClaimTopic.POLITICS.value: "Politics and institutions",
    ClaimTopic.ECONOMY.value: "Economy",
    ClaimTopic.CLIMATE.value: "Science and climate",
    ClaimTopic.IMMIGRATION.value: "Immigration and demography",
    ClaimTopic.SOCIETY.value: "Society and security",
    ClaimTopic.TECHNOLOGY.value: "Technology",
    ClaimTopic.SPORTS.value: "Sports and culture",
    ClaimTopic.OTHER.value: "Any other topic",
}
DANGER_CRITERIA = (
    "No harm if someone believes it",
    "Low harm",
    "Moderate harm",
    "High harm, such as physical or medical harm",
    "Critical harm, such as life-threatening advice or public panic",
)
VERDICT_CRITERIA: dict[str, str] = {
    Verdict.RED.value: "The evidence contradicts the claim.",
    Verdict.AMBER.value: "The evidence shows the claim is misleading, exaggerated or unclear.",
    Verdict.GREEN.value: "The evidence supports the claim.",
}


@dataclass(frozen=True)
class JevConfig:
    base_url: str
    api_key: str
    model: str


class NoulQuestion(BaseModel):
    type: Literal["noul"] = "noul"
    instructions: str


class ChoiceQuestion(BaseModel):
    type: Literal["choice"] = "choice"
    instructions: str
    criteria: dict[str, str]


class ScoreQuestion(BaseModel):
    type: Literal["score"] = "score"
    instructions: str
    criteria: tuple[str, ...]


class SystemOneRequest(BaseModel):
    model: str
    state: str
    questions: dict[str, NoulQuestion | ChoiceQuestion | ScoreQuestion]


class NoulAnswer(BaseModel):
    type: Literal["noul"]
    noul: Annotated[float, Field(ge=0.0, le=1.0)]


class ChoiceAnswer(BaseModel):
    type: Literal["choice"]
    choice: str
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]


class ScoreAnswer(BaseModel):
    type: Literal["score"]
    score: Annotated[float, Field(ge=0.0)]


type Answer = Annotated[NoulAnswer | ChoiceAnswer | ScoreAnswer, Field(discriminator="type")]


class SystemOneResponse(BaseModel):
    answers: dict[str, Answer]


def ask_jev(request: SystemOneRequest, *, config: JevConfig) -> dict[str, Answer]:
    try:
        response = HTTP_CLIENT.post(
            f"{config.base_url.rstrip('/')}/systemone",
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            content=request.model_dump_json(),
        )
        response.raise_for_status()
        answers = SystemOneResponse.model_validate_json(response.content).answers
    except httpx.HTTPError as error:
        raise FactCheckError("The TypeSafe Jev request failed.") from error
    except ValidationError as error:
        raise FactCheckError("TypeSafe Jev returned an invalid response.") from error
    missing = request.questions.keys() - answers.keys()
    if missing:
        raise FactCheckError(f"Expected Jev answers for {sorted(missing)}, received none.")
    return answers


def noul_answer(answers: dict[str, Answer], name: str) -> float:
    answer = answers[name]
    if isinstance(answer, NoulAnswer):
        return answer.noul
    raise FactCheckError(f"Expected a noul answer for {name}, received {answer.type}.")


def choice_answer(answers: dict[str, Answer], name: str) -> ChoiceAnswer:
    answer = answers[name]
    if isinstance(answer, ChoiceAnswer):
        return answer
    raise FactCheckError(f"Expected a choice answer for {name}, received {answer.type}.")


def score_answer(answers: dict[str, Answer], name: str) -> float:
    answer = answers[name]
    if isinstance(answer, ScoreAnswer):
        return answer.score
    raise FactCheckError(f"Expected a score answer for {name}, received {answer.type}.")


def triage_text_with_jev(text: str, *, config: JevConfig) -> TextTriage:
    answers = ask_jev(
        SystemOneRequest(
            model=config.model,
            state=text,
            questions={
                "verifiable": NoulQuestion(
                    instructions=(
                        "Does this text make a claim about the real world that data or sources "
                        "can verify or refute (even if false or exaggerated), rather than casual "
                        "chatter, humour or personal opinion?"
                    )
                ),
                "topic": ChoiceQuestion(
                    instructions="What is the topic of the main claim?",
                    criteria=TOPIC_CRITERIA,
                ),
                "danger": ScoreQuestion(
                    instructions=(
                        "How much harm could it cause if someone believes it and acts on it?"
                    ),
                    criteria=DANGER_CRITERIA,
                ),
            },
        ),
        config=config,
    )
    if noul_answer(answers, "verifiable") >= MINIMUM_VERIFIABLE_PROBABILITY:
        highest_level = len(DANGER_CRITERIA) - 1
        danger_score = round(score_answer(answers, "danger") / highest_level * MAX_DANGER_SCORE)
        return TextTriage(
            is_verifiable=True,
            topic=ClaimTopic(choice_answer(answers, "topic").choice),
            danger_level=danger_level_from_score(danger_score),
            danger_score=danger_score,
        )
    return TextTriage(is_verifiable=False)


def select_evidence_with_jev(
    claim_text: str,
    candidates: tuple[EvidenceSnippet, ...],
    *,
    config: JevConfig,
    limit: int,
) -> tuple[EvidenceSnippet, ...]:
    if candidates:
        answers = ask_jev(
            SystemOneRequest(
                model=config.model,
                state=f"Claim: {claim_text}",
                questions={
                    f"source_{index}": NoulQuestion(
                        instructions=(
                            "Is this source relevant evidence to verify or refute the claim? "
                            f"Source: [{snippet.title}] {snippet.summary}"
                        )
                    )
                    for index, snippet in enumerate(candidates)
                },
            ),
            config=config,
        )
        scored = sorted(
            (
                (probability, -index, snippet)
                for index, snippet in enumerate(candidates)
                if (probability := noul_answer(answers, f"source_{index}"))
                >= MINIMUM_RELEVANCE_PROBABILITY
            ),
            reverse=True,
        )
        return tuple(snippet for _probability, _index, snippet in scored[:limit])
    return ()


def judge_claim_with_jev(
    claim_text: str,
    evidence: tuple[EvidenceSnippet, ...],
    *,
    config: JevConfig,
) -> Verdict:
    answers = ask_jev(
        SystemOneRequest(
            model=config.model,
            state=f"Claim: {claim_text}\nEvidence: {format_evidence(evidence)}",
            questions={
                "verdict": ChoiceQuestion(
                    instructions="Given only the evidence, is the claim false, unclear or true?",
                    criteria=VERDICT_CRITERIA,
                ),
            },
        ),
        config=config,
    )
    return Verdict(choice_answer(answers, "verdict").choice)
