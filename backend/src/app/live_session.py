import asyncio
import io
import logging
import re
import struct
import wave
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from .domain import (
    AudioRecording,
    Claim,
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
    StorageError,
    Verdict,
    VerdictDisplay,
)
from .screen_classifier import has_frame_changed

LOGGER = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"[a-z0-9]{3,}")
SAME_CONTENT_OVERLAP_THRESHOLD = 0.40
MAX_CONSECUTIVE_CLASSIFIER_ERRORS = 3

BINARY_HEADER_FORMAT = ">BQ"
BINARY_HEADER_BYTES = 9
MAX_AUDIO_CHUNK_BYTES = 512 * 1024
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024
PCM_SAMPLE_RATE_HZ = 16000
PCM_BYTES_PER_SECOND = PCM_SAMPLE_RATE_HZ * 2
AUDIO_CHECK_TRIGGER_BYTES = PCM_BYTES_PER_SECOND * 7 // 2
AUDIO_BUFFER_MAX_BYTES = PCM_BYTES_PER_SECOND * 14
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


def parse_hello(raw_text: str) -> LiveHello:
    try:
        hello = HelloMessage.model_validate_json(raw_text)
    except ValidationError as error:
        raise LiveProtocolError("Expected hello message with protocol 1 and platform.") from error
    return LiveHello(platform=hello.platform, access_token=hello.access_token)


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


def normalized_tokens(text: str) -> set[str]:
    return set(TOKEN_PATTERN.findall(text.casefold()))


def token_overlap_ratio(first: str, second: str) -> float:
    first_tokens = normalized_tokens(first)
    second_tokens = normalized_tokens(second)
    if not first_tokens or not second_tokens:
        return 0.0
    smaller = min(len(first_tokens), len(second_tokens))
    return len(first_tokens & second_tokens) / smaller


def is_same_content(
    previous_id: str,
    previous_text: str,
    new_id: str,
    new_text: str,
) -> bool:
    if not previous_id:
        return False
    if previous_id == new_id:
        return True
    if token_overlap_ratio(previous_id, new_id) >= SAME_CONTENT_OVERLAP_THRESHOLD:
        return True
    return token_overlap_ratio(previous_text, new_text) >= SAME_CONTENT_OVERLAP_THRESHOLD


def display_to_payload(
    display: LiveDisplay,
    *,
    platform: LivePlatform = LivePlatform.IOS,
    source_app: str = "",
    screen_kind: LiveScreenKind = LiveScreenKind.OTHER,
    detected_text: str = "",
) -> dict[str, str]:
    payload: dict[str, str]
    if isinstance(display, VerdictDisplay):
        payload = {
            "type": "display",
            "state": display.state,
            "verdict": display.verdict.value,
            "claim": display.claim,
            "reason": display.reason,
        }
    else:
        payload = {"type": "display", "state": display.state}
    if platform == LivePlatform.WEB:
        payload["source_app"] = source_app
        payload["screen_kind"] = screen_kind.value
        payload["detected_text"] = detected_text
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
        )
    return ListeningDisplay()


@dataclass(frozen=True)
class LiveSessionServices:
    classify_screen: Callable[[bytes], ScreenClassification]
    transcribe_audio: Callable[[AudioRecording], str]
    has_checkable_claim: Callable[[str], bool]
    check_text: Callable[[str], FactCheck]
    load_cached_verdict: Callable[[str], VerdictDisplay | None]
    store_cached_verdict: Callable[[str, VerdictDisplay], None]
    persist_fact_check: Callable[[str, FactCheck], None]
    send_display: Callable[[LiveDisplay, str, LiveScreenKind, str], Awaitable[None]]


