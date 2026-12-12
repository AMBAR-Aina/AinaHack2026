import re
from dataclasses import dataclass
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .domain import (
    CLAIM_EXTRACTION_INSTRUCTIONS,
    AudioRecording,
    ClaimToExplain,
    ClaimTopic,
    EvidenceSnippet,
    Explanation,
    FactCheckError,
    ScreenCandidate,
    SlopAssessment,
    TextTriage,
    Verdict,
    build_explanation_instructions,
    danger_level_from_score,
    format_claim_to_explain,
    format_evidence,
)

DEFAULT_BSC_BASE_URL = "https://hackathon-api.applied-intelligence.bsc.es/v1"
CATDECIDE_MODEL = "catdecide-1"
MINIMUM_VERIFIABLE_PROBABILITY = 0.45
MINIMUM_SCREEN_VERIFIABLE_PROBABILITY = 0.50
SLOP_PROBABILITY_THRESHOLD = 0.65
MAXIMUM_SCREEN_CANDIDATES = 8
MINIMUM_RELEVANCE_SCORE = 0.25
PROBABILITY_PERCENTAGE_DIVISOR = 100.0
TRIAGE_DECISION_COUNT = 3
MAX_DANGER_SCORE = 100

TRANSCRIPTION_TIMEOUT = httpx.Timeout(60.0, connect=5.0)
RERANK_TIMEOUT = httpx.Timeout(30.0, connect=5.0)
COMPLETION_TIMEOUT = httpx.Timeout(60.0, connect=5.0)
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    limits=httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)

DECISION_PATTERN = re.compile(r"→\s*\*\*(.+?)\*\*\s*\(\s*(\d+(?:[.,]\d+)?)\s*%\s*\)")
DANGER_TABLE_ROW_PATTERN = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*(\d+(?:[.,]\d+)?)\s*%\s*\|",
    flags=re.MULTILINE,
)
THINK_BLOCK_PATTERN = re.compile(r"<think>.*?</think>", flags=re.DOTALL)
FENCED_JSON_PATTERN = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL)

VERIFIABLE_GATE_QUESTION = (
    "Pregunta: Aquest text fa alguna afirmació sobre el món real que es pugui verificar "
    "o desmentir amb dades o fonts (encara que sigui falsa o exagerada), en lloc de ser "
    "només conversa casual, humor o opinió personal?\n"
    "Opcions: Sí; No"
)
CLAIM_TOPIC_QUESTION = (
    "Pregunta: De quin àmbit temàtic és l'afirmació principal?\n"
    "Opcions: Salut i medicina; Nutrició i benestar; Política i institucions; Economia; "
    "Ciència i clima; Immigració i demografia; Societat i seguretat; Tecnologia; "
    "Esport i cultura; Cap"
)
CLAIM_DANGER_QUESTION = (
    "Pregunta: Quin nivell de perill o dany potencial té si algú s'ho creu i actua en "
    "conseqüència (especialment dany físic, mèdic o pànic públic)?\n"
    "Nivells: nul, baix, moderat, alt, crític"
)

TOPIC_LABEL_KEYWORDS: tuple[tuple[tuple[str, ...], ClaimTopic], ...] = (
    (("salut",), ClaimTopic.HEALTH),
    (("nutrici",), ClaimTopic.NUTRITION),
    (("polít", "polit"), ClaimTopic.POLITICS),
    (("econom",), ClaimTopic.ECONOMY),
    (("cièn", "cien", "clima"), ClaimTopic.CLIMATE),
    (("immigr", "demograf"), ClaimTopic.IMMIGRATION),
    (("societat",), ClaimTopic.SOCIETY),
    (("tecnolog",), ClaimTopic.TECHNOLOGY),
    (("esport",), ClaimTopic.SPORTS),
)
DANGER_TABLE_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("nul", 0),
    ("baix", 25),
    ("moderat", 50),
    ("alt", 75),
    ("crític", 100),
    ("critic", 100),
)
DANGER_FALLBACK_SCORES: tuple[tuple[str, int], ...] = (
    ("nul", 0),
    ("baix", 25),
    ("moderat", 50),
    ("alt", 75),
    ("crític", 95),
    ("critic", 95),
)

