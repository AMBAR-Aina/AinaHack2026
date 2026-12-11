from collections.abc import Callable

from .domain import AudioRecording, FactCheck, FactCheckError


def check_facts(text: str, fact_checker: Callable[[str], FactCheck]) -> FactCheck:
    result = fact_checker(text)
    if any(claim.text not in text for claim in result.claims):
        raise FactCheckError("The fact checker returned a claim not quoted from the input.")
    return result


def check_audio_facts(
    audio: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    fact_checker: Callable[[str], FactCheck],
) -> FactCheck:
    text = transcribe(audio)
    return check_facts(text, fact_checker) if text.strip() else FactCheck(claims=())
