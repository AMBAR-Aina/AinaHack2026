import base64
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from .domain import FactCheckError

REALTIME_URL = (
    "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
    "?model_id=scribe_v2_realtime&audio_format=pcm_16000"
    "&commit_strategy=vad&vad_silence_threshold_secs=0.5"
)
PCM_SAMPLE_RATE_HZ = 16000
OPEN_TIMEOUT_SECONDS = 5.0
ERROR_MESSAGE_TYPES = frozenset(
    {
        "error",
        "auth_error",
        "quota_exceeded",
        "commit_throttled",
        "unaccepted_terms",
        "rate_limited",
        "queue_overflow",
        "resource_exhausted",
        "session_time_limit_exceeded",
        "input_error",
        "invalid_request",
        "chunk_size_exceeded",
        "insufficient_audio_activity",
        "transcriber_error",
    }
)


class InputAudioChunk(BaseModel):
    message_type: Literal["input_audio_chunk"] = "input_audio_chunk"
    audio_base_64: str
    commit: bool = False
    sample_rate: int = PCM_SAMPLE_RATE_HZ


class RealtimeMessage(BaseModel):
    message_type: str
    text: str = ""


@dataclass(frozen=True)
class ElevenLabsSpeechStream:
    connection: ClientConnection

    async def send_pcm(self, pcm_chunk: bytes) -> None:
        chunk = InputAudioChunk(audio_base_64=base64.b64encode(pcm_chunk).decode("ascii"))
        try:
            await self.connection.send(chunk.model_dump_json())
        except WebSocketException as error:
            raise FactCheckError("Sending audio to ElevenLabs realtime failed.") from error

    async def sentences(self) -> AsyncIterator[str]:
        try:
            async for raw_message in self.connection:
                message = RealtimeMessage.model_validate_json(raw_message)
                if message.message_type in ERROR_MESSAGE_TYPES:
                    raise FactCheckError(
                        f"ElevenLabs realtime transcription failed: {message.message_type}."
                    )
                if message.message_type == "committed_transcript" and message.text.strip():
                    yield message.text.strip()
        except WebSocketException as error:
            raise FactCheckError("The ElevenLabs realtime connection failed.") from error
        except ValidationError as error:
            raise FactCheckError("ElevenLabs realtime returned an invalid message.") from error

    async def close(self) -> None:
        await self.connection.close()


async def open_elevenlabs_speech_stream(*, api_key: str) -> ElevenLabsSpeechStream:
    try:
        connection = await connect(
            REALTIME_URL,
            additional_headers={"xi-api-key": api_key},
            open_timeout=OPEN_TIMEOUT_SECONDS,
        )
    except (OSError, TimeoutError, WebSocketException) as error:
        raise FactCheckError("Opening the ElevenLabs realtime connection failed.") from error
    return ElevenLabsSpeechStream(connection=connection)