CLAIM_EXTRACTOR_SYSTEM_PROMPT = (
    f"{CLAIM_EXTRACTION_INSTRUCTIONS}"
    "Every claim MUST be an exact verbatim substring copied directly from the input text.\n"
    'Respond with ONLY a valid JSON object and no other text: {"claims": ["exact quote"]}.'
)


@dataclass(frozen=True)
class BscConfig:
    base_url: str
    api_key: str


@dataclass(frozen=True)
class RankedIndex:
    index: int
    relevance_score: float


@dataclass(frozen=True)
class DecisionResult:
    label: str
    probability: float


class TranscriptionResponse(BaseModel):
    text: str


class RerankResultItem(BaseModel):
    index: int
    relevance_score: float


class RerankResponse(BaseModel):
    results: tuple[RerankResultItem, ...]


class RequestMessage(BaseModel):
    role: Literal["system", "user"]
    content: str


class ChatTemplateOptions(BaseModel):
    enable_thinking: bool


class ChatCompletionRequest(BaseModel):
    model: str
    messages: tuple[RequestMessage, ...]
    temperature: float | None = None
    chat_template_kwargs: ChatTemplateOptions | None = None


class ResponseMessage(BaseModel):
    content: str


class ChatChoice(BaseModel):
    message: ResponseMessage


class ChatCompletionResponse(BaseModel):
    choices: Annotated[tuple[ChatChoice, ...], Field(min_length=1)]


class ExtractedClaims(BaseModel):
    claims: tuple[str, ...]


class ClaimExplanation(BaseModel):
    reason: Annotated[str, Field(min_length=1)]
    suggested_rewrite: str


def endpoint_url(config: BscConfig, path: str) -> str:
    return f"{config.base_url.rstrip('/')}/{path.lstrip('/')}"


def auth_headers(config: BscConfig) -> dict[str, str]:
    return {"Authorization": f"Bearer {config.api_key}"}


def normalize_inline(value: str) -> str:
    return " ".join(value.split())


def post_chat_completion(request: ChatCompletionRequest, *, config: BscConfig) -> str:
    headers = {**auth_headers(config), "Content-Type": "application/json"}
    try:
        response = HTTP_CLIENT.post(
            endpoint_url(config, "chat/completions"),
            headers=headers,
            content=request.model_dump_json(exclude_none=True),
            timeout=COMPLETION_TIMEOUT,
        )
        response.raise_for_status()
        parsed = ChatCompletionResponse.model_validate_json(response.content)
        return parsed.choices[0].message.content
    except httpx.HTTPError as error:
        raise FactCheckError(f"BSC chat completion request failed for {request.model}.") from error
    except ValidationError as error:
        raise FactCheckError(
            f"BSC returned an invalid chat completion response for {request.model}."
        ) from error


def parse_all_decisions(content: str) -> tuple[DecisionResult, ...]:
    results: list[DecisionResult] = []
    for match in DECISION_PATTERN.finditer(content):
        label = match.group(1).strip()
        probability = float(match.group(2).replace(",", ".")) / PROBABILITY_PERCENTAGE_DIVISOR
        if not label or not 0.0 <= probability <= 1.0:
            raise FactCheckError(
                f"Expected non-empty label and probability in [0, 1], received {label!r} ({probability})."
            )
        results.append(DecisionResult(label=label, probability=probability))
    if not results:
        raise FactCheckError(
            f"Expected catdecide-1 decision line ('→ **label** (pct %)'), received: {content!r}"
        )
    return tuple(results)


def parse_decision(content: str) -> DecisionResult:
    return parse_all_decisions(content)[0]


def ask_catdecide_many(
    prompt: str, *, config: BscConfig, model: str = CATDECIDE_MODEL
) -> tuple[DecisionResult, ...]:
    request = ChatCompletionRequest(
        model=model,
        messages=(RequestMessage(role="user", content=prompt),),
    )
    content = post_chat_completion(request, config=config)
    return parse_all_decisions(content)


def ask_catdecide(prompt: str, *, config: BscConfig, model: str) -> DecisionResult:
    return ask_catdecide_many(prompt, config=config, model=model)[0]


