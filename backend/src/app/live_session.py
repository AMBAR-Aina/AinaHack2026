import array
import asyncio
import io
import logging
import math
import re
import struct
import sys
import time
import unicodedata
import wave
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, Field, ValidationError

from .audio_fingerprint import FRAMES_PER_SECOND, fingerprint_pcm16, lowest_bit_error_rate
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
    LivePlatform,
    LiveProtocolError,
    LiveScreenKind,
    ReelObservation,
    ScreenClassification,
    SharedVerdict,
    SourceKind,
    StorageError,
    Verdict,
    VerdictDisplay,
    links_to_json,
)
from .screen_classifier import has_screen_changed, screen_fingerprint

LOGGER = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"[a-z0-9]{3,}")
HANDLE_SEGMENT_PATTERN = re.compile(r"(@[A-Za-z0-9_.-]{1,64})\s*:")
SAME_CONTENT_OVERLAP_THRESHOLD = 0.40
FEED_SAME_TEXT_OVERLAP_THRESHOLD = 0.80
FEED_VIEWPORT_STABILITY_OVERLAP = 0.25
SWITCH_CONFIRMATION_FRAMES = 2
MIN_HANDLE_PREFIX_CHARS = 4
CLAIM_SEGMENT_OVERLAP_THRESHOLD = 0.50
MIN_FUZZY_SHARED_TOKENS = 2
SIGNIFICANT_TEXT_GROWTH_CHARS = 80
MAX_CONSECUTIVE_CLASSIFIER_ERRORS = 3
MAX_CONCURRENT_CLASSIFICATIONS = 1
SCREEN_RECLASSIFY_INTERVAL_SECONDS = 10.0
PLATFORM_TOKENS = frozenset(
    {
        "tiktok",
        "instagram",
        "reels",
        "reel",
        "shorts",
        "youtube",
        "twitter",
        "feed",
        "video",
        "clip",
    }
)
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
PRE_ROLL_AUDIO_BYTES = PCM_BYTES_PER_SECOND * 4
FIRST_AUDIO_CHECK_BYTES = PCM_BYTES_PER_SECOND * 3
ROLLING_AUDIO_INCREMENT_BYTES = PCM_BYTES_PER_SECOND * 2
MIN_PHRASE_CHECK_BYTES = PCM_BYTES_PER_SECOND
AUDIO_BUFFER_MAX_BYTES = PCM_BYTES_PER_SECOND * 24
MAX_REEL_AUDIO_WINDOWS = 8
SILENCE_PEAK_THRESHOLD = 200
SILENCE_MEAN_ABS_THRESHOLD = 40
SILENCE_SAMPLE_STRIDE = 8
MIN_VISIBLE_TEXT_CHARS = 25
MIN_STREAMED_TRANSCRIPT_CHARS = 20
MAX_FINGERPRINT_AUDIO_BYTES = PCM_BYTES_PER_SECOND * 16
MIN_FINGERPRINT_FRAMES = round(FRAMES_PER_SECOND * 2.5)
MIN_FINGERPRINT_OVERLAP_SHARE = 0.75
CAPTION_OVERLAP_THRESHOLD = 0.60
MAX_BIT_ERROR_RATE_WITH_CAPTION = 0.30
MAX_BIT_ERROR_RATE_WITHOUT_CAPTION = 0.25
CONFIRMING_CHECK_COUNT = 2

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

VERDICT_SEVERITY: dict[Verdict, int] = {
    Verdict.RED: 3,
    Verdict.AMBER: 2,
    Verdict.GREEN: 1,
}


class HelloMessage(BaseModel, extra="forbid"):
    type: Literal["hello"]
    protocol: Literal[1]
    platform: LivePlatform
    access_token: Annotated[str, Field(min_length=1)] | None = None
    include_triage: bool = True


