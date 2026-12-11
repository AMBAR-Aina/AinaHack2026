from collections.abc import Callable
from datetime import UTC, datetime

from .domain import AudioRecording, FactCheck, FactCheckError, SourceKind, StoredFactCheck

type FactCheckStore = Callable[[str, SourceKind, FactCheck, datetime], StoredFactCheck]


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


def check_audio_facts(
    audio: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    fact_checker: Callable[[str], FactCheck],
) -> FactCheck:
    text = transcribe(audio)
    return check_facts(text, fact_checker) if text.strip() else FactCheck(claims=())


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
