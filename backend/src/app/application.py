from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from .domain import (
    DASHBOARD_QUERIES,
    AnalyticsAnswer,
    AnalyticsPanel,
    AnalyticsQuery,
    AnalyticsResult,
    AudioRecording,
    EmptyQuestionError,
    FactCheck,
    FactCheckError,
    SourceKind,
    StoredFactCheck,
    chart_kind,
)

type FactCheckStore = Callable[[str, SourceKind, FactCheck, datetime], StoredFactCheck]
type AnalyticsRunner = Callable[[AnalyticsQuery, datetime], AnalyticsResult]


def check_facts(text: str, fact_checker: Callable[[str], FactCheck]) -> FactCheck:
    result = fact_checker(text)
    if any(claim.text not in text for claim in result.claims):
        raise FactCheckError("The fact checker returned a claim not quoted from the input.")
    return result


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
