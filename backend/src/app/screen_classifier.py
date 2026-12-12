import base64

import httpx
from pydantic import BaseModel, Field, ValidationError

from .domain import FactCheckError, LiveScreenKind, ScreenClassification

CLASSIFIER_MODEL = "gpt-4.1-mini"
GEMINI_CLASSIFIER_MODEL = "gemini-2.5-flash"
CLASSIFIER_MAX_OUTPUT_TOKENS = 650
CLASSIFIER_TIMEOUT = httpx.Timeout(8.0, connect=3.0)
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=CLASSIFIER_TIMEOUT,
    limits=httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)
FRAME_SIZE_CHANGE_RATIO = 0.04
FRAME_SAMPLE_STRIDE = 64
FRAME_DIFF_THRESHOLD = 0.08
GEMINI_MEDIA_RESOLUTION = "MEDIA_RESOLUTION_MEDIUM"
GEMINI_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "OBJECT",
    "properties": {
        "screen_kind": {
            "type": "STRING",
            "enum": [kind.value for kind in LiveScreenKind],
        },
        "source_app": {"type": "STRING"},
        "reel_identity": {"type": "STRING"},
        "visible_text": {"type": "STRING"},
    },
    "required": ["screen_kind", "source_app", "reel_identity", "visible_text"],
}

CLASSIFIER_PROMPT = """Classify this phone or desktop browser screenshot.
Return strict JSON with:
- screen_kind: "reel" (vertical full-screen short video like Instagram Reels, TikTok, YouTube Shorts,
  or a full-screen playing X/Twitter video with no substantive written claim),
  "feed" (social feed like X/Twitter timeline, tweet detail with replies, quote-tweets,
  open comment drawers inside TikTok, Instagram, or YouTube, Threads, Reddit, YouTube video page,
  or a news website/article like 3Cat, VilaWeb, Ara, El País),
  "story" (ephemeral story with top progress bars),
  "messages" (private chat/DM/WhatsApp/Slack/email screen),
  or "other" (phone home screen, app switcher, lock screen, desktop, IDE, settings, blank page).
- source_app: short label for the detected app or site. Use "TikTok · Comentaris",
  "Instagram · Comentaris", or "YouTube · Comentaris" whenever a comment drawer is open;
  use "X / Twitter" for X/Twitter screens; otherwise e.g. "Instagram Reels", "TikTok",
  "YouTube", "Reddit", "Threads", "3Cat", "Notícies", "Missatges", "Altres".
- reel_identity: if screen_kind is "reel", "story", or "feed", a deterministic lowercase slug in the form
  "<platform>:<@handle-or-outlet>:<2-to-4-core-topic-keywords>" using the exact visible @handle or outlet
  and stable topic words from the persistent title, overlay, or caption (e.g. "tiktok:@creator:salt-water-cure",
  "reels:@handle:tax-reform", "x:@orriols:ripoll-budget", "3cat:casa-de-fusta"); never include transient
  camera details, timestamps, or single spoken subtitle words.
  For "feed" screens (especially X/Twitter), anchor reel_identity as "x:@focal_handle:<2-4-topic-words>"
  to the primary focal tweet most centered and complete in the viewport, ignoring cut-off edge tweets.
  Otherwise "".
- visible_text: when screen_kind is "reel", "story", or "feed", transcribe verbatim (up to 800 chars)
  prominent on-screen text overlays, title banners, text boxes, headlines, subtitles, and captions.
  For "feed" screens (especially X/Twitter and comment drawers) with multiple tweets, replies, or comments,
  prefix each item with "@handle: " on its own line (focal tweet first, followed by quoted tweet,
  embedded meme or image headline, link-card headline, and visible top replies), putting factual
  statements first and ignoring UI chrome (like/repost/comment/view counts, timestamps, Follow buttons,
  navigation tabs, clock/battery); otherwise "".
- IMPORTANT: COMPLETELY IGNORE any Falç app overlay, top iOS notification banner, Dynamic Island pill,
  or floating Picture-in-Picture card containing "Falç", "Verificant", "Escoltant", "Fals", "Cert",
  "Enganyós", "Tuit ·", "Vídeo ·", or "Comentari ·". Never include text or handles from Falç's own
  overlay in visible_text or reel_identity."""


class ClassifiedScreenPayload(BaseModel, extra="forbid"):
    screen_kind: LiveScreenKind
    source_app: str
    reel_identity: str
    visible_text: str


class VisionChoiceMessage(BaseModel):
    content: str


class VisionChoice(BaseModel):
    message: VisionChoiceMessage


