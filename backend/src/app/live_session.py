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
from collections.abc import Awaitable, Callable, Iterable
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
    LivePlatform,
    LiveProtocolError,
    LiveScreenKind,
    ScreenClassification,
    SourceKind,
    StorageError,
    TextTriage,
    Verdict,
    VerdictDisplay,
    links_to_json,
)
from .screen_classifier import has_frame_changed

LOGGER = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"[a-z0-9]{3,}")
SAME_CONTENT_OVERLAP_THRESHOLD = 0.40
CACHE_TEXT_OVERLAP_THRESHOLD = 0.45
MIN_FUZZY_SHARED_TOKENS = 2
SIGNIFICANT_TEXT_GROWTH_CHARS = 20
EXACT_CACHE_MATCH_SCORE = 2.0
IDENTITY_CACHE_MATCH_BASE_SCORE = 1.0
MAX_CONSECUTIVE_CLASSIFIER_ERRORS = 3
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
INITIAL_AUDIO_CHECK_TRIGGER_BYTES = PCM_BYTES_PER_SECOND * 11 // 5
FOLLOWUP_AUDIO_CHECK_TRIGGER_BYTES = PCM_BYTES_PER_SECOND * 7 // 2
AUDIO_CHECK_TRIGGER_BYTES = FOLLOWUP_AUDIO_CHECK_TRIGGER_BYTES
AUDIO_OVERLAP_BYTES = PCM_BYTES_PER_SECOND * 6 // 5
AUDIO_BUFFER_MAX_BYTES = PCM_BYTES_PER_SECOND * 14
AUDIO_PREROLL_WINDOW_MS = 2500
AUDIO_PREROLL_TOLERANCE_MS = 200
PCM_RMS_STRIDE = 4
MIN_AUDIBLE_PCM_RMS = 60.0
MILLISECONDS_PER_SECOND = 1000.0
MIN_VISIBLE_TEXT_CHARS = 25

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


def has_audible_pcm16(pcm_bytes: bytes) -> bool:
    even_length = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if even_length > 0:
        samples = array.array("h")
        samples.frombytes(pcm_bytes[:even_length])
        if sys.byteorder != "little":
            samples.byteswap()
        sampled = samples[::PCM_RMS_STRIDE]
        if sampled:
            mean_square = sum(sample * sample for sample in sampled) / len(sampled)
            return math.sqrt(mean_square) >= MIN_AUDIBLE_PCM_RMS
    return False


def fold_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalized_tokens(text: str) -> set[str]:
    return set(TOKEN_PATTERN.findall(fold_ascii(text))) - COMMON_STOPWORDS


def identity_tokens(reel_identity: str) -> set[str]:
    body = reel_identity.split(":", 1)[1] if ":" in reel_identity else reel_identity
    return normalized_tokens(body) - PLATFORM_TOKENS


def token_set_overlap(first_tokens: set[str], second_tokens: set[str]) -> float:
    if first_tokens and second_tokens:
        smaller = min(len(first_tokens), len(second_tokens))
        return len(first_tokens & second_tokens) / smaller
    return 0.0


def token_overlap_ratio(first: str, second: str) -> float:
    return token_set_overlap(normalized_tokens(first), normalized_tokens(second))


def has_identity_overlap(first_id: str, second_id: str) -> bool:
    if first_id and first_id == second_id:
        return True
    first_tokens = identity_tokens(first_id)
    second_tokens = identity_tokens(second_id)
    shared_count = len(first_tokens & second_tokens)
    overlap = token_set_overlap(first_tokens, second_tokens)
    if shared_count >= MIN_FUZZY_SHARED_TOKENS and overlap >= SAME_CONTENT_OVERLAP_THRESHOLD:
        return True
    return shared_count == 1 and len(first_tokens) == 1 and len(second_tokens) == 1


def has_text_overlap(first_text: str, second_text: str, *, threshold: float) -> bool:
    first_tokens = normalized_tokens(first_text)
    second_tokens = normalized_tokens(second_text)
    shared_count = len(first_tokens & second_tokens)
    overlap = token_set_overlap(first_tokens, second_tokens)
    return shared_count >= MIN_FUZZY_SHARED_TOKENS and overlap >= threshold


def is_same_content(
    previous_id: str,
    previous_text: str,
    new_id: str,
    new_text: str,
) -> bool:
    if previous_id:
        return has_identity_overlap(previous_id, new_id) or has_text_overlap(
            previous_text,
            new_text,
            threshold=SAME_CONTENT_OVERLAP_THRESHOLD,
        )
    return False


