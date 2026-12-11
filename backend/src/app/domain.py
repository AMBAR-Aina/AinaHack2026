from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Literal


class Verdict(StrEnum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"


class SourceKind(StrEnum):
    TEXT = "text"
    AUDIO = "audio"
    RSS = "rss"


class ScreenApp(StrEnum):
    TWITTER = "twitter"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    BROWSER = "browser"
    OTHER = "other"


class ScreenAction(StrEnum):
    CHECKED = "checked"
    SKIP = "skip"


@dataclass(frozen=True)
class ScreenCandidate:
    id: str
    text: str
    visibility: float
    has_audio: bool


@dataclass(frozen=True)
class SlopAssessment:
    candidate_id: str
    is_slop: bool
    probability: float


@dataclass(frozen=True)
class EvidenceLink:
    title: str
    url: str


@dataclass(frozen=True)
class Claim:
    text: str
    verdict: Verdict
    reason: str
    suggested_rewrite: str
    sources: tuple[EvidenceLink, ...]


@dataclass(frozen=True)
class FactCheck:
    claims: tuple[Claim, ...]


@dataclass(frozen=True)
class ScreenCheckResult:
    action: ScreenAction
    selected_id: str
    chooser_confidence: float
    slop: tuple[SlopAssessment, ...]
    fact_check: FactCheck


@dataclass(frozen=True)
class StoredFactCheck:
    id: str
    input_text: str
    source_kind: SourceKind
    created_at: datetime
    claims: tuple[Claim, ...]


@dataclass(frozen=True)
class AudioRecording:
    content: bytes
    media_type: str


class FactCheckError(Exception):
    pass


class StorageError(Exception):
    pass


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str


@dataclass(frozen=True)
class AuthSession:
    access_token: str
    refresh_token: str
    expires_at: datetime
    user: AuthUser


class AuthenticationError(Exception):
    pass


class LivePlatform(StrEnum):
    IOS = "ios"
    ANDROID = "android"
    WEB = "web"


@dataclass(frozen=True)
class LiveHello:
    platform: LivePlatform
    access_token: str | None


class LiveScreenKind(StrEnum):
    REEL = "reel"
    STORY = "story"
    FEED = "feed"
    MESSAGES = "messages"
    OTHER = "other"


class LiveFrameKind(IntEnum):
    AUDIO = 0x01
    SCREENSHOT = 0x02


@dataclass(frozen=True)
class LiveBinaryFrame:
    kind: LiveFrameKind
    captured_at_ms: int
    payload: bytes


@dataclass(frozen=True)
class ScreenClassification:
    screen_kind: LiveScreenKind
    reel_identity: str
    visible_text: str
    source_app: str = ""


@dataclass(frozen=True)
class HiddenDisplay:
    state: Literal["hidden"] = "hidden"


@dataclass(frozen=True)
class ListeningDisplay:
    state: Literal["listening"] = "listening"


@dataclass(frozen=True)
class VerdictDisplay:
    verdict: Verdict
    claim: str
    reason: str
    state: Literal["verdict"] = "verdict"


type LiveDisplay = HiddenDisplay | ListeningDisplay | VerdictDisplay


class LiveProtocolError(Exception):
    pass
