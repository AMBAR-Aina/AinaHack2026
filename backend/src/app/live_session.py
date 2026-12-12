import array
import asyncio
import io
import logging
import re
import struct
import sys
import unicodedata
import wave
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from .domain import (
    AudioRecording,
    Claim,
    ClaimTopic,
    FactCheck,
    FactCheckError,
    HiddenDisplay,
    ListeningDisplay,
    LiveBinaryFrame,
    LiveDisplay,
    LiveFrameKind,
    LiveHello,
    LiveMode,
    LivePlatform,
    LiveProtocolError,
    LiveScreenKind,
    ScreenClassification,
    SourceKind,
    StorageError,
    Verdict,
    VerdictDisplay,
    links_to_json,
)

LOGGER = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"[a-z0-9]{3,}")
HANDLE_SEGMENT_PATTERN = re.compile(r"(@[A-Za-z0-9_.-]{1,64})\s*:")
MIN_FUZZY_SHARED_TOKENS = 2
CLAIM_SEGMENT_OVERLAP_THRESHOLD = 0.50
COMMON_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "not",
        "but",
        "you",
        "your",
        "que",
        "los",
        "las",
        "una",
        "uno",
        "por",
        "para",
        "con",
        "del",
        "sobre",
        "como",
        "mas",
        "pero",
        "son",
        "esta",
        "este",
        "esto",
        "per",
        "amb",
        "els",
        "les",
        "uns",
        "unes",
        "com",
        "mes",
        "aixo",
        "aquest",
        "aquesta",
    }
)
BINARY_HEADER_FORMAT = ">BQ"
BINARY_HEADER_BYTES = 9
MAX_AUDIO_CHUNK_BYTES = 512 * 1024
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024
PCM_SAMPLE_RATE_HZ = 16000
PCM_BYTES_PER_SECOND = PCM_SAMPLE_RATE_HZ * 2
SILENCE_PEAK_THRESHOLD = 200
SILENCE_MEAN_ABS_THRESHOLD = 40
SILENCE_SAMPLE_STRIDE = 8
CHECKABLE_SCREEN_KINDS = frozenset(
    {
        LiveScreenKind.REEL,
        LiveScreenKind.STORY,
        LiveScreenKind.FEED,
    }
)
AUDIO_REQUIRED_SCREEN_KINDS = frozenset(
    {
        LiveScreenKind.REEL,
        LiveScreenKind.STORY,
    }
)

NO_CLAIM_DISPLAY = VerdictDisplay(
    verdict=Verdict.GREEN,
    claim="Cap afirmació a verificar",
    reason="No hem sentit cap afirmació que es pugui comprovar.",
)


@dataclass(frozen=True)
class LiveTimings:
    speech_seconds: float = 5.0
    verdict_seconds: float = 4.0
    check_cap_seconds: float = 15.0


class CheckMessage(BaseModel, extra="forbid"):
    type: Literal["check"]


def parse_check(raw_text: str) -> None:
    try:
        CheckMessage.model_validate_json(raw_text)
    except ValidationError as error:
        raise LiveProtocolError('Expected {"type": "check"} after hello.') from error


class HelloMessage(BaseModel, extra="forbid"):
    type: Literal["hello"]
    protocol: Literal[1]
    platform: LivePlatform
    access_token: Annotated[str, Field(min_length=1)] | None = None
    include_triage: bool = True
    mode: LiveMode = LiveMode.TAP


def parse_hello(raw_text: str) -> LiveHello:
    try:
        hello = HelloMessage.model_validate_json(raw_text)
    except ValidationError as error:
        raise LiveProtocolError("Expected hello message with protocol 1 and platform.") from error
    return LiveHello(
        platform=hello.platform,
        access_token=hello.access_token,
        include_triage=hello.include_triage,
        mode=hello.mode,
    )