@dataclass(frozen=True)
class CachedVerdictRecord:
    reel_identity: str
    display: VerdictDisplay
    visible_text: str = ""


def cached_verdict_match_score(
    reel_identity: str,
    visible_text: str,
    candidate: CachedVerdictRecord,
) -> float:
    if reel_identity and candidate.reel_identity == reel_identity:
        return EXACT_CACHE_MATCH_SCORE
    best_score = 0.0
    query_id_tokens = identity_tokens(reel_identity)
    candidate_id_tokens = identity_tokens(candidate.reel_identity)
    shared_id_count = len(query_id_tokens & candidate_id_tokens)
    id_overlap = token_set_overlap(query_id_tokens, candidate_id_tokens)
    is_identity_match = (
        shared_id_count >= MIN_FUZZY_SHARED_TOKENS and id_overlap >= SAME_CONTENT_OVERLAP_THRESHOLD
    ) or (shared_id_count == 1 and len(query_id_tokens) == 1 and len(candidate_id_tokens) == 1)
    if is_identity_match:
        best_score = IDENTITY_CACHE_MATCH_BASE_SCORE + id_overlap
    query_text_tokens = normalized_tokens(visible_text)
    for reference_text in (candidate.display.claim, candidate.visible_text):
        reference_tokens = normalized_tokens(reference_text)
        shared_text_count = len(query_text_tokens & reference_tokens)
        text_overlap = token_set_overlap(query_text_tokens, reference_tokens)
        if (
            shared_text_count >= MIN_FUZZY_SHARED_TOKENS
            and text_overlap >= CACHE_TEXT_OVERLAP_THRESHOLD
        ):
            best_score = max(best_score, text_overlap)
    claim_tokens = normalized_tokens(candidate.display.claim)
    shared_id_claim = len(query_id_tokens & claim_tokens)
    id_claim_overlap = token_set_overlap(query_id_tokens, claim_tokens)
    if (
        shared_id_claim >= MIN_FUZZY_SHARED_TOKENS
        and id_claim_overlap >= CACHE_TEXT_OVERLAP_THRESHOLD
    ):
        best_score = max(best_score, id_claim_overlap)
    return best_score


def find_best_cached_verdict(
    reel_identity: str,
    visible_text: str,
    candidates: Iterable[CachedVerdictRecord],
) -> CachedVerdictRecord | None:
    best_record: CachedVerdictRecord | None = None
    best_score = 0.0
    for candidate in candidates:
        score = cached_verdict_match_score(reel_identity, visible_text, candidate)
        if score > best_score:
            best_score = score
            best_record = candidate
    return best_record


@dataclass(frozen=True)
class LiveDisplayMeta:
    source_app: str = ""
    screen_kind: LiveScreenKind = LiveScreenKind.OTHER
    detected_text: str = ""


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
    if platform == LivePlatform.WEB:
        payload["source_app"] = meta.source_app
        payload["screen_kind"] = meta.screen_kind.value
        payload["detected_text"] = meta.detected_text
    return payload


def pick_verdict_display(fact_check: FactCheck) -> LiveDisplay:
    if fact_check.claims:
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
    return ListeningDisplay()


@dataclass(frozen=True)
class LiveSessionServices:
    classify_screen: Callable[[bytes], ScreenClassification]
    transcribe_audio: Callable[[AudioRecording], str]
    triage_claim: Callable[[str], TextTriage]
    check_text: Callable[[str], FactCheck]
    lookup_memory_verdict: Callable[[str, str], VerdictDisplay | None]
    load_cached_verdict: Callable[[str, str], VerdictDisplay | None]
    store_cached_verdict: Callable[[str, str, VerdictDisplay], None]
    persist_fact_check: Callable[[str, FactCheck, SourceKind], None]
    send_display: Callable[[LiveDisplay, LiveDisplayMeta], Awaitable[None]]


