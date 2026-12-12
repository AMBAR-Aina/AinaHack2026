import logging
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

from .domain import (
    DASHBOARD_QUERIES,
    AnalyticsAnswer,
    AnalyticsPanel,
    AnalyticsQuery,
    AnalyticsResult,
    AudioRecording,
    Claim,
    EmptyQuestionError,
    FactCheck,
    FactCheckError,
    SourceKind,
    StoredFactCheck,
    chart_kind,
)

LOGGER = logging.getLogger(__name__)

type FactCheckStore = Callable[[str, SourceKind, FactCheck, datetime], StoredFactCheck]
type AnalyticsRunner = Callable[[AnalyticsQuery, datetime], AnalyticsResult]


def run_with_failover[InputT, OutputT](
    providers: tuple[tuple[str, Callable[[InputT], OutputT]], ...],
    payload: InputT,
    *,
    stage: str,
) -> OutputT:
    if not providers:
        raise FactCheckError(f"No providers configured for {stage}.")
    last_error: FactCheckError | None = None
    for index, (provider_name, handler) in enumerate(providers):
        try:
            return handler(payload)
        except FactCheckError as error:
            last_error = error
            if index + 1 < len(providers):
                LOGGER.warning(
                    "%s provider %s failed, failing over to %s: %s",
                    stage,
                    provider_name,
                    providers[index + 1][0],
                    error,
                )
    if last_error is not None:
        raise last_error
    raise FactCheckError(f"All providers failed for {stage}.")


SMART_PUNCTUATION_MAP: dict[str, str] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u0060": "'",
    "\u00b4": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u201f": '"',
    "\u00ab": '"',
    "\u00bb": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2026": "...",
    "\u00a0": " ",
}
SURROUNDING_QUOTE_CHARS = "\"'\u00ab\u00bb\u201c\u201d\u2018\u2019"


def fold_with_index_map(text: str, *, alnum_only: bool) -> tuple[str, tuple[int, ...]]:
    folded_chars: list[str] = []
    index_map: list[int] = []
    previous_was_space = True
    for original_index, raw_char in enumerate(text):
        mapped = SMART_PUNCTUATION_MAP.get(raw_char, raw_char)
        decomposed = unicodedata.normalize("NFKD", mapped)
        for piece in decomposed:
            if not unicodedata.combining(piece):
                for lowered in piece.casefold():
                    if alnum_only:
                        if lowered.isalnum():
                            folded_chars.append(lowered)
                            index_map.append(original_index)
                    elif lowered.isspace():
                        if not previous_was_space:
                            folded_chars.append(" ")
                            index_map.append(original_index)
                            previous_was_space = True
                    else:
                        folded_chars.append(lowered)
                        index_map.append(original_index)
                        previous_was_space = False
    while folded_chars and folded_chars[-1] == " ":
        folded_chars.pop()
        index_map.pop()
    return "".join(folded_chars), tuple(index_map)


def find_boundary_aligned_span(
    source_text: str,
    folded_source: str,
    index_map: tuple[int, ...],
    folded_claim: str,
) -> str | None:
    if folded_claim:
        check_start = folded_claim[0].isalnum()
        check_end = folded_claim[-1].isalnum()
        search_from = 0
        while True:
            position = folded_source.find(folded_claim, search_from)
            if position == -1:
                break
            original_start = index_map[position]
            original_end = index_map[position + len(folded_claim) - 1] + 1
            starts_ok = (
                not check_start
                or original_start == 0
                or not source_text[original_start - 1].isalnum()
            )
            ends_ok = (
                not check_end
                or original_end == len(source_text)
                or not source_text[original_end].isalnum()
            )
            if starts_ok and ends_ok:
                candidate = source_text[original_start:original_end].strip()
                if candidate and candidate in source_text:
                    return candidate
            search_from = position + 1
    return None


def find_exact_boundary_span(source_text: str, candidate_text: str) -> str | None:
    if candidate_text:
        check_start = candidate_text[0].isalnum()
        check_end = candidate_text[-1].isalnum()
        search_from = 0
        while True:
            position = source_text.find(candidate_text, search_from)
            if position == -1:
                break
            end_position = position + len(candidate_text)
            starts_ok = not check_start or position == 0 or not source_text[position - 1].isalnum()
            ends_ok = (
                not check_end
                or end_position == len(source_text)
                or not source_text[end_position].isalnum()
            )
            if starts_ok and ends_ok:
                return candidate_text
            search_from = position + 1
    return None