def parse_binary_frame(raw_bytes: bytes) -> LiveBinaryFrame:
    if len(raw_bytes) <= BINARY_HEADER_BYTES:
        raise LiveProtocolError("Binary frame must include 9-byte header and non-empty payload.")
    raw_kind, captured_at_ms = struct.unpack(
        BINARY_HEADER_FORMAT,
        raw_bytes[:BINARY_HEADER_BYTES],
    )
    try:
        kind = LiveFrameKind(raw_kind)
    except ValueError as error:
        raise LiveProtocolError(f"Unknown binary frame kind: 0x{raw_kind:02x}.") from error
    payload = raw_bytes[BINARY_HEADER_BYTES:]
    max_bytes = MAX_AUDIO_CHUNK_BYTES if kind == LiveFrameKind.AUDIO else MAX_SCREENSHOT_BYTES
    if len(payload) > max_bytes:
        raise LiveProtocolError(f"Payload exceeds maximum allowed size ({max_bytes} bytes).")
    return LiveBinaryFrame(kind=kind, captured_at_ms=captured_at_ms, payload=payload)


def pcm16_to_wav(pcm_bytes: bytes, *, sample_rate_hz: int = PCM_SAMPLE_RATE_HZ) -> AudioRecording:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate_hz)
        wav_file.writeframes(pcm_bytes)
    return AudioRecording(content=buffer.getvalue(), media_type="audio/wav")


def is_audible_pcm(pcm_chunk: bytes) -> bool:
    sample_count = len(pcm_chunk) // 2
    if sample_count > 0:
        samples = array.array("h")
        samples.frombytes(pcm_chunk[: sample_count * 2])
        if sys.byteorder == "big":
            samples.byteswap()
        peak = max(abs(min(samples)), abs(max(samples)))
        if peak >= SILENCE_PEAK_THRESHOLD:
            sampled = samples[::SILENCE_SAMPLE_STRIDE]
            mean_abs = sum(abs(value) for value in sampled) / len(sampled)
            return mean_abs >= SILENCE_MEAN_ABS_THRESHOLD
    return False


def is_checkable_screen_kind(screen_kind: LiveScreenKind) -> bool:
    return screen_kind in CHECKABLE_SCREEN_KINDS


def requires_audio_for_screen_kind(screen_kind: LiveScreenKind) -> bool:
    return screen_kind in AUDIO_REQUIRED_SCREEN_KINDS


def fold_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalized_tokens(text: str) -> set[str]:
    return set(TOKEN_PATTERN.findall(fold_ascii(text))) - COMMON_STOPWORDS


def extract_identity_handle(reel_identity: str) -> str:
    for part in reel_identity.strip().split(":"):
        cleaned = part.strip()
        if cleaned.startswith("@") and len(cleaned) > 1:
            return cleaned
    return ""


def token_set_overlap(first_tokens: set[str], second_tokens: set[str]) -> float:
    if first_tokens and second_tokens:
        smaller = min(len(first_tokens), len(second_tokens))
        return len(first_tokens & second_tokens) / smaller
    return 0.0


def resolve_surface_noun(
    screen_kind: LiveScreenKind,
    source_app: str,
    reel_identity: str,
) -> str:
    app_folded = source_app.strip().casefold()
    identity_folded = reel_identity.strip().casefold()
    if "coment" in app_folded or "comment" in app_folded:
        return "Comentari"
    if screen_kind == LiveScreenKind.FEED and (
        "twitter" in app_folded or app_folded.startswith("x") or identity_folded.startswith("x:")
    ):
        return "Tuit"
    if screen_kind in {LiveScreenKind.REEL, LiveScreenKind.STORY}:
        return "Vídeo"
    return "Post"