def yes_probability(decision: DecisionResult) -> float:
    normalized = decision.label.casefold()
    if normalized.startswith(("sí", "si", "yes")):
        return decision.probability
    return max(0.0, min(1.0, 1.0 - decision.probability))


def choose_key_moment_and_slop(
    candidates: tuple[ScreenCandidate, ...],
    *,
    detect_slop: bool,
    config: BscConfig,
) -> tuple[str, float, tuple[SlopAssessment, ...]]:
    limited = candidates[:MAXIMUM_SCREEN_CANDIDATES]
    if not limited:
        return "", 0.0, ()
    lines = []
    for index, item in enumerate(limited, start=1):
        pct = round(item.visibility * 100)
        audio_tag = ", àudio actiu" if item.has_audio else ""
        snippet = " ".join(item.text.split())[:350]
        lines.append(f"[{index}] ({pct}% pantalla{audio_tag}): {snippet}")
    options_text = "; ".join([*(str(i) for i in range(1, len(limited) + 1)), "Cap"])
    questions = [
        (
            "Pregunta: Algun dels continguts visibles conté una afirmació factual verificable "
            "(notícies, dades, ciència, política o salut) que valgui la pena comprovar?"
        ),
        (
            "Pregunta: Quin contingut és el moment clau més rellevant i verificable per "
            "fact-checkejar ara (prioritzant afirmacions factuals, visibilitat i àudio actiu)?\n"
            f"Opcions: {options_text}"
        ),
    ]
    if detect_slop:
        for index in range(1, len(limited) + 1):
            questions.append(
                f"Pregunta: El contingut [{index}] sembla contingut brossa generat per IA "
                "(AI slop, llistes genèriques o clickbait automàtic)?"
            )
    prompt = "Text: " + " | ".join(lines) + "\n" + "\n".join(questions)
    decisions = ask_catdecide_many(prompt, config=config)
    expected_count = 2 + (len(limited) if detect_slop else 0)
    if len(decisions) < expected_count:
        raise FactCheckError(
            f"Expected {expected_count} catdecide-1 answers, received {len(decisions)}."
        )
    has_claim = yes_probability(decisions[0]) >= MINIMUM_SCREEN_VERIFIABLE_PROBABILITY
    choice = decisions[1]
    selected_id = ""
    if has_claim and choice.label.isdigit():
        chosen_index = int(choice.label) - 1
        if 0 <= chosen_index < len(limited):
            selected_id = limited[chosen_index].id
    slop_assessments: list[SlopAssessment] = []
    if detect_slop:
        for item, slop_decision in zip(limited, decisions[2 : 2 + len(limited)], strict=True):
            slop_prob = round(yes_probability(slop_decision), 3)
            slop_assessments.append(
                SlopAssessment(
                    candidate_id=item.id,
                    is_slop=slop_prob >= SLOP_PROBABILITY_THRESHOLD,
                    probability=slop_prob,
                )
            )
    return selected_id, round(choice.probability, 3), tuple(slop_assessments)


def verdict_from_label(label: str) -> Verdict:
    normalized = label.casefold()
    if normalized.startswith("vermell"):
        return Verdict.RED
    if normalized.startswith("groc"):
        return Verdict.AMBER
    if normalized.startswith("verd"):
        return Verdict.GREEN
    raise FactCheckError(
        f"Expected catdecide-1 verdict label (Vermell, Groc, or Verd), received {label!r}."
    )


def extract_json_object(raw_content: str) -> str:
    cleaned = THINK_BLOCK_PATTERN.sub("", raw_content).strip()
    fenced_match = FENCED_JSON_PATTERN.search(cleaned)
    if fenced_match is not None:
        return fenced_match.group(1)
    start_index = cleaned.find("{")
    end_index = cleaned.rfind("}")
    if start_index == -1 or end_index < start_index:
        raise FactCheckError(
            f"Expected JSON object in BSC model response, received: {raw_content!r}"
        )
    return cleaned[start_index : end_index + 1]