def parse_hello(raw_text: str) -> LiveHello:
    try:
        hello = HelloMessage.model_validate_json(raw_text)
    except ValidationError as error:
        raise LiveProtocolError("Expected hello message with protocol 1 and platform.") from error
    return LiveHello(
        platform=hello.platform,
        access_token=hello.access_token,
        include_triage=hello.include_triage,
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


def identity_tokens(reel_identity: str) -> set[str]:
    body = reel_identity.split(":", 1)[1] if ":" in reel_identity else reel_identity
    return normalized_tokens(body) - PLATFORM_TOKENS


def extract_identity_handle(reel_identity: str) -> str:
    for part in reel_identity.strip().split(":"):
        cleaned = part.strip()
        if cleaned.startswith("@") and len(cleaned) > 1:
            return cleaned
    return ""


def extract_identity_topic_tokens(reel_identity: str) -> set[str]:
    parts = [part.strip() for part in reel_identity.strip().lower().split(":") if part.strip()]
    handle_index = next(
        (index for index, part in enumerate(parts) if part.startswith("@")),
        -1,
    )
    if handle_index >= 0:
        topic_text = " ".join(parts[handle_index + 1 :])
        return normalized_tokens(topic_text) - PLATFORM_TOKENS
    if len(parts) > 1:
        return normalized_tokens(" ".join(parts[1:])) - PLATFORM_TOKENS
    return identity_tokens(reel_identity)


def token_set_overlap(first_tokens: set[str], second_tokens: set[str]) -> float:
    if first_tokens and second_tokens:
        smaller = min(len(first_tokens), len(second_tokens))
        return len(first_tokens & second_tokens) / smaller
    return 0.0


def has_identity_overlap(first_id: str, second_id: str) -> bool:
    if first_id and first_id == second_id:
        return True
    first_handle = extract_identity_handle(first_id).lower()
    second_handle = extract_identity_handle(second_id).lower()
    if first_handle and second_handle and not are_handles_compatible(first_handle, second_handle):
        return False
    first_tokens = extract_identity_topic_tokens(first_id)
    second_tokens = extract_identity_topic_tokens(second_id)
    shared_count = len(first_tokens & second_tokens)
    overlap = token_set_overlap(first_tokens, second_tokens)
    if shared_count >= MIN_FUZZY_SHARED_TOKENS and overlap >= SAME_CONTENT_OVERLAP_THRESHOLD:
        return True
    return shared_count == 1 and len(first_tokens) == 1 and len(second_tokens) == 1


def identity_handle_tokens(*reel_identities: str) -> frozenset[str]:
    return frozenset(
        token
        for reel_identity in reel_identities
        for token in normalized_tokens(extract_identity_handle(reel_identity))
    )


def has_text_overlap(
    first_text: str,
    second_text: str,
    *,
    threshold: float,
    ignored_tokens: frozenset[str] = frozenset(),
) -> bool:
    first_tokens = normalized_tokens(first_text) - ignored_tokens
    second_tokens = normalized_tokens(second_text) - ignored_tokens
    shared_count = len(first_tokens & second_tokens)
    overlap = token_set_overlap(first_tokens, second_tokens)
    return shared_count >= MIN_FUZZY_SHARED_TOKENS and overlap >= threshold


def are_handles_compatible(first_handle: str, second_handle: str) -> bool:
    first_clean = first_handle.strip().lower().rstrip(".")
    second_clean = second_handle.strip().lower().rstrip(".")
    if first_clean and second_clean:
        if first_clean == second_clean:
            return True
        shorter, longer = sorted((first_clean, second_clean), key=len)
        return len(shorter) >= MIN_HANDLE_PREFIX_CHARS and longer.startswith(shorter)
    return False


def is_same_feed_identity(previous_id: str, new_id: str) -> bool:
    result = False
    if previous_id and new_id:
        if previous_id == new_id:
            result = True
        else:
            previous_handle = extract_identity_handle(previous_id).lower()
            new_handle = extract_identity_handle(new_id).lower()
            previous_topic = extract_identity_topic_tokens(previous_id)
            new_topic = extract_identity_topic_tokens(new_id)
            if previous_handle or new_handle:
                if are_handles_compatible(previous_handle, new_handle):
                    result = (
                        bool(previous_topic & new_topic) if (previous_topic and new_topic) else True
                    )
            elif previous_topic and new_topic:
                shared = len(previous_topic & new_topic)
                overlap = token_set_overlap(previous_topic, new_topic)
                result = (
                    shared >= MIN_FUZZY_SHARED_TOKENS and overlap >= SAME_CONTENT_OVERLAP_THRESHOLD
                ) or (shared == 1 and len(previous_topic) == 1 and len(new_topic) == 1)
    return result


def is_same_content(
    previous_id: str,
    previous_text: str,
    new_id: str,
    new_text: str,
    *,
    screen_kind: LiveScreenKind = LiveScreenKind.REEL,
) -> bool:
    if previous_id and new_id:
        if screen_kind == LiveScreenKind.FEED:
            if is_same_feed_identity(previous_id, new_id):
                return True
            if has_text_overlap(
                previous_text,
                new_text,
                threshold=FEED_SAME_TEXT_OVERLAP_THRESHOLD,
            ):
                return True
            previous_handle = extract_identity_handle(previous_id).lower()
            new_handle = extract_identity_handle(new_id).lower()
            if (
                previous_handle
                and new_handle
                and not are_handles_compatible(previous_handle, new_handle)
            ):
                return False
            return False
        return has_identity_overlap(previous_id, new_id) or has_text_overlap(
            previous_text,
            new_text,
            threshold=SAME_CONTENT_OVERLAP_THRESHOLD,
            ignored_tokens=identity_handle_tokens(previous_id, new_id),
        )
    return False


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
class CachedVerdictRecord:
    reel_identity: str
    display: VerdictDisplay
    visible_text: str = ""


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


def has_meaningful_caption(caption: str) -> bool:
    return len(normalized_tokens(caption)) >= MIN_FUZZY_SHARED_TOKENS


def is_same_reel(stored: ReelObservation, seen: ReelObservation) -> bool:
    shorter_frames = min(len(stored.audio_fingerprint), len(seen.audio_fingerprint))
    if stored.author_handle == seen.author_handle and shorter_frames >= MIN_FINGERPRINT_FRAMES:
        has_captions = has_meaningful_caption(stored.caption) and has_meaningful_caption(
            seen.caption
        )
        if not has_captions or has_text_overlap(
            stored.caption, seen.caption, threshold=CAPTION_OVERLAP_THRESHOLD
        ):
            max_bit_error_rate = (
                MAX_BIT_ERROR_RATE_WITH_CAPTION
                if has_captions
                else MAX_BIT_ERROR_RATE_WITHOUT_CAPTION
            )
            return (
                lowest_bit_error_rate(
                    seen.audio_fingerprint,
                    stored.audio_fingerprint,
                    min_overlap_frames=round(shorter_frames * MIN_FINGERPRINT_OVERLAP_SHARE),
                )
                <= max_bit_error_rate
            )
    return False


def find_same_reel(
    candidates: tuple[SharedVerdict, ...],
    seen: ReelObservation,
) -> SharedVerdict | None:
    return next((candidate for candidate in candidates if is_same_reel(candidate.reel, seen)), None)


@dataclass(frozen=True)
class SharedVerdictStore:
    find: Callable[[str], tuple[SharedVerdict, ...]]
    insert: Callable[[ReelObservation, VerdictDisplay], None]
    update: Callable[[SharedVerdict], None]


NO_SHARED_VERDICTS = SharedVerdictStore(
    find=lambda _author_handle: (),
    insert=lambda _reel, _display: None,
    update=lambda _shared: None,
)


@dataclass(frozen=True)
class ReelSighting:
    author_handle: str
    caption: str
    pcm_bytes: bytes

    def observe(self) -> ReelObservation:
        return ReelObservation(
            author_handle=self.author_handle,
            caption=self.caption,
            audio_fingerprint=fingerprint_pcm16(self.pcm_bytes),
        )


def find_confirmed_shared_verdict(
    store: SharedVerdictStore,
    sighting: ReelSighting,
) -> SharedVerdict | None:
    seen = sighting.observe()
    confirmed = tuple(
        candidate
        for candidate in store.find(seen.author_handle)
        if candidate.agreeing_checks >= CONFIRMING_CHECK_COUNT
    )
    return find_same_reel(confirmed, seen)


def share_reel_verdict(
    store: SharedVerdictStore,
    sighting: ReelSighting,
    display: VerdictDisplay,
) -> None:
    seen = sighting.observe()
    if len(seen.audio_fingerprint) >= MIN_FINGERPRINT_FRAMES:
        same = find_same_reel(store.find(seen.author_handle), seen)
        if same is None:
            store.insert(seen, display)
        elif same.display.verdict == display.verdict:
            store.update(replace(same, agreeing_checks=same.agreeing_checks + 1))
        else:
            store.update(SharedVerdict(id=same.id, reel=seen, display=display, agreeing_checks=1))


def pick_verdict_display(fact_check: FactCheck) -> VerdictDisplay:
    primary: Claim = max(
        fact_check.claims,
        key=lambda item: VERDICT_SEVERITY[item.verdict],
    )
    return VerdictDisplay(
        verdict=primary.verdict,
        claim=primary.text,
        reason=primary.reason,
        topic=fact_check.topic,
        danger_level=fact_check.danger_level,
        danger_score=fact_check.danger_score,
        sources=primary.sources,
    )


def elapsed_milliseconds(started_at: float) -> int:
    return max(0, round((time.monotonic() - started_at) * 1000))


@dataclass(frozen=True)
class LiveCheckRequest:
    reel_id: str
    screen_kind: LiveScreenKind
    visible_text: str
    pcm_snapshot: bytes
    window_index: int
    classify_ms: int
    transcript: str = ""


@dataclass(frozen=True)
class EvaluationResult:
    outcome: Literal["verdict", "no_claim", "no_speech"]
    display: VerdictDisplay | None
    stt_ms: int
    verify_ms: int


@dataclass(frozen=True)
class LiveStageTimings:
    classify_ms: int
    stt_ms: int
    verify_ms: int
    total_ms: int


class SpeechStream(Protocol):
    async def send_pcm(self, pcm_chunk: bytes) -> None: ...

    def sentences(self) -> AsyncIterator[str]: ...

    async def close(self) -> None: ...


@dataclass(frozen=True)
class LiveSessionServices:
    classify_screen: Callable[[bytes], ScreenClassification]
    transcribe_audio: Callable[[AudioRecording], str]
    check_text: Callable[[str, SourceKind], FactCheck]
    send_display: Callable[[LiveDisplay, LiveDisplayMeta], Awaitable[None]]
    open_speech_stream: Callable[[], Awaitable[SpeechStream]] | None = None
    shared_verdicts: SharedVerdictStore = NO_SHARED_VERDICTS


@dataclass
class LiveSession:
    platform: LivePlatform
    services: LiveSessionServices
    current_screen_kind: LiveScreenKind = LiveScreenKind.OTHER
    current_source_app: str = ""
    current_reel_id: str = ""
    current_reel_aliases: set[str] = field(default_factory=set)
    current_visible_text: str = ""
    current_author_handle: str = ""
    current_caption: str = ""
    reel_fingerprint_audio: bytearray = field(default_factory=bytearray)
    current_item_has_own_verdict: bool = False
    checked_visible_text: str = ""
    last_jpeg: bytes = b""
    last_dispatched_fingerprint: int = 0
    last_dispatched_at: float = -math.inf
    pending_screenshot: bytes = b""
    pending_screenshot_at: float = 0.0
    screenshot_event: asyncio.Event = field(default_factory=asyncio.Event)
    frame_sequence: int = 0
    last_applied_sequence: int = 0
    last_classify_ms: int = 0
    classify_semaphore: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(MAX_CONCURRENT_CLASSIFICATIONS)
    )
    apply_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    fatal_classifier_error: FactCheckError | None = None
    pre_roll_chunks: deque[tuple[float, bytes]] = field(default_factory=deque)
    pre_roll_total_bytes: int = 0
    pcm_buffer: bytearray = field(default_factory=bytearray)
    audible_bytes_since_last_check: int = 0
    has_ended_phrase: bool = False
    reel_audio_window_count: int = 0
    cumulative_transcript_segments: list[str] = field(default_factory=list)
    unchecked_sentences: list[str] = field(default_factory=list)
    speech_queue: asyncio.Queue[bytes] = field(default_factory=asyncio.Queue)
    speech_stream_task: asyncio.Task[None] | None = None
    reel_exhausted: bool = False
    verdict_cache: dict[str, CachedVerdictRecord] = field(default_factory=dict)
    pending_switch_id: str = ""
    pending_switch_text: str = ""
    pending_switch_received_at: float = 0.0
    pending_switch_frames: int = 0
    in_flight_reel_id: str = ""
    active_check_task: asyncio.Task[None] | None = None
    last_sent_display: LiveDisplay = field(default_factory=HiddenDisplay)
    last_sent_source_app: str = ""
    last_sent_detected_text: str = ""
    consecutive_classifier_errors: int = 0
    background_tasks: set[asyncio.Task[None]] = field(default_factory=set)
    classification_tasks: set[asyncio.Task[None]] = field(default_factory=set)
    shared_write_tasks: set[asyncio.Task[None]] = field(default_factory=set)

    def is_checkable_surface(self, screen_kind: LiveScreenKind) -> bool:
        return is_checkable_screen_kind(screen_kind)

    def current_display_meta(self) -> LiveDisplayMeta:
        return LiveDisplayMeta(
            source_app=self.current_source_app,
            screen_kind=self.current_screen_kind,
            detected_text=self.current_visible_text,
            reel_identity=self.current_reel_id,
        )

    async def emit_display(self, display: LiveDisplay, *, force: bool = False) -> None:
        meta_changed = self.platform == LivePlatform.WEB and (
            self.current_source_app != self.last_sent_source_app
            or self.current_visible_text != self.last_sent_detected_text
        )
        if force or display != self.last_sent_display or meta_changed:
            self.last_sent_display = display
            self.last_sent_source_app = self.current_source_app
            self.last_sent_detected_text = self.current_visible_text
            await self.services.send_display(display, self.current_display_meta())

    async def send_keepalive(self) -> None:
        await self.services.send_display(self.last_sent_display, self.current_display_meta())

    def spawn_task(self, coroutine: Awaitable[None]) -> None:
        task = asyncio.create_task(self.run_safely(coroutine))
        self.background_tasks.add(task)
        task.add_done_callback(self.background_tasks.discard)

    async def run_safely(self, coroutine: Awaitable[None]) -> None:
        try:
            await coroutine
        except (FactCheckError, StorageError) as error:
            LOGGER.warning("Live session check failed: %s", error)

    async def handle_frame(self, frame: LiveBinaryFrame) -> None:
        if frame.kind == LiveFrameKind.SCREENSHOT:
            self.enqueue_screenshot(frame.payload)
        else:
            await self.handle_audio(frame.payload)

    def enqueue_screenshot(self, jpeg_bytes: bytes) -> None:
        self.pending_screenshot = jpeg_bytes
        self.pending_screenshot_at = time.monotonic()
        self.screenshot_event.set()

    async def run_screenshot_worker(self) -> None:
        while True:
            await self.screenshot_event.wait()
            self.screenshot_event.clear()
            if self.fatal_classifier_error is not None:
                raise self.fatal_classifier_error
            jpeg_bytes = self.pending_screenshot
            captured_at = self.pending_screenshot_at
            self.pending_screenshot = b""
            if jpeg_bytes:
                fingerprint = screen_fingerprint(jpeg_bytes)
                if self.should_classify_screen(fingerprint, captured_at):
                    self.dispatch_classification(jpeg_bytes, fingerprint, captured_at)

    def should_classify_screen(self, fingerprint: int, captured_at: float) -> bool:
        seconds_since_dispatch = captured_at - self.last_dispatched_at
        return seconds_since_dispatch >= SCREEN_RECLASSIFY_INTERVAL_SECONDS or has_screen_changed(
            self.last_dispatched_fingerprint, fingerprint
        )

    def dispatch_classification(
        self, jpeg_bytes: bytes, fingerprint: int, captured_at: float
    ) -> None:
        self.last_dispatched_fingerprint = fingerprint
        self.last_dispatched_at = captured_at
        self.frame_sequence += 1
        sequence = self.frame_sequence
        task = asyncio.create_task(self.classify_and_apply_frame(sequence, jpeg_bytes, captured_at))
        self.classification_tasks.add(task)
        task.add_done_callback(self.classification_tasks.discard)

    async def classify_and_apply_frame(
        self,
        sequence: int,
        jpeg_bytes: bytes,
        captured_at: float,
    ) -> None:
        async with self.classify_semaphore:
            if sequence >= self.last_applied_sequence:
                started_at = time.monotonic()
                try:
                    classification = await asyncio.to_thread(
                        self.services.classify_screen,
                        jpeg_bytes,
                    )
                except FactCheckError as error:
                    self.consecutive_classifier_errors += 1
                    LOGGER.warning(
                        "Screen classification failed (%d/%d): %s",
                        self.consecutive_classifier_errors,
                        MAX_CONSECUTIVE_CLASSIFIER_ERRORS,
                        error,
                    )
                    if self.consecutive_classifier_errors >= MAX_CONSECUTIVE_CLASSIFIER_ERRORS:
                        self.fatal_classifier_error = error
                        self.screenshot_event.set()
                else:
                    classify_ms = elapsed_milliseconds(started_at)
                    async with self.apply_lock:
                        if sequence > self.last_applied_sequence:
                            self.last_applied_sequence = sequence
                            self.consecutive_classifier_errors = 0
                            self.last_jpeg = jpeg_bytes
                            self.last_classify_ms = classify_ms
                            LOGGER.info(
                                "live_stage classify_ms=%d screen_kind=%s reel_id=%s",
                                classify_ms,
                                classification.screen_kind.value,
                                classification.reel_identity,
                            )
                            await self.apply_classification(
                                classification,
                                frame_received_at=captured_at,
                            )

    def is_active_item(
        self,
        reel_id: str,
        visible_text: str,
        screen_kind: LiveScreenKind,
    ) -> bool:
        if self.current_reel_id:
            if self.current_reel_id == reel_id or reel_id in self.current_reel_aliases:
                return True
            if self.current_screen_kind == screen_kind:
                return is_same_content(
                    reel_id,
                    visible_text,
                    self.current_reel_id,
                    self.current_visible_text,
                    screen_kind=screen_kind,
                )
        return False

    def is_verdict_final_for_item(self, reel_id: str, screen_kind: LiveScreenKind) -> bool:
        cached = self.verdict_cache.get(reel_id)
        if cached is not None:
            if requires_audio_for_screen_kind(screen_kind):
                return cached.display.verdict != Verdict.GREEN
            return True
        return False

    def find_local_cached_verdict(
        self,
        reel_id: str,
        visible_text: str = "",
        screen_kind: LiveScreenKind = LiveScreenKind.REEL,
    ) -> VerdictDisplay | None:
        record = self.verdict_cache.get(reel_id)
        if record is not None:
            return record.display
        for cached in self.verdict_cache.values():
            if is_same_content(
                cached.reel_identity,
                cached.visible_text,
                reel_id,
                visible_text,
                screen_kind=screen_kind,
            ):
                return cached.display
        return None

    def should_update_visible_text(self, new_text: str) -> bool:
        if new_text:
            if len(new_text) > len(self.current_visible_text):
                return True
            if len(new_text) >= MIN_VISIBLE_TEXT_CHARS:
                return not has_text_overlap(
                    self.current_visible_text,
                    new_text,
                    threshold=SAME_CONTENT_OVERLAP_THRESHOLD,
                )
        return False

    def has_unchecked_visible_text(self) -> bool:
        if (
            self.current_reel_id
            and not requires_audio_for_screen_kind(self.current_screen_kind)
            and self.current_reel_id not in self.verdict_cache
            and len(self.current_visible_text) >= MIN_VISIBLE_TEXT_CHARS
        ):
            if not self.checked_visible_text:
                return True
            if has_text_overlap(
                self.checked_visible_text,
                self.current_visible_text,
                threshold=SAME_CONTENT_OVERLAP_THRESHOLD,
            ):
                return False
            return (
                len(self.current_visible_text)
                >= len(self.checked_visible_text) + SIGNIFICANT_TEXT_GROWTH_CHARS
            )
        return False

    def record_pre_roll_chunk(self, pcm_chunk: bytes, received_at: float) -> None:
        self.pre_roll_chunks.append((received_at, pcm_chunk))
        self.pre_roll_total_bytes += len(pcm_chunk)
        while self.pre_roll_total_bytes > PRE_ROLL_AUDIO_BYTES and self.pre_roll_chunks:
            _chunk_time, dropped = self.pre_roll_chunks.popleft()
            self.pre_roll_total_bytes -= len(dropped)

    def seed_reel_audio_from_pre_roll(
        self,
        *,
        had_previous_item: bool,
        frame_received_at: float,
    ) -> None:
        self.pcm_buffer.clear()
        self.audible_bytes_since_last_check = 0
        self.has_ended_phrase = False
        for chunk_time, chunk in self.pre_roll_chunks:
            include_chunk = not had_previous_item or (
                frame_received_at > 0.0 and chunk_time >= frame_received_at
            )
            if include_chunk and is_audible_pcm(chunk):
                self.pcm_buffer.extend(chunk)
                self.record_fingerprint_audio(chunk)
                self.audible_bytes_since_last_check += len(chunk)
        if len(self.pcm_buffer) > AUDIO_BUFFER_MAX_BYTES:
            del self.pcm_buffer[: len(self.pcm_buffer) - AUDIO_BUFFER_MAX_BYTES]

    def record_fingerprint_audio(self, pcm_chunk: bytes) -> None:
        room = MAX_FINGERPRINT_AUDIO_BYTES - len(self.reel_fingerprint_audio)
        self.reel_fingerprint_audio.extend(pcm_chunk[: max(0, room)])

    def share_current_verdict(self) -> None:
        cached = self.verdict_cache.get(self.current_reel_id)
        if cached is not None and self.current_item_has_own_verdict and self.current_author_handle:
            task = asyncio.create_task(
                self.run_safely(
                    asyncio.to_thread(
                        share_reel_verdict,
                        self.services.shared_verdicts,
                        ReelSighting(
                            author_handle=self.current_author_handle,
                            caption=self.current_caption,
                            pcm_bytes=bytes(self.reel_fingerprint_audio),
                        ),
                        cached.display,
                    )
                )
            )
            self.shared_write_tasks.add(task)
            task.add_done_callback(self.shared_write_tasks.discard)
        self.current_item_has_own_verdict = False
        self.reel_fingerprint_audio.clear()

    def cancel_active_check(self) -> None:
        if self.active_check_task is not None and not self.active_check_task.done():
            self.active_check_task.cancel()
        self.active_check_task = None
        self.in_flight_reel_id = ""

    def clear_pending_switch(self) -> None:
        self.pending_switch_id = ""
        self.pending_switch_text = ""
        self.pending_switch_received_at = 0.0
        self.pending_switch_frames = 0

    def should_defer_switch(
        self,
        classification: ScreenClassification,
        frame_received_at: float,
    ) -> bool:
        is_unsettled_reel = bool(self.current_reel_id) and requires_audio_for_screen_kind(
            classification.screen_kind
        )
        is_unsettled_feed = (
            classification.screen_kind == LiveScreenKind.FEED
            and self.current_screen_kind == LiveScreenKind.FEED
            and self.current_reel_id
            and bool(self.in_flight_reel_id)
            and has_text_overlap(
                self.current_visible_text,
                classification.visible_text,
                threshold=FEED_VIEWPORT_STABILITY_OVERLAP,
            )
        )
        if is_unsettled_reel or is_unsettled_feed:
            if self.pending_switch_id and is_same_content(
                self.pending_switch_id,
                self.pending_switch_text,
                classification.reel_identity,
                classification.visible_text,
                screen_kind=classification.screen_kind,
            ):
                self.pending_switch_frames += 1
            else:
                self.pending_switch_id = classification.reel_identity
                self.pending_switch_text = classification.visible_text
                self.pending_switch_received_at = frame_received_at
                self.pending_switch_frames = 1
            return self.pending_switch_frames < SWITCH_CONFIRMATION_FRAMES
        self.clear_pending_switch()
        return False

    def reset_active_item(self) -> None:
        self.share_current_verdict()
        self.cancel_active_check()
        self.clear_pending_switch()
        self.current_reel_id = ""
        self.current_reel_aliases.clear()
        self.current_visible_text = ""
        self.current_author_handle = ""
        self.current_caption = ""
        self.checked_visible_text = ""
        self.pcm_buffer.clear()
        self.audible_bytes_since_last_check = 0
        self.has_ended_phrase = False
        self.reel_audio_window_count = 0
        self.cumulative_transcript_segments.clear()
        self.stop_speech_stream()
        self.reel_exhausted = False

    async def apply_classification(
        self,
        classification: ScreenClassification,
        *,
        frame_received_at: float = 0.0,
    ) -> None:
        previous_screen_kind = self.current_screen_kind
        self.current_screen_kind = classification.screen_kind
        self.current_source_app = classification.source_app
        if self.is_checkable_surface(classification.screen_kind) and classification.reel_identity:
            same_gating_mode = requires_audio_for_screen_kind(
                previous_screen_kind
            ) == requires_audio_for_screen_kind(classification.screen_kind)
            if same_gating_mode and is_same_content(
                self.current_reel_id,
                self.current_visible_text,
                classification.reel_identity,
                classification.visible_text,
                screen_kind=classification.screen_kind,
            ):
                self.clear_pending_switch()
                self.remember_author(classification)
                await self.handle_same_reel(
                    classification.reel_identity,
                    classification.visible_text,
                )
            elif not self.should_defer_switch(classification, frame_received_at):
                switch_received_at = self.pending_switch_received_at or frame_received_at
                self.clear_pending_switch()
                await self.handle_new_reel(
                    classification.reel_identity,
                    classification.visible_text,
                    frame_received_at=switch_received_at,
                    author_handle=classification.author_handle,
                    caption=classification.caption,
                )
        else:
            self.reset_active_item()
            await self.emit_display(HiddenDisplay())

    def remember_author(self, classification: ScreenClassification) -> None:
        if classification.author_handle and not self.current_author_handle:
            self.current_author_handle = classification.author_handle
        if len(classification.caption) > len(self.current_caption):
            self.current_caption = classification.caption

    async def handle_same_reel(self, observed_reel_id: str, visible_text: str) -> None:
        if observed_reel_id and observed_reel_id != self.current_reel_id:
            self.current_reel_aliases.add(observed_reel_id)
            existing = self.verdict_cache.get(self.current_reel_id)
            if existing is not None:
                self.verdict_cache[observed_reel_id] = CachedVerdictRecord(
                    reel_identity=observed_reel_id,
                    display=existing.display,
                    visible_text=visible_text or existing.visible_text,
                )
        if self.should_update_visible_text(visible_text):
            self.current_visible_text = visible_text
            if self.current_reel_id in self.verdict_cache:
                await self.emit_display(self.last_sent_display)
            else:
                await self.emit_display(self.last_sent_display)
                if self.has_unchecked_visible_text():
                    self.schedule_check(
                        LiveCheckRequest(
                            reel_id=self.current_reel_id,
                            screen_kind=self.current_screen_kind,
                            visible_text=self.current_visible_text,
                            pcm_snapshot=b"",
                            window_index=0,
                            classify_ms=self.last_classify_ms,
                        )
                    )
        elif self.current_reel_id not in self.verdict_cache and self.has_unchecked_visible_text():
            self.schedule_check(
                LiveCheckRequest(
                    reel_id=self.current_reel_id,
                    screen_kind=self.current_screen_kind,
                    visible_text=self.current_visible_text,
                    pcm_snapshot=b"",
                    window_index=0,
                    classify_ms=self.last_classify_ms,
                )
            )

    async def handle_new_reel(
        self,
        reel_id: str,
        visible_text: str,
        *,
        frame_received_at: float = 0.0,
        author_handle: str = "",
        caption: str = "",
    ) -> None:
        had_previous_item = bool(self.current_reel_id)
        LOGGER.info("live_item new reel_id=%s previous=%s", reel_id, self.current_reel_id)
        self.share_current_verdict()
        self.cancel_active_check()
        self.current_author_handle = author_handle
        self.current_caption = caption
        self.current_reel_id = reel_id
        self.current_reel_aliases = {reel_id}
        self.current_visible_text = visible_text
        self.checked_visible_text = ""
        self.reel_audio_window_count = 0
        self.cumulative_transcript_segments.clear()
        self.stop_speech_stream()
        self.reel_exhausted = False
        if requires_audio_for_screen_kind(self.current_screen_kind):
            self.seed_reel_audio_from_pre_roll(
                had_previous_item=had_previous_item,
                frame_received_at=frame_received_at,
            )
        else:
            self.pcm_buffer.clear()
            self.audible_bytes_since_last_check = 0
            self.has_ended_phrase = False
        local_cached = self.find_local_cached_verdict(
            reel_id,
            visible_text,
            self.current_screen_kind,
        )
        if local_cached is not None:
            self.verdict_cache[reel_id] = CachedVerdictRecord(
                reel_identity=reel_id,
                display=local_cached,
                visible_text=visible_text,
            )
            await self.emit_display(local_cached)
        elif requires_audio_for_screen_kind(self.current_screen_kind):
            await self.emit_display(HiddenDisplay())
            if self.services.open_speech_stream is None:
                self.maybe_trigger_audio_window()
            else:
                self.start_speech_stream(self.services.open_speech_stream)
        elif len(self.current_visible_text) >= MIN_VISIBLE_TEXT_CHARS:
            self.schedule_check(
                LiveCheckRequest(
                    reel_id=self.current_reel_id,
                    screen_kind=self.current_screen_kind,
                    visible_text=self.current_visible_text,
                    pcm_snapshot=b"",
                    window_index=0,
                    classify_ms=self.last_classify_ms,
                )
            )
        else:
            await self.emit_display(HiddenDisplay())

    def next_audio_trigger_bytes(self) -> int:
        if self.reel_audio_window_count == 0:
            return FIRST_AUDIO_CHECK_BYTES
        if self.reel_audio_window_count < MAX_REEL_AUDIO_WINDOWS:
            return ROLLING_AUDIO_INCREMENT_BYTES
        return AUDIO_BUFFER_MAX_BYTES

    def is_listening_to_current_item(self) -> bool:
        return (
            requires_audio_for_screen_kind(self.current_screen_kind)
            and bool(self.current_reel_id)
            and not self.is_verdict_final_for_item(self.current_reel_id, self.current_screen_kind)
            and not self.reel_exhausted
        )

    def is_audio_window_ready(self) -> bool:
        unchecked_bytes = self.audible_bytes_since_last_check
        return unchecked_bytes >= self.next_audio_trigger_bytes() or (
            self.has_ended_phrase and unchecked_bytes >= MIN_PHRASE_CHECK_BYTES
        )

    def can_start_speech_check(self) -> bool:
        return (
            self.is_listening_to_current_item() and self.in_flight_reel_id != self.current_reel_id
        )

    def maybe_trigger_speech_check(self) -> bool:
        if self.services.open_speech_stream is None:
            return self.maybe_trigger_audio_window()
        return self.maybe_check_streamed_sentences()

    def maybe_trigger_audio_window(self) -> bool:
        if self.can_start_speech_check() and self.is_audio_window_ready():
            pcm_snapshot = bytes(self.pcm_buffer)
            self.audible_bytes_since_last_check = 0
            self.has_ended_phrase = False
            self.reel_audio_window_count += 1
            self.schedule_check(
                LiveCheckRequest(
                    reel_id=self.current_reel_id,
                    screen_kind=self.current_screen_kind,
                    visible_text=self.current_visible_text,
                    pcm_snapshot=pcm_snapshot,
                    window_index=self.reel_audio_window_count,
                    classify_ms=self.last_classify_ms,
                )
            )
            return True
        return False

    def maybe_check_streamed_sentences(self) -> bool:
        transcript = " ".join(self.unchecked_sentences)
        if (
            self.can_start_speech_check()
            and self.reel_audio_window_count < MAX_REEL_AUDIO_WINDOWS
            and len(transcript) >= MIN_STREAMED_TRANSCRIPT_CHARS
        ):
            self.unchecked_sentences.clear()
            self.reel_audio_window_count += 1
            self.schedule_check(
                LiveCheckRequest(
                    reel_id=self.current_reel_id,
                    screen_kind=self.current_screen_kind,
                    visible_text=self.current_visible_text,
                    pcm_snapshot=b"",
                    window_index=self.reel_audio_window_count,
                    classify_ms=self.last_classify_ms,
                    transcript=transcript,
                )
            )
            return True
        return False

    def start_speech_stream(self, open_stream: Callable[[], Awaitable[SpeechStream]]) -> None:
        self.speech_queue = asyncio.Queue()
        for start in range(0, len(self.pcm_buffer), PCM_BYTES_PER_SECOND):
            self.speech_queue.put_nowait(
                bytes(self.pcm_buffer[start : start + PCM_BYTES_PER_SECOND])
            )
        task = asyncio.create_task(
            self.run_safely(self.stream_speech(open_stream, self.speech_queue))
        )
        self.speech_stream_task = task
        self.background_tasks.add(task)
        task.add_done_callback(self.background_tasks.discard)

    def stop_speech_stream(self) -> None:
        if self.speech_stream_task is not None:
            self.speech_stream_task.cancel()
        self.speech_stream_task = None
        self.unchecked_sentences.clear()

    async def stream_speech(
        self,
        open_stream: Callable[[], Awaitable[SpeechStream]],
        queue: asyncio.Queue[bytes],
    ) -> None:
        stream = await open_stream()
        forward_task = asyncio.create_task(self.forward_speech(stream, queue))
        receive_task = asyncio.create_task(self.receive_sentences(stream))
        try:
            done, _pending = await asyncio.wait(
                {forward_task, receive_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in done:
                task.result()
        finally:
            forward_task.cancel()
            receive_task.cancel()
            await asyncio.wait({forward_task, receive_task})
            await stream.close()

    async def forward_speech(self, stream: SpeechStream, queue: asyncio.Queue[bytes]) -> None:
        while True:
            await stream.send_pcm(await queue.get())

    async def receive_sentences(self, stream: SpeechStream) -> None:
        async for sentence in stream.sentences():
            LOGGER.info("live_stage committed_sentence_chars=%d", len(sentence))
            self.unchecked_sentences.append(sentence)
            self.maybe_check_streamed_sentences()

    async def handle_audio(self, pcm_chunk: bytes) -> None:
        now = time.monotonic()
        self.record_pre_roll_chunk(pcm_chunk, now)
        if self.services.open_speech_stream is not None:
            if self.is_listening_to_current_item():
                if self.speech_stream_task is None:
                    self.start_speech_stream(self.services.open_speech_stream)
                self.speech_queue.put_nowait(pcm_chunk)
                if is_audible_pcm(pcm_chunk):
                    self.record_fingerprint_audio(pcm_chunk)
            else:
                self.stop_speech_stream()
        elif self.is_listening_to_current_item():
            if is_audible_pcm(pcm_chunk):
                self.pcm_buffer.extend(pcm_chunk)
                self.record_fingerprint_audio(pcm_chunk)
                if len(self.pcm_buffer) > AUDIO_BUFFER_MAX_BYTES:
                    del self.pcm_buffer[: len(self.pcm_buffer) - AUDIO_BUFFER_MAX_BYTES]
                self.audible_bytes_since_last_check += len(pcm_chunk)
            else:
                self.has_ended_phrase = True
            self.maybe_trigger_audio_window()

    def schedule_check(self, request: LiveCheckRequest) -> None:
        if self.in_flight_reel_id != request.reel_id:
            self.cancel_active_check()
            self.in_flight_reel_id = request.reel_id
            if request.visible_text and not requires_audio_for_screen_kind(request.screen_kind):
                self.checked_visible_text = request.visible_text
            task = asyncio.create_task(self.run_safely(self.run_reel_check(request)))
            self.active_check_task = task
            self.background_tasks.add(task)
            task.add_done_callback(self.background_tasks.discard)

    async def record_and_emit_verdict(
        self,
        reel_id: str,
        screen_kind: LiveScreenKind,
        visible_text: str,
        display: VerdictDisplay,
    ) -> None:
        existing = self.verdict_cache.get(reel_id)
        chosen_display = display
        if (
            existing is not None
            and VERDICT_SEVERITY[existing.display.verdict] > VERDICT_SEVERITY[display.verdict]
        ):
            chosen_display = existing.display
        self.verdict_cache[reel_id] = CachedVerdictRecord(
            reel_identity=reel_id,
            display=chosen_display,
            visible_text=visible_text,
        )
        active = self.is_active_item(reel_id, visible_text, screen_kind)
        if active:
            for alias in {self.current_reel_id, *self.current_reel_aliases}:
                if alias:
                    self.verdict_cache[alias] = CachedVerdictRecord(
                        reel_identity=alias,
                        display=chosen_display,
                        visible_text=self.current_visible_text or visible_text,
                    )
        should_emit = active or (
            self.platform == LivePlatform.WEB
            and self.current_screen_kind != LiveScreenKind.MESSAGES
        )
        if should_emit:
            await self.emit_display(chosen_display)

    def build_combined_text(
        self,
        request: LiveCheckRequest,
        window_transcript: str,
    ) -> str:
        cleaned_transcript = window_transcript.strip()
        if cleaned_transcript and self.is_active_item(
            request.reel_id,
            request.visible_text,
            request.screen_kind,
        ):
            if request.pcm_snapshot:
                self.cumulative_transcript_segments[:] = [cleaned_transcript]
            else:
                self.cumulative_transcript_segments.append(cleaned_transcript)
            transcript_block = " ".join(self.cumulative_transcript_segments)
        else:
            transcript_block = cleaned_transcript
        parts = [part.strip() for part in (request.visible_text, transcript_block) if part.strip()]
        return "\n".join(parts)

    async def evaluate_claim_timed(self, request: LiveCheckRequest) -> EvaluationResult:
        stt_ms = 0
        verify_ms = 0
        transcript = request.transcript
        if request.pcm_snapshot:
            stt_started_at = time.monotonic()
            wav_recording = pcm16_to_wav(request.pcm_snapshot)
            transcript = await asyncio.to_thread(self.services.transcribe_audio, wav_recording)
            stt_ms = elapsed_milliseconds(stt_started_at)
        stripped_transcript = transcript.strip()
        source_kind = SourceKind.AUDIO if stripped_transcript else SourceKind.TEXT
        needs_audio = requires_audio_for_screen_kind(request.screen_kind)
        if not needs_audio or stripped_transcript:
            combined_text = self.build_combined_text(request, transcript)
            if combined_text and not self.is_verdict_final_for_item(
                request.reel_id,
                request.screen_kind,
            ):
                if (
                    self.is_active_item(request.reel_id, request.visible_text, request.screen_kind)
                    and request.reel_id not in self.verdict_cache
                ):
                    await self.emit_display(ListeningDisplay())
                verify_started_at = time.monotonic()
                fact_check = await asyncio.to_thread(
                    self.services.check_text,
                    combined_text,
                    source_kind,
                )
                verify_ms = elapsed_milliseconds(verify_started_at)
                if fact_check.claims:
                    display = pick_verdict_display(fact_check)
                    return EvaluationResult(
                        outcome="verdict",
                        display=display,
                        stt_ms=stt_ms,
                        verify_ms=verify_ms,
                    )
            return EvaluationResult(
                outcome="no_claim",
                display=None,
                stt_ms=stt_ms,
                verify_ms=verify_ms,
            )
        return EvaluationResult(
            outcome="no_speech",
            display=None,
            stt_ms=stt_ms,
            verify_ms=0,
        )

    def log_stage_timings(
        self,
        request: LiveCheckRequest,
        outcome: str,
        timings: LiveStageTimings,
    ) -> None:
        LOGGER.info(
            "live_stage reel_id=%s screen_kind=%s window=%d outcome=%s "
            "classify_ms=%d stt_ms=%d verify_ms=%d total_ms=%d",
            request.reel_id,
            request.screen_kind.value,
            request.window_index,
            outcome,
            timings.classify_ms,
            timings.stt_ms,
            timings.verify_ms,
            timings.total_ms,
        )

    async def apply_evaluation_outcome(
        self,
        request: LiveCheckRequest,
        evaluation: EvaluationResult,
        *,
        started_at: float,
    ) -> None:
        total_ms = elapsed_milliseconds(started_at)
        timings = LiveStageTimings(
            classify_ms=request.classify_ms,
            stt_ms=evaluation.stt_ms,
            verify_ms=evaluation.verify_ms,
            total_ms=total_ms,
        )
        if evaluation.outcome == "verdict" and evaluation.display is not None:
            self.log_stage_timings(request, "verdict", timings)
            if requires_audio_for_screen_kind(request.screen_kind) and self.is_active_item(
                request.reel_id, request.visible_text, request.screen_kind
            ):
                self.current_item_has_own_verdict = True
            await self.record_and_emit_verdict(
                request.reel_id,
                request.screen_kind,
                request.visible_text,
                evaluation.display,
            )
        else:
            self.log_stage_timings(request, evaluation.outcome, timings)

    async def find_shared_verdict_for(self, request: LiveCheckRequest) -> SharedVerdict | None:
        if (
            requires_audio_for_screen_kind(request.screen_kind)
            and self.current_author_handle
            and self.is_active_item(request.reel_id, request.visible_text, request.screen_kind)
        ):
            return await asyncio.to_thread(
                find_confirmed_shared_verdict,
                self.services.shared_verdicts,
                ReelSighting(
                    author_handle=self.current_author_handle,
                    caption=self.current_caption,
                    pcm_bytes=bytes(self.reel_fingerprint_audio),
                ),
            )
        return None

    async def run_reel_check(self, request: LiveCheckRequest) -> None:
        started_at = time.monotonic()
        try:
            local = self.find_local_cached_verdict(
                request.reel_id,
                request.visible_text,
                request.screen_kind,
            )
            if local is not None and self.is_verdict_final_for_item(
                request.reel_id,
                request.screen_kind,
            ):
                self.log_stage_timings(
                    request,
                    "session_cache_hit",
                    LiveStageTimings(
                        classify_ms=request.classify_ms,
                        stt_ms=0,
                        verify_ms=0,
                        total_ms=elapsed_milliseconds(started_at),
                    ),
                )
                await self.record_and_emit_verdict(
                    request.reel_id,
                    request.screen_kind,
                    request.visible_text,
                    local,
                )
            elif not self.is_verdict_final_for_item(request.reel_id, request.screen_kind):
                shared = await self.find_shared_verdict_for(request)
                if shared is not None:
                    self.log_stage_timings(
                        request,
                        "shared_cache_hit",
                        LiveStageTimings(
                            classify_ms=request.classify_ms,
                            stt_ms=0,
                            verify_ms=0,
                            total_ms=elapsed_milliseconds(started_at),
                        ),
                    )
                    self.reel_exhausted = True
                    self.current_item_has_own_verdict = False
                    await self.record_and_emit_verdict(
                        request.reel_id,
                        request.screen_kind,
                        request.visible_text,
                        shared.display,
                    )
                else:
                    evaluation = await self.evaluate_claim_timed(request)
                    await self.apply_evaluation_outcome(
                        request,
                        evaluation,
                        started_at=started_at,
                    )
        finally:
            current_task = asyncio.current_task()
            is_current_check = self.active_check_task is current_task
            started_followup = False
            if is_current_check:
                self.active_check_task = None
                if self.in_flight_reel_id == request.reel_id:
                    self.in_flight_reel_id = ""
                    if self.is_active_item(
                        request.reel_id,
                        request.visible_text,
                        request.screen_kind,
                    ):
                        if requires_audio_for_screen_kind(self.current_screen_kind):
                            started_followup = self.maybe_trigger_speech_check()
                        elif (
                            self.current_reel_id not in self.verdict_cache
                            and self.has_unchecked_visible_text()
                        ):
                            self.schedule_check(
                                LiveCheckRequest(
                                    reel_id=self.current_reel_id,
                                    screen_kind=self.current_screen_kind,
                                    visible_text=self.current_visible_text,
                                    pcm_snapshot=b"",
                                    window_index=0,
                                    classify_ms=self.last_classify_ms,
                                )
                            )
                            started_followup = True
                if (
                    not started_followup
                    and self.is_active_item(
                        request.reel_id, request.visible_text, request.screen_kind
                    )
                    and self.current_reel_id not in self.verdict_cache
                    and request.reel_id not in self.verdict_cache
                ):
                    await self.emit_display(HiddenDisplay())

    async def close(self) -> None:
        self.share_current_verdict()
        all_tasks = list(self.background_tasks | self.classification_tasks)
        for task in all_tasks:
            task.cancel()
        if all_tasks:
            await asyncio.gather(*all_tasks, return_exceptions=True)
        await asyncio.gather(*self.shared_write_tasks)
        self.pcm_buffer.clear()
        self.pre_roll_chunks.clear()
        self.pre_roll_total_bytes = 0
        self.pending_screenshot = b""
        self.last_jpeg = b""
        self.last_dispatched_fingerprint = 0
        self.last_dispatched_at = -math.inf