def extract_handle_for_claim(visible_text: str, claim: str) -> str:
    cleaned_claim = " ".join(claim.split())
    if visible_text and cleaned_claim:
        matches = list(HANDLE_SEGMENT_PATTERN.finditer(visible_text))
        if matches:
            folded_claim = " ".join(fold_ascii(cleaned_claim).split())
            claim_tokens = normalized_tokens(cleaned_claim)
            best_handle = ""
            best_score = 0.0
            for index, match in enumerate(matches):
                handle = match.group(1)
                body_start = match.end()
                body_end = (
                    matches[index + 1].start() if index + 1 < len(matches) else len(visible_text)
                )
                segment_body = visible_text[body_start:body_end]
                folded_segment = " ".join(fold_ascii(segment_body).split())
                if folded_claim and folded_claim in folded_segment:
                    return handle
                segment_tokens = normalized_tokens(segment_body)
                shared = len(claim_tokens & segment_tokens)
                overlap = token_set_overlap(claim_tokens, segment_tokens)
                min_shared = (
                    1 if len(claim_tokens) <= MIN_FUZZY_SHARED_TOKENS else MIN_FUZZY_SHARED_TOKENS
                )
                if (
                    shared >= min_shared
                    and overlap >= CLAIM_SEGMENT_OVERLAP_THRESHOLD
                    and overlap > best_score
                ):
                    best_score = overlap
                    best_handle = handle
            return best_handle
    return ""


def build_target_label(
    *,
    screen_kind: LiveScreenKind,
    source_app: str,
    reel_identity: str,
    visible_text: str = "",
    claim: str = "",
) -> str:
    cleaned_app = source_app.strip()
    cleaned_identity = reel_identity.strip()
    if is_checkable_screen_kind(screen_kind) or cleaned_app or cleaned_identity:
        noun = resolve_surface_noun(screen_kind, cleaned_app, cleaned_identity)
        target = (
            extract_handle_for_claim(visible_text, claim)
            or extract_identity_handle(cleaned_identity)
            or cleaned_app
        )
        if target and target.casefold() != noun.casefold():
            return f"{noun} · {target}"
        return noun
    return ""


@dataclass(frozen=True)
class LiveDisplayMeta:
    source_app: str = ""
    screen_kind: LiveScreenKind = LiveScreenKind.OTHER
    detected_text: str = ""
    reel_identity: str = ""
    target_label: str = ""


DEFAULT_LIVE_DISPLAY_META = LiveDisplayMeta()


def display_to_payload(
    display: LiveDisplay,
    *,
    platform: LivePlatform = LivePlatform.IOS,
    meta: LiveDisplayMeta = DEFAULT_LIVE_DISPLAY_META,
    include_triage: bool = True,
) -> dict[str, str | int | list[dict[str, str]]]:
    payload: dict[str, str | int | list[dict[str, str]]]
    if isinstance(display, VerdictDisplay):
        payload = {
            "type": "display",
            "state": display.state,
            "verdict": display.verdict.value,
            "claim": display.claim,
            "reason": display.reason,
            "sources": links_to_json(display.sources),
        }
        if include_triage and display.topic != ClaimTopic.NONE:
            payload["topic"] = display.topic.value
            payload["danger_level"] = display.danger_level.value
            payload["danger_score"] = display.danger_score
    else:
        payload = {"type": "display", "state": display.state}
    if isinstance(display, (VerdictDisplay, ListeningDisplay)):
        claim_text = display.claim if isinstance(display, VerdictDisplay) else ""
        target_label = meta.target_label or build_target_label(
            screen_kind=meta.screen_kind,
            source_app=meta.source_app,
            reel_identity=meta.reel_identity,
            visible_text=meta.detected_text,
            claim=claim_text,
        )
        if target_label:
            payload["target_label"] = target_label
        if meta.source_app:
            payload["source_app"] = meta.source_app
        if meta.screen_kind != LiveScreenKind.OTHER:
            payload["screen_kind"] = meta.screen_kind.value
    if platform == LivePlatform.WEB:
        payload["source_app"] = meta.source_app
        payload["screen_kind"] = meta.screen_kind.value
        payload["detected_text"] = meta.detected_text
    return payload


