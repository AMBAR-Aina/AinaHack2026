from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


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