def transcribe_with_bsc(
    audio: AudioRecording,
    *,
    config: BscConfig,
    model: str = "whisper-large-v3-ca",
) -> str:
    try:
        response = HTTP_CLIENT.post(
            endpoint_url(config, "audio/transcriptions"),
            headers=auth_headers(config),
            data={"model": model},
            files={"file": ("recording", audio.content, audio.media_type)},
            timeout=TRANSCRIPTION_TIMEOUT,
        )
        response.raise_for_status()
        return TranscriptionResponse.model_validate_json(response.content).text
    except httpx.HTTPError as error:
        raise FactCheckError("The BSC transcription request failed.") from error
    except ValidationError as error:
        raise FactCheckError("BSC returned an invalid transcription response.") from error


def rerank_texts(
    query: str,
    documents: tuple[str, ...],
    *,
    config: BscConfig,
    model: str,
    top_n: int,
) -> tuple[RankedIndex, ...]:
    if documents and top_n > 0:
        try:
            response = HTTP_CLIENT.post(
                endpoint_url(config, "rerank"),
                headers=auth_headers(config),
                json={
                    "model": model,
                    "query": query,
                    "documents": list(documents),
                    "top_n": min(top_n, len(documents)),
                },
                timeout=RERANK_TIMEOUT,
            )
            response.raise_for_status()
            parsed = RerankResponse.model_validate_json(response.content)
        except httpx.HTTPError as error:
            raise FactCheckError("The BSC rerank request failed.") from error
        except ValidationError as error:
            raise FactCheckError("BSC returned an invalid rerank response.") from error

        document_count = len(documents)
        if any(item.index < 0 or item.index >= document_count for item in parsed.results):
            raise FactCheckError(
                f"Expected rerank indices in [0, {document_count}), received out-of-range index."
            )
        return tuple(
            RankedIndex(index=item.index, relevance_score=item.relevance_score)
            for item in parsed.results
        )
    return ()


def topic_from_label(label: str) -> ClaimTopic:
    normalized = label.casefold()
    for keywords, topic in TOPIC_LABEL_KEYWORDS:
        if any(keyword in normalized for keyword in keywords):
            return topic
    return ClaimTopic.OTHER


def match_danger_weight(label: str, weights: tuple[tuple[str, int], ...]) -> int | None:
    normalized = label.strip().strip("*").strip().casefold()
    if normalized and not normalized.startswith(("opció", "opcio", "nivell")):
        for key, weight in weights:
            if normalized == key or normalized.startswith(key):
                return weight
    return None


def parse_danger_score(block: str, fallback_label: str) -> int:
    weighted_rows: list[tuple[int, float]] = []
    for match in DANGER_TABLE_ROW_PATTERN.finditer(block):
        weight = match_danger_weight(match.group(1), DANGER_TABLE_WEIGHTS)
        if weight is not None:
            probability = float(match.group(2).replace(",", ".")) / PROBABILITY_PERCENTAGE_DIVISOR
            weighted_rows.append((weight, probability))
    total_probability = sum(probability for _weight, probability in weighted_rows)
    if total_probability > 0.0:
        weighted_sum = sum(weight * probability for weight, probability in weighted_rows)
        return max(0, min(MAX_DANGER_SCORE, round(weighted_sum / total_probability)))
    fallback_weight = match_danger_weight(fallback_label, DANGER_FALLBACK_SCORES)
    return fallback_weight if fallback_weight is not None else 0


def triage_text_with_catdecide(text: str, *, config: BscConfig, model: str) -> TextTriage:
    if text.strip():
        prompt = (
            f"Text: {normalize_inline(text)}\n"
            f"{VERIFIABLE_GATE_QUESTION}\n"
            f"{CLAIM_TOPIC_QUESTION}\n"
            f"{CLAIM_DANGER_QUESTION}"
        )
        request = ChatCompletionRequest(
            model=model,
            messages=(RequestMessage(role="user", content=prompt),),
        )
        content = post_chat_completion(request, config=config)
        matches = tuple(DECISION_PATTERN.finditer(content))
        decisions = parse_all_decisions(content)
        if len(decisions) < TRIAGE_DECISION_COUNT:
            raise FactCheckError(
                f"Expected {TRIAGE_DECISION_COUNT} catdecide-1 triage answers, received {len(decisions)}."
            )
        if yes_probability(decisions[0]) >= MINIMUM_VERIFIABLE_PROBABILITY:
            danger_block = content[matches[2].start() :]
            danger_score = parse_danger_score(danger_block, decisions[2].label)
            return TextTriage(
                is_verifiable=True,
                topic=topic_from_label(decisions[1].label),
                danger_level=danger_level_from_score(danger_score),
                danger_score=danger_score,
            )
    return TextTriage(is_verifiable=False)