VERDICT_SEVERITY: dict[Verdict, int] = {
    Verdict.RED: 3,
    Verdict.AMBER: 2,
    Verdict.GREEN: 1,
}


def pick_verdict_display(fact_check: FactCheck) -> VerdictDisplay:
    primary: Claim = max(
        fact_check.claims,
        key=lambda item: VERDICT_SEVERITY[item.verdict],
    )
    return VerdictDisplay(
        verdict=primary.verdict,
        claim=primary.catalan_text,
        reason=primary.reason,
        topic=fact_check.topic,
        danger_level=fact_check.danger_level,
        danger_score=fact_check.danger_score,
        sources=primary.sources,
    )


@dataclass(frozen=True)
class LiveSessionServices:
    classify_screen: Callable[[bytes], ScreenClassification]
    transcribe_audio: Callable[[AudioRecording], str]
    check_text: Callable[[str, SourceKind], FactCheck]
    send_display: Callable[[LiveDisplay, LiveDisplayMeta], Awaitable[None]]
    fingerprint_screen: Callable[[bytes], int]
    has_screen_changed: Callable[[int, int], bool]


def meta_from_classification(classification: ScreenClassification) -> LiveDisplayMeta:
    return LiveDisplayMeta(
        source_app=classification.source_app,
        screen_kind=classification.screen_kind,
        detected_text=classification.visible_text,
        reel_identity=classification.reel_identity,
    )


UNREAD_SCREEN = ScreenClassification(
    screen_kind=LiveScreenKind.OTHER, reel_identity="", visible_text=""
)


def is_same_reel(checked: ScreenClassification, seen: ScreenClassification) -> bool:
    return bool(seen.author_handle) and (checked.source_app, checked.author_handle) == (
        seen.source_app,
        seen.author_handle,
    )


