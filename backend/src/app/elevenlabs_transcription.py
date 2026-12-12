import httpx
from pydantic import BaseModel, ValidationError

from .domain import AudioRecording, FactCheckError

KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=httpx.Timeout(40.0, connect=5.0),
    limits=httpx.Limits(
        max_connections=30,
        max_keepalive_connections=15,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)


class Transcription(BaseModel):
    text: str


def transcribe_with_elevenlabs(
    audio: AudioRecording,
    *,
    api_key: str,
    language_code: str = "",
) -> str:
    form_data = {"model_id": "scribe_v2", "tag_audio_events": "false"}
    if language_code:
        form_data["language_code"] = language_code
    try:
        response = HTTP_CLIENT.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": api_key},
            data=form_data,
            files={"file": ("recording", audio.content, audio.media_type)},
        )
        response.raise_for_status()
        return Transcription.model_validate_json(response.content).text
    except httpx.HTTPError as error:
        raise FactCheckError("The ElevenLabs transcription request failed.") from error
    except ValidationError as error:
        raise FactCheckError("ElevenLabs returned an invalid transcription response.") from error