def judge_claim_with_catdecide(
    claim_text: str,
    evidence: tuple[EvidenceSnippet, ...],
    *,
    config: BscConfig,
    model: str,
) -> Verdict:
    prompt = (
        f"Text: Afirmació: {normalize_inline(claim_text)} | "
        f"Evidència: {normalize_inline(format_evidence(evidence))}\n"
        "Pregunta: Segons l'evidència proporcionada, aquesta afirmació és falsa, "
        "dubtosa o sense evidència clara, o certa?\n"
        "Nivells: Vermell (fals); Groc (dubtós o sense evidència clara); Verd (cert)"
    )
    return verdict_from_label(ask_catdecide(prompt, config=config, model=model).label)


def extract_claims(text: str, *, config: BscConfig, model: str) -> tuple[str, ...]:
    request = ChatCompletionRequest(
        model=model,
        messages=(
            RequestMessage(role="system", content=CLAIM_EXTRACTOR_SYSTEM_PROMPT),
            RequestMessage(role="user", content=text),
        ),
        temperature=0.0,
        chat_template_kwargs=ChatTemplateOptions(enable_thinking=False),
    )
    raw_content = post_chat_completion(request, config=config)
    json_payload = extract_json_object(raw_content)
    try:
        parsed = ExtractedClaims.model_validate_json(json_payload)
    except ValidationError as error:
        raise FactCheckError(
            f"BSC claim extractor returned invalid JSON: {raw_content!r}"
        ) from error
    return tuple(dict.fromkeys(claim for claim in parsed.claims if claim.strip() and claim in text))


def select_evidence_with_rerank(
    claim_text: str,
    candidates: tuple[EvidenceSnippet, ...],
    *,
    config: BscConfig,
    model: str,
    limit: int,
) -> tuple[EvidenceSnippet, ...]:
    documents = tuple(f"{snippet.title}. {snippet.summary}" for snippet in candidates)
    ranked = rerank_texts(claim_text, documents, config=config, model=model, top_n=limit)
    ordered = sorted(ranked, key=lambda entry: entry.relevance_score, reverse=True)
    return tuple(
        candidates[entry.index]
        for entry in ordered
        if entry.relevance_score >= MINIMUM_RELEVANCE_SCORE
    )[:limit]


def explain_claim(
    item: ClaimToExplain,
    *,
    config: BscConfig,
    model: str,
    response_language: Literal["match", "ca"],
) -> Explanation:
    request = ChatCompletionRequest(
        model=model,
        messages=(
            RequestMessage(
                role="system",
                content=build_explanation_instructions(response_language=response_language),
            ),
            RequestMessage(role="user", content=format_claim_to_explain(item)),
        ),
        temperature=0.0,
        chat_template_kwargs=ChatTemplateOptions(enable_thinking=False),
    )
    raw_content = post_chat_completion(request, config=config)
    json_payload = extract_json_object(raw_content)
    try:
        parsed = ClaimExplanation.model_validate_json(json_payload)
    except ValidationError as error:
        raise FactCheckError(f"BSC reason model returned invalid JSON: {raw_content!r}") from error
    reason = normalize_inline(parsed.reason)
    if not reason:
        raise FactCheckError("BSC reason model returned an empty reason.")
    if item.verdict == Verdict.RED:
        suggested_rewrite = normalize_inline(parsed.suggested_rewrite)
        if not suggested_rewrite:
            raise FactCheckError("BSC reason model returned an empty rewrite for a red verdict.")
        return Explanation(reason=reason, suggested_rewrite=suggested_rewrite)
    return Explanation(reason=reason, suggested_rewrite="")