class VisionResponse(BaseModel):
    choices: tuple[VisionChoice, ...] = Field(min_length=1)


class GeminiPart(BaseModel):
    text: str


class GeminiContent(BaseModel):
    parts: tuple[GeminiPart, ...] = Field(min_length=1)


class GeminiCandidate(BaseModel):
    content: GeminiContent


class GeminiResponse(BaseModel):
    candidates: tuple[GeminiCandidate, ...] = Field(min_length=1)


def has_frame_changed(previous_jpeg: bytes, current_jpeg: bytes) -> bool:
    if previous_jpeg:
        if previous_jpeg == current_jpeg:
            return False
        max_length = max(len(previous_jpeg), len(current_jpeg))
        size_delta_ratio = abs(len(previous_jpeg) - len(current_jpeg)) / max_length
        if size_delta_ratio >= FRAME_SIZE_CHANGE_RATIO:
            return True
        min_length = min(len(previous_jpeg), len(current_jpeg))
        sampled_positions = range(0, min_length, FRAME_SAMPLE_STRIDE)
        total_samples = 0
        differing_samples = 0
        for position in sampled_positions:
            total_samples += 1
            if previous_jpeg[position] != current_jpeg[position]:
                differing_samples += 1
        if total_samples > 0:
            return (differing_samples / total_samples) >= FRAME_DIFF_THRESHOLD
    return True


def to_screen_classification(classified: ClassifiedScreenPayload) -> ScreenClassification:
    is_content = classified.screen_kind in {
        LiveScreenKind.REEL,
        LiveScreenKind.STORY,
        LiveScreenKind.FEED,
    }
    identity = "-".join(classified.reel_identity.strip().lower().split()) if is_content else ""
    visible_text = classified.visible_text.strip() if is_content else ""
    return ScreenClassification(
        screen_kind=classified.screen_kind,
        reel_identity=identity,
        visible_text=visible_text,
        source_app=classified.source_app.strip(),
    )


def classify_screen_with_gemini(
    jpeg_bytes: bytes,
    *,
    api_key: str,
    model: str = GEMINI_CLASSIFIER_MODEL,
) -> ScreenClassification:
    encoded_image = base64.b64encode(jpeg_bytes).decode("ascii")
    try:
        response = HTTP_CLIENT.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [
                    {
                        "parts": [
                            {"text": CLASSIFIER_PROMPT},
                            {"inline_data": {"mime_type": "image/jpeg", "data": encoded_image}},
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": 0.0,
                    "maxOutputTokens": CLASSIFIER_MAX_OUTPUT_TOKENS,
                    "mediaResolution": GEMINI_MEDIA_RESOLUTION,
                    "responseMimeType": "application/json",
                    "responseSchema": GEMINI_RESPONSE_SCHEMA,
                    "thinkingConfig": {"thinkingBudget": 0},
                },
            },
            timeout=CLASSIFIER_TIMEOUT,
        )
        response.raise_for_status()
        parsed_response = GeminiResponse.model_validate_json(response.content)
        raw_text = parsed_response.candidates[0].content.parts[0].text
        classified = ClassifiedScreenPayload.model_validate_json(raw_text)
    except httpx.HTTPError as error:
        raise FactCheckError("The Gemini screen classification request failed.") from error
    except ValidationError as error:
        raise FactCheckError(
            "Gemini returned an invalid screen classification response."
        ) from error
    return to_screen_classification(classified)


def classify_screen_with_openai(jpeg_bytes: bytes, *, api_key: str) -> ScreenClassification:
    encoded_image = base64.b64encode(jpeg_bytes).decode("ascii")
    try:
        response = HTTP_CLIENT.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": CLASSIFIER_MODEL,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": CLASSIFIER_PROMPT},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{encoded_image}",
                                    "detail": "low",
                                },
                            },
                        ],
                    }
                ],
                "max_completion_tokens": CLASSIFIER_MAX_OUTPUT_TOKENS,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "screen_classification",
                        "strict": True,
                        "schema": ClassifiedScreenPayload.model_json_schema(),
                    },
                },
            },
            timeout=CLASSIFIER_TIMEOUT,
        )
        response.raise_for_status()
        parsed_response = VisionResponse.model_validate_json(response.content)
        classified = ClassifiedScreenPayload.model_validate_json(
            parsed_response.choices[0].message.content
        )
    except httpx.HTTPError as error:
        raise FactCheckError("The OpenAI screen classification request failed.") from error
    except ValidationError as error:
        raise FactCheckError(
            "OpenAI returned an invalid screen classification response."
        ) from error
    return to_screen_classification(classified)