def align_claim_quote(source_text: str, claim_text: str) -> str | None:
    stripped_claim = claim_text.strip()
    if stripped_claim:
        exact_match = find_exact_boundary_span(source_text, stripped_claim)
        if exact_match is not None:
            return exact_match
        unquoted_claim = stripped_claim.strip(SURROUNDING_QUOTE_CHARS).strip()
        unquoted_match = find_exact_boundary_span(source_text, unquoted_claim)
        if unquoted_match is not None:
            return unquoted_match
        folded_source, folded_map = fold_with_index_map(source_text, alnum_only=False)
        folded_claim, _claim_map = fold_with_index_map(stripped_claim, alnum_only=False)
        folded_match = find_boundary_aligned_span(
            source_text,
            folded_source,
            folded_map,
            folded_claim,
        )
        if folded_match is not None:
            return folded_match
        alnum_source, alnum_map = fold_with_index_map(source_text, alnum_only=True)
        alnum_claim, _alnum_claim_map = fold_with_index_map(stripped_claim, alnum_only=True)
        return find_boundary_aligned_span(
            source_text,
            alnum_source,
            alnum_map,
            alnum_claim,
        )
    return None


def check_facts(text: str, fact_checker: Callable[[str], FactCheck]) -> FactCheck:
    result = fact_checker(text)
    aligned_claims: list[Claim] = []
    for claim in result.claims:
        aligned_text = align_claim_quote(text, claim.text)
        if aligned_text is None:
            raise FactCheckError("The fact checker returned a claim not quoted from the input.")
        if aligned_text == claim.text:
            aligned_claims.append(claim)
        else:
            aligned_claims.append(replace(claim, text=aligned_text))
    return replace(result, claims=tuple(aligned_claims))


def check_and_store_facts(
    text: str,
    source_kind: SourceKind,
    fact_checker: Callable[[str], FactCheck],
    store: FactCheckStore,
) -> FactCheck:
    now = datetime.now(UTC)
    result = check_facts(text, fact_checker)
    store(text, source_kind, result, now)
    return result


def check_and_store_audio_facts(
    audio: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    fact_checker: Callable[[str], FactCheck],
    store: FactCheckStore,
) -> FactCheck:
    text = transcribe(audio)
    return (
        check_and_store_facts(text, SourceKind.AUDIO, fact_checker, store)
        if text.strip()
        else FactCheck(claims=())
    )


def fetch_recent_fact_checks(
    limit: int,
    load: Callable[[int], tuple[StoredFactCheck, ...]],
) -> tuple[StoredFactCheck, ...]:
    return load(limit)


def build_analytics_panel(
    query: AnalyticsQuery, run: AnalyticsRunner, now: datetime
) -> AnalyticsPanel:
    result = run(query, now)
    return AnalyticsPanel(
        query=query, chart=chart_kind(query), sql=result.sql, points=result.points
    )


def build_analytics_dashboard(run: AnalyticsRunner) -> tuple[AnalyticsPanel, ...]:
    now = datetime.now(UTC)
    with ThreadPoolExecutor(max_workers=len(DASHBOARD_QUERIES)) as executor:
        return tuple(
            executor.map(
                lambda query: build_analytics_panel(query, run, now),
                DASHBOARD_QUERIES,
            )
        )


def answer_analytics_question(
    question: str,
    plan: Callable[[str], AnalyticsQuery],
    run: AnalyticsRunner,
) -> AnalyticsAnswer:
    now = datetime.now(UTC)
    return AnalyticsAnswer(
        question=question,
        panel=build_analytics_panel(plan(question), run, now),
    )


def answer_spoken_analytics_question(
    audio: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    plan: Callable[[str], AnalyticsQuery],
    run: AnalyticsRunner,
) -> AnalyticsAnswer:
    question = transcribe(audio).strip()
    if question:
        return answer_analytics_question(question, plan, run)
    raise EmptyQuestionError("No question was heard in the recording.")
