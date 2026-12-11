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
