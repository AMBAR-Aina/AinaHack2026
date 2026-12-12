import httpx
from pydantic import BaseModel, ValidationError

from .domain import AudioRecording, FactCheckError

OPENAI_TRANSCRIBE_MODEL = "gpt-4o-mini-transcribe"
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=httpx.Timeout(30.0, connect=5.0),
    limits=httpx.Limits(
        max_connections=20,
        max_keepalive_connections=10,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)
MEDIA_TYPE_FILENAMES: dict[str, str] = {
    "audio/wav": "recording.wav",
    "audio/x-wav": "recording.wav",
    "audio/wave": "recording.wav",
    "audio/mpeg": "recording.mp3",
    "audio/mp3": "recording.mp3",
    "audio/mp4": "recording.m4a",
    "audio/m4a": "recording.m4a",
    "audio/webm": "recording.webm",
    "video/webm": "recording.webm",
    "video/mp4": "recording.mp4",
    "audio/ogg": "recording.ogg",
    "audio/flac": "recording.flac",
}


class OpenAITranscriptionResponse(BaseModel):
    text: str


def filename_for_media_type(media_type: str) -> str:
    base_type = media_type.split(";", 1)[0].strip().lower()
    return MEDIA_TYPE_FILENAMES.get(base_type, "recording.wav")


def transcribe_with_openai(
    audio: AudioRecording,
    *,
    api_key: str,
    language_code: str = "",
    model: str = OPENAI_TRANSCRIBE_MODEL,
) -> str:
    form_data = {"model": model}
    if language_code:
        form_data["language"] = language_code
    filename = filename_for_media_type(audio.media_type)
    try:
        response = HTTP_CLIENT.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            data=form_data,
            files={"file": (filename, audio.content, audio.media_type)},
        )
        response.raise_for_status()
        return OpenAITranscriptionResponse.model_validate_json(response.content).text.strip()
    except httpx.HTTPError as error:
        raise FactCheckError("The OpenAI transcription request failed.") from error
    except ValidationError as error:
        raise FactCheckError("OpenAI returned an invalid transcription response.") from error