@dataclass
class LiveSession:
    platform: LivePlatform
    services: LiveSessionServices
    current_screen_kind: LiveScreenKind = LiveScreenKind.OTHER
    current_source_app: str = ""
    current_reel_id: str = ""
    current_visible_text: str = ""
    last_jpeg: bytes = b""
    pending_screenshot: bytes = b""
    screenshot_event: asyncio.Event = field(default_factory=asyncio.Event)
    pcm_buffer: bytearray = field(default_factory=bytearray)
    verdict_cache: dict[str, LiveDisplay] = field(default_factory=dict)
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

    async def emit_display(self, display: LiveDisplay, *, force: bool = False) -> None:
        meta_changed = self.platform == LivePlatform.WEB and (
            self.current_source_app != self.last_sent_source_app
            or self.current_visible_text != self.last_sent_detected_text
        )
        if force or display != self.last_sent_display or meta_changed:
            self.last_sent_display = display
            self.last_sent_source_app = self.current_source_app
            self.last_sent_detected_text = self.current_visible_text
            await self.services.send_display(
                display,
                self.current_source_app,
                self.current_screen_kind,
                self.current_visible_text,
            )

    async def send_keepalive(self) -> None:
        await self.services.send_display(
            self.last_sent_display,
            self.current_source_app,
            self.current_screen_kind,
            self.current_visible_text,
        )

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
            self.enqueue_screenshot(frame.payload)
        else:
            await self.handle_audio(frame.payload)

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
                return
            self.consecutive_classifier_errors = 0
            self.last_jpeg = jpeg_bytes
            await self.apply_classification(classification)

    async def lookup_cached_verdict(self, reel_id: str) -> LiveDisplay | None:
        local = self.verdict_cache.get(reel_id)
        if local is not None:
            return local
        shared = await asyncio.to_thread(self.services.load_cached_verdict, reel_id)
        if shared is not None:
            self.verdict_cache[reel_id] = shared
            return shared
        return None

    async def apply_classification(self, classification: ScreenClassification) -> None:
        self.current_screen_kind = classification.screen_kind
        self.current_source_app = classification.source_app
        if (
            not self.is_checkable_surface(classification.screen_kind)
            or not classification.reel_identity
        ):
            self.current_reel_id = ""
            self.current_visible_text = ""
            self.pcm_buffer.clear()
            await self.emit_display(HiddenDisplay())
            return

        if is_same_content(
            self.current_reel_id,
            self.current_visible_text,
            classification.reel_identity,
            classification.visible_text,
        ):
            if len(classification.visible_text) > len(self.current_visible_text):
                self.current_visible_text = classification.visible_text
                await self.emit_display(self.last_sent_display)
            return

        self.current_reel_id = classification.reel_identity
        self.current_visible_text = classification.visible_text
        self.pcm_buffer.clear()
        cached = await self.lookup_cached_verdict(self.current_reel_id)
        if cached is not None:
            await self.emit_display(cached)
        else:
            await self.emit_display(ListeningDisplay())
            if len(self.current_visible_text) >= MIN_VISIBLE_TEXT_CHARS:
                self.schedule_check(self.current_reel_id, self.current_visible_text, b"")

    async def handle_audio(self, pcm_chunk: bytes) -> None:
        if (
            not self.is_checkable_surface(self.current_screen_kind)
            or not self.current_reel_id
            or self.current_reel_id in self.verdict_cache
        ):
            return
        self.pcm_buffer.extend(pcm_chunk)
        if len(self.pcm_buffer) > AUDIO_BUFFER_MAX_BYTES:
            del self.pcm_buffer[: len(self.pcm_buffer) - AUDIO_BUFFER_MAX_BYTES]
        if (
            len(self.pcm_buffer) >= AUDIO_CHECK_TRIGGER_BYTES
            and self.in_flight_reel_id != self.current_reel_id
        ):
            pcm_snapshot = bytes(self.pcm_buffer)
            self.pcm_buffer.clear()
            self.schedule_check(self.current_reel_id, self.current_visible_text, pcm_snapshot)

    def schedule_check(self, reel_id: str, visible_text: str, pcm_snapshot: bytes) -> None:
        if self.in_flight_reel_id != reel_id:
            self.in_flight_reel_id = reel_id
            self.spawn_task(self.run_reel_check(reel_id, visible_text, pcm_snapshot))

    async def persist_results(
        self,
        reel_id: str,
        combined_text: str,
        fact_check: FactCheck,
        display: VerdictDisplay,
    ) -> None:
        await asyncio.to_thread(self.services.store_cached_verdict, reel_id, display)
        await asyncio.to_thread(self.services.persist_fact_check, combined_text, fact_check)

    async def run_reel_check(self, reel_id: str, visible_text: str, pcm_snapshot: bytes) -> None:
        try:
            transcript = ""
            if pcm_snapshot:
                wav_recording = pcm16_to_wav(pcm_snapshot)
                transcript = await asyncio.to_thread(self.services.transcribe_audio, wav_recording)
            parts = [part.strip() for part in (visible_text, transcript) if part.strip()]
            combined_text = "\n".join(parts)
            if combined_text:
                is_checkable = await asyncio.to_thread(
                    self.services.has_checkable_claim,
                    combined_text,
                )
                if is_checkable:
                    result = await asyncio.to_thread(self.services.check_text, combined_text)
                    display = pick_verdict_display(result)
                    if isinstance(display, VerdictDisplay):
                        self.verdict_cache[reel_id] = display
                        should_emit = self.current_reel_id == reel_id or (
                            self.platform == LivePlatform.WEB
                            and self.current_screen_kind != LiveScreenKind.MESSAGES
                        )
                        if should_emit:
                            await self.emit_display(display)
                        self.spawn_task(
                            self.persist_results(reel_id, combined_text, result, display)
                        )
        finally:
            if self.in_flight_reel_id == reel_id:
                self.in_flight_reel_id = ""

    async def close(self) -> None:
        for task in list(self.background_tasks):
            task.cancel()
        if self.background_tasks:
            await asyncio.gather(*self.background_tasks, return_exceptions=True)
        self.pcm_buffer.clear()
        self.pending_screenshot = b""
        self.last_jpeg = b""