@dataclass
class LiveSession:
    platform: LivePlatform
    services: LiveSessionServices
    current_screen_kind: LiveScreenKind = LiveScreenKind.OTHER
    current_source_app: str = ""
    current_reel_id: str = ""
    current_visible_text: str = ""
    checked_visible_text: str = ""
    remote_cache_checked_reel_id: str = ""
    last_jpeg: bytes = b""
    pending_screenshot: bytes = b""
    screenshot_event: asyncio.Event = field(default_factory=asyncio.Event)
    pcm_buffer: bytearray = field(default_factory=bytearray)
    recent_audio_chunks: deque[tuple[int, bytes]] = field(default_factory=deque)
    latest_screenshot_captured_at_ms: int = 0
    latest_audio_captured_at_ms: int = 0
    has_checked_reel_audio: bool = False
    verdict_cache: dict[str, CachedVerdictRecord] = field(default_factory=dict)
    in_flight_reel_id: str = ""
    last_sent_display: LiveDisplay = field(default_factory=HiddenDisplay)
    last_sent_source_app: str = ""
    last_sent_detected_text: str = ""
    consecutive_classifier_errors: int = 0
    background_tasks: set[asyncio.Task[None]] = field(default_factory=set)

    def is_checkable_surface(self, screen_kind: LiveScreenKind) -> bool:
        if self.platform == LivePlatform.WEB:
            return screen_kind in {LiveScreenKind.REEL, LiveScreenKind.FEED}
        return screen_kind == LiveScreenKind.REEL

    def current_display_meta(self) -> LiveDisplayMeta:
        return LiveDisplayMeta(
            source_app=self.current_source_app,
            screen_kind=self.current_screen_kind,
            detected_text=self.current_visible_text,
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
        task = asyncio.create_task(self._run_safely(coroutine))
        self.background_tasks.add(task)
        task.add_done_callback(self.background_tasks.discard)

    async def _run_safely(self, coroutine: Awaitable[None]) -> None:
        try:
            await coroutine
        except (FactCheckError, StorageError) as error:
            LOGGER.warning("Live session check failed: %s", error)
            self.in_flight_reel_id = ""

    async def handle_frame(self, frame: LiveBinaryFrame) -> None:
        if frame.kind == LiveFrameKind.SCREENSHOT:
            self.latest_screenshot_captured_at_ms = frame.captured_at_ms
            self.enqueue_screenshot(frame.payload)
        else:
            self.record_recent_audio(frame.captured_at_ms, frame.payload)
            await self.handle_audio(frame.payload)

    def current_audio_trigger_bytes(self) -> int:
        return (
            FOLLOWUP_AUDIO_CHECK_TRIGGER_BYTES
            if self.has_checked_reel_audio
            else INITIAL_AUDIO_CHECK_TRIGGER_BYTES
        )

    def record_recent_audio(self, captured_at_ms: int, pcm_chunk: bytes) -> None:
        self.latest_audio_captured_at_ms = captured_at_ms
        self.recent_audio_chunks.append((captured_at_ms, pcm_chunk))
        while (
            self.recent_audio_chunks
            and captured_at_ms - self.recent_audio_chunks[0][0] > AUDIO_PREROLL_WINDOW_MS
        ):
            self.recent_audio_chunks.popleft()

    def seed_preroll_audio(self, screenshot_captured_at_ms: int) -> None:
        self.pcm_buffer.clear()
        cutoff_ms = max(0, screenshot_captured_at_ms - AUDIO_PREROLL_TOLERANCE_MS)
        for chunk_ms, chunk_bytes in self.recent_audio_chunks:
            if chunk_ms >= cutoff_ms:
                self.pcm_buffer.extend(chunk_bytes)
        if len(self.pcm_buffer) > AUDIO_BUFFER_MAX_BYTES:
            del self.pcm_buffer[: len(self.pcm_buffer) - AUDIO_BUFFER_MAX_BYTES]

    def take_ready_audio_snapshot(self) -> bytes:
        trigger_bytes = self.current_audio_trigger_bytes()
        if len(self.pcm_buffer) >= trigger_bytes:
            snapshot = bytes(self.pcm_buffer)
            if len(self.pcm_buffer) > AUDIO_OVERLAP_BYTES:
                del self.pcm_buffer[:-AUDIO_OVERLAP_BYTES]
            if has_audible_pcm16(snapshot):
                self.has_checked_reel_audio = True
                return snapshot
        return b""

    def enqueue_screenshot(self, jpeg_bytes: bytes) -> None:
        self.pending_screenshot = jpeg_bytes
        self.screenshot_event.set()

    async def run_screenshot_worker(self) -> None:
        while True:
            await self.screenshot_event.wait()
            self.screenshot_event.clear()
            jpeg_bytes = self.pending_screenshot
            self.pending_screenshot = b""
            if jpeg_bytes:
                await self.handle_screenshot(jpeg_bytes)

    async def handle_screenshot(self, jpeg_bytes: bytes) -> None:
        if has_frame_changed(self.last_jpeg, jpeg_bytes):
            started_at = time.perf_counter()
            try:
                classification = await asyncio.to_thread(self.services.classify_screen, jpeg_bytes)
            except FactCheckError as error:
                self.consecutive_classifier_errors += 1
                LOGGER.warning(
                    "Screen classification failed (%d/%d): %s",
                    self.consecutive_classifier_errors,
                    MAX_CONSECUTIVE_CLASSIFIER_ERRORS,
                    error,
                )
                if self.consecutive_classifier_errors >= MAX_CONSECUTIVE_CLASSIFIER_ERRORS:
                    raise
            else:
                classify_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
                LOGGER.info(
                    "live_classify platform=%s kind=%s app=%s reel=%s classify_ms=%.1f",
                    self.platform.value,
                    classification.screen_kind.value,
                    classification.source_app,
                    classification.reel_identity,
                    classify_ms,
                )
                self.consecutive_classifier_errors = 0
                self.last_jpeg = jpeg_bytes
                await self.apply_classification(classification)

    def find_local_cached_verdict(
        self,
        reel_id: str,
        visible_text: str,
    ) -> VerdictDisplay | None:
        matched = find_best_cached_verdict(reel_id, visible_text, self.verdict_cache.values())
        if matched is not None:
            self.verdict_cache[reel_id] = CachedVerdictRecord(
                reel_identity=reel_id,
                display=matched.display,
                visible_text=visible_text or matched.visible_text,
            )
            return matched.display
        memory_verdict = self.services.lookup_memory_verdict(reel_id, visible_text)
        if memory_verdict is not None:
            self.verdict_cache[reel_id] = CachedVerdictRecord(
                reel_identity=reel_id,
                display=memory_verdict,
                visible_text=visible_text,
            )
            return memory_verdict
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
            and self.current_reel_id not in self.verdict_cache
            and len(self.current_visible_text) >= MIN_VISIBLE_TEXT_CHARS
        ):
            if not self.checked_visible_text:
                return True
            if (
                len(self.current_visible_text)
                >= len(self.checked_visible_text) + SIGNIFICANT_TEXT_GROWTH_CHARS
            ):
                return True
            return not has_text_overlap(
                self.checked_visible_text,
                self.current_visible_text,
                threshold=SAME_CONTENT_OVERLAP_THRESHOLD,
            )
        return False

    async def apply_classification(self, classification: ScreenClassification) -> None:
        self.current_screen_kind = classification.screen_kind
        self.current_source_app = classification.source_app
        if self.is_checkable_surface(classification.screen_kind) and classification.reel_identity:
            if is_same_content(
                self.current_reel_id,
                self.current_visible_text,
                classification.reel_identity,
                classification.visible_text,
            ):
                await self.handle_same_reel(classification.visible_text)
            else:
                await self.handle_new_reel(
                    classification.reel_identity,
                    classification.visible_text,
                )
        else:
            self.current_reel_id = ""
            self.current_visible_text = ""
            self.checked_visible_text = ""
            self.remote_cache_checked_reel_id = ""
            self.pcm_buffer.clear()
            await self.emit_display(HiddenDisplay())

    async def handle_same_reel(self, visible_text: str) -> None:
        if self.should_update_visible_text(visible_text):
            self.current_visible_text = visible_text
            if self.current_reel_id in self.verdict_cache:
                await self.emit_display(self.last_sent_display)
            else:
                local_cached = self.find_local_cached_verdict(
                    self.current_reel_id,
                    self.current_visible_text,
                )
                if local_cached is not None:
                    await self.emit_display(local_cached)
                else:
                    await self.emit_display(self.last_sent_display)
                    if self.has_unchecked_visible_text():
                        self.schedule_check(
                            self.current_reel_id,
                            self.current_visible_text,
                            b"",
                            check_remote_cache=True,
                        )
        elif self.current_reel_id not in self.verdict_cache and self.has_unchecked_visible_text():
            self.schedule_check(
                self.current_reel_id,
                self.current_visible_text,
                b"",
                check_remote_cache=False,
            )

    async def handle_new_reel(self, reel_id: str, visible_text: str) -> None:
        self.current_reel_id = reel_id
        self.current_visible_text = visible_text
        self.checked_visible_text = ""
        self.remote_cache_checked_reel_id = ""
        self.has_checked_reel_audio = False
        self.seed_preroll_audio(self.latest_screenshot_captured_at_ms)
        local_cached = self.find_local_cached_verdict(reel_id, visible_text)
        if local_cached is not None:
            await self.emit_display(local_cached)
        else:
            await self.emit_display(ListeningDisplay())
            ready_pcm = self.take_ready_audio_snapshot()
            if ready_pcm or len(self.current_visible_text) >= MIN_VISIBLE_TEXT_CHARS:
                self.schedule_check(
                    self.current_reel_id,
                    self.current_visible_text,
                    ready_pcm,
                    check_remote_cache=True,
                )
            else:
                self.spawn_task(self.lookup_remote_cache_only(reel_id, visible_text))

    async def handle_audio(self, pcm_chunk: bytes) -> None:
        if (
            self.is_checkable_surface(self.current_screen_kind)
            and self.current_reel_id
            and self.current_reel_id not in self.verdict_cache
        ):
            self.pcm_buffer.extend(pcm_chunk)
            if len(self.pcm_buffer) > AUDIO_BUFFER_MAX_BYTES:
                del self.pcm_buffer[: len(self.pcm_buffer) - AUDIO_BUFFER_MAX_BYTES]
            if self.in_flight_reel_id != self.current_reel_id:
                pcm_snapshot = self.take_ready_audio_snapshot()
                if pcm_snapshot:
                    self.schedule_check(
                        self.current_reel_id,
                        self.current_visible_text,
                        pcm_snapshot,
                        check_remote_cache=False,
                    )

    def schedule_check(
        self,
        reel_id: str,
        visible_text: str,
        pcm_snapshot: bytes,
        *,
        check_remote_cache: bool,
    ) -> None:
        if self.in_flight_reel_id != reel_id:
            self.in_flight_reel_id = reel_id
            if visible_text:
                self.checked_visible_text = visible_text
            self.spawn_task(
                self.run_reel_check(
                    reel_id,
                    visible_text,
                    pcm_snapshot,
                    check_remote_cache=check_remote_cache,
                )
            )

    async def resolve_remote_cache(
        self,
        reel_id: str,
        visible_text: str,
        *,
        should_check_remote: bool,
    ) -> VerdictDisplay | None:
        local = self.find_local_cached_verdict(reel_id, visible_text)
        if local is not None:
            return local
        if should_check_remote and self.remote_cache_checked_reel_id != reel_id:
            self.remote_cache_checked_reel_id = reel_id
            return await asyncio.to_thread(
                self.services.load_cached_verdict,
                reel_id,
                visible_text,
            )
        return None

    async def lookup_remote_cache_only(self, reel_id: str, visible_text: str) -> None:
        cached = await self.resolve_remote_cache(
            reel_id,
            visible_text,
            should_check_remote=True,
        )
        if cached is not None:
            await self.record_and_emit_verdict(reel_id, visible_text, cached)

    async def record_and_emit_verdict(
        self,
        reel_id: str,
        visible_text: str,
        display: VerdictDisplay,
    ) -> None:
        self.verdict_cache[reel_id] = CachedVerdictRecord(
            reel_identity=reel_id,
            display=display,
            visible_text=visible_text,
        )
        should_emit = self.current_reel_id == reel_id or (
            self.platform == LivePlatform.WEB
            and self.current_screen_kind != LiveScreenKind.MESSAGES
        )
        if should_emit:
            await self.emit_display(display)

    async def persist_results(
        self,
        record: CachedVerdictRecord,
        combined_text: str,
        fact_check: FactCheck,
        source_kind: SourceKind,
    ) -> None:
        await asyncio.to_thread(
            self.services.store_cached_verdict,
            record.reel_identity,
            record.visible_text,
            record.display,
        )
        await asyncio.to_thread(
            self.services.persist_fact_check,
            combined_text,
            fact_check,
            source_kind,
        )

    async def evaluate_reel_claim(
        self,
        reel_id: str,
        visible_text: str,
        pcm_snapshot: bytes,
    ) -> None:
        started_at = time.perf_counter()
        stt_ms = 0.0
        gate_ms = 0.0
        check_ms = 0.0
        transcript = ""
        if pcm_snapshot:
            stt_started = time.perf_counter()
            wav_recording = pcm16_to_wav(pcm_snapshot)
            transcript = await asyncio.to_thread(self.services.transcribe_audio, wav_recording)
            stt_ms = (time.perf_counter() - stt_started) * MILLISECONDS_PER_SECOND
        stripped_transcript = transcript.strip()
        source_kind = SourceKind.AUDIO if stripped_transcript else SourceKind.TEXT
        parts = [part.strip() for part in (visible_text, stripped_transcript) if part.strip()]
        combined_text = "\n".join(parts)
        if combined_text and reel_id not in self.verdict_cache:
            gate_started = time.perf_counter()
            triage = await asyncio.to_thread(
                self.services.triage_claim,
                combined_text,
            )
            gate_ms = (time.perf_counter() - gate_started) * MILLISECONDS_PER_SECOND
            if triage.is_verifiable and reel_id not in self.verdict_cache:
                check_started = time.perf_counter()
                result = await asyncio.to_thread(self.services.check_text, combined_text)
                check_ms = (time.perf_counter() - check_started) * MILLISECONDS_PER_SECOND
                total_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
                LOGGER.info(
                    "live_check platform=%s reel=%s source=%s stt_ms=%.1f gate_ms=%.1f check_ms=%.1f total_ms=%.1f claims=%d",
                    self.platform.value,
                    reel_id,
                    source_kind.value,
                    stt_ms,
                    gate_ms,
                    check_ms,
                    total_ms,
                    len(result.claims),
                )
                if result.claims:
                    triaged_result = FactCheck(
                        claims=result.claims,
                        topic=triage.topic,
                        danger_level=triage.danger_level,
                        danger_score=triage.danger_score,
                    )
                    display = pick_verdict_display(triaged_result)
                    if isinstance(display, VerdictDisplay):
                        record = CachedVerdictRecord(
                            reel_identity=reel_id,
                            display=display,
                            visible_text=visible_text,
                        )
                        await self.record_and_emit_verdict(reel_id, visible_text, display)
                        self.spawn_task(
                            self.persist_results(
                                record,
                                combined_text,
                                triaged_result,
                                source_kind,
                            )
                        )
            else:
                total_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
                LOGGER.info(
                    "live_gate_skip platform=%s reel=%s source=%s stt_ms=%.1f gate_ms=%.1f total_ms=%.1f",
                    self.platform.value,
                    reel_id,
                    source_kind.value,
                    stt_ms,
                    gate_ms,
                    total_ms,
                )

    async def race_remote_cache_and_evaluation(
        self,
        reel_id: str,
        visible_text: str,
        pcm_snapshot: bytes,
    ) -> None:
        cache_task = asyncio.create_task(
            self.resolve_remote_cache(
                reel_id,
                visible_text,
                should_check_remote=True,
            )
        )
        eval_task = asyncio.create_task(
            self.evaluate_reel_claim(reel_id, visible_text, pcm_snapshot)
        )
        try:
            cached = await cache_task
            if cached is not None:
                eval_task.cancel()
                await asyncio.gather(eval_task, return_exceptions=True)
                if reel_id not in self.verdict_cache:
                    await self.record_and_emit_verdict(reel_id, visible_text, cached)
            else:
                await eval_task
        finally:
            for pending_task in (cache_task, eval_task):
                if not pending_task.done():
                    pending_task.cancel()
            await asyncio.gather(cache_task, eval_task, return_exceptions=True)

    async def run_reel_check(
        self,
        reel_id: str,
        visible_text: str,
        pcm_snapshot: bytes,
        *,
        check_remote_cache: bool,
    ) -> None:
        try:
            local_cached = self.find_local_cached_verdict(reel_id, visible_text)
            if local_cached is not None:
                await self.record_and_emit_verdict(reel_id, visible_text, local_cached)
            elif check_remote_cache and self.remote_cache_checked_reel_id != reel_id:
                await self.race_remote_cache_and_evaluation(
                    reel_id,
                    visible_text,
                    pcm_snapshot,
                )
            elif reel_id not in self.verdict_cache:
                await self.evaluate_reel_claim(reel_id, visible_text, pcm_snapshot)
        finally:
            if self.in_flight_reel_id == reel_id:
                self.in_flight_reel_id = ""
                if self.current_reel_id == reel_id and reel_id not in self.verdict_cache:
                    ready_pcm = self.take_ready_audio_snapshot()
                    if ready_pcm or self.has_unchecked_visible_text():
                        self.schedule_check(
                            reel_id,
                            self.current_visible_text,
                            ready_pcm,
                            check_remote_cache=False,
                        )

    async def close(self) -> None:
        for task in list(self.background_tasks):
            task.cancel()
        if self.background_tasks:
            await asyncio.gather(*self.background_tasks, return_exceptions=True)
        self.pcm_buffer.clear()
        self.recent_audio_chunks.clear()
        self.pending_screenshot = b""
        self.last_jpeg = b""