@dataclass
class LiveSession:
    platform: LivePlatform
    services: LiveSessionServices
    mode: LiveMode
    timings: LiveTimings = LiveTimings()
    display: LiveDisplay = field(default_factory=HiddenDisplay)
    meta: LiveDisplayMeta = DEFAULT_LIVE_DISPLAY_META
    screenshot: bytes = b""
    speech_pcm: bytearray = field(default_factory=bytearray)
    screenshot_ready: asyncio.Event = field(default_factory=asyncio.Event)
    speech_ready: asyncio.Event = field(default_factory=asyncio.Event)
    check_task: asyncio.Task[None] | None = None
    last_fingerprint: int | None = None
    next_reel_screenshot: bytes = b""
    checked_reel: ScreenClassification = UNREAD_SCREEN

    async def show(self, display: LiveDisplay) -> None:
        self.display = display
        await self.services.send_display(display, self.meta)

    async def send_keepalive(self) -> None:
        await self.services.send_display(self.display, self.meta)

    async def handle_check(self) -> None:
        if isinstance(self.display, HiddenDisplay) and not self.is_checking:
            self.next_reel_screenshot = b""
            self.clear_check()
            self.meta = DEFAULT_LIVE_DISPLAY_META
            await self.show(ListeningDisplay())
            classification = asyncio.create_task(self.classify_when_ready())
            self.check_task = asyncio.create_task(self.run_check(classification))

    @property
    def is_checking(self) -> bool:
        return self.check_task is not None and not self.check_task.done()

    def clear_check(self) -> None:
        self.speech_pcm.clear()
        self.screenshot = b""
        self.screenshot_ready.clear()
        self.speech_ready.clear()

    async def classify_when_ready(self) -> ScreenClassification:
        await self.screenshot_ready.wait()
        return await asyncio.to_thread(self.services.classify_screen, self.screenshot)

    async def handle_frame(self, frame: LiveBinaryFrame) -> None:
        if self.mode == LiveMode.AUTO and frame.kind == LiveFrameKind.SCREENSHOT:
            self.track_reel(frame.payload)
        if isinstance(self.display, ListeningDisplay):
            if frame.kind == LiveFrameKind.SCREENSHOT:
                if not self.screenshot:
                    self.screenshot = frame.payload
                    self.screenshot_ready.set()
            elif is_audible_pcm(frame.payload):
                self.gather_speech(frame.payload)
        elif (
            isinstance(self.display, HiddenDisplay)
            and not self.is_checking
            and self.next_reel_screenshot
            and frame.kind == LiveFrameKind.AUDIO
            and is_audible_pcm(frame.payload)
        ):
            self.gather_speech(frame.payload)
            if self.speech_ready.is_set():
                self.screenshot = self.next_reel_screenshot
                self.next_reel_screenshot = b""
                self.check_task = asyncio.create_task(self.run_auto_check())

    def gather_speech(self, pcm_chunk: bytes) -> None:
        self.speech_pcm.extend(pcm_chunk)
        if len(self.speech_pcm) >= self.timings.speech_seconds * PCM_BYTES_PER_SECOND:
            self.speech_ready.set()

    def track_reel(self, jpeg_bytes: bytes) -> None:
        fingerprint = self.services.fingerprint_screen(jpeg_bytes)
        if (
            self.last_fingerprint is None
            or self.services.has_screen_changed(self.last_fingerprint, fingerprint)
            or self.next_reel_screenshot
        ):
            self.next_reel_screenshot = jpeg_bytes
        self.last_fingerprint = fingerprint

    async def run_auto_check(self) -> None:
        classification = asyncio.create_task(
            asyncio.to_thread(self.services.classify_screen, self.screenshot)
        )
        try:
            is_new_reel = not is_same_reel(self.checked_reel, await classification)
        except FactCheckError as error:
            LOGGER.warning("live_check outcome=error error=%s", error)
            is_new_reel = False
        if is_new_reel:
            self.meta = DEFAULT_LIVE_DISPLAY_META
            await self.show(ListeningDisplay())
            await self.run_check(classification)
        else:
            self.clear_check()

    async def run_check(self, classification: asyncio.Task[ScreenClassification]) -> None:
        try:
            display = await asyncio.wait_for(
                self.find_verdict(classification), timeout=self.timings.check_cap_seconds
            )
        except TimeoutError:
            LOGGER.info("live_check outcome=cap")
            display = NO_CLAIM_DISPLAY
        except (FactCheckError, StorageError) as error:
            LOGGER.warning("live_check outcome=error error=%s", error)
            display = NO_CLAIM_DISPLAY
        await self.show(display)
        await asyncio.sleep(self.timings.verdict_seconds)
        self.clear_check()
        await self.show(HiddenDisplay())

    async def find_verdict(
        self, classification_task: asyncio.Task[ScreenClassification]
    ) -> VerdictDisplay:
        classification = await classification_task
        self.checked_reel = classification
        self.meta = meta_from_classification(classification)
        parts = [classification.visible_text]
        source_kind = SourceKind.TEXT
        if classification.screen_kind != LiveScreenKind.FEED:
            await self.speech_ready.wait()
            recording = pcm16_to_wav(bytes(self.speech_pcm))
            parts.append(await asyncio.to_thread(self.services.transcribe_audio, recording))
            source_kind = SourceKind.AUDIO
        text = "\n".join(part.strip() for part in parts if part.strip())
        display = NO_CLAIM_DISPLAY
        if text:
            fact_check = await asyncio.to_thread(self.services.check_text, text, source_kind)
            if fact_check.claims:
                display = pick_verdict_display(fact_check)
        LOGGER.info(
            "live_check outcome=%s screen_kind=%s",
            display.verdict.value,
            classification.screen_kind.value,
        )
        return display

    async def close(self) -> None:
        if self.check_task is not None:
            self.check_task.cancel()
            await asyncio.gather(self.check_task, return_exceptions=True)
        self.speech_pcm.clear()
        self.screenshot = b""
