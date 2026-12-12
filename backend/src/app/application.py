import logging
import re
import threading
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal

from .domain import (
    AnalyticsAnswer,
    AnalyticsPanel,
    AnalyticsQuery,
    AnalyticsResult,
    AskedQuestion,
    AudioRecording,
    Claim,
    ClaimToExplain,
    ClaimTopic,
    EmptyQuestionError,
    EvidenceLink,
    EvidenceSnippet,
    Explanation,
    FactCheck,
    FactCheckError,
    NoEvidencePolicy,
    PipelineConfig,
    ResponseLanguage,
    SourceKind,
    SourcePageError,
    StoredFactCheck,
    TextTriage,
    Verdict,
    chart_kind,
    prefilter_snippets,
    rank_sources_by_trust,
)

LOGGER = logging.getLogger(__name__)
FACT_CHECK_CACHE_TTL = timedelta(minutes=30)
FACT_CHECK_CACHE_MAX_ITEMS = 512
FACT_CHECK_CACHE_VERSION: Literal["v2"] = "v2"
MILLISECONDS_PER_SECOND = 1000.0


class FactCheckChannelName(StrEnum):
    TEXT = "text"
    AUDIO = "audio"
    LIVE = "live"


type FactCheckEngine = Literal["openai", "gemini", "bsc"]
type FactCheckStore = Callable[[str, SourceKind, FactCheck, datetime], StoredFactCheck]
type BackgroundFactCheckSaver = Callable[[str, SourceKind, FactCheck, datetime], None]
type FactCheckProvider = tuple[str, Callable[[str], FactCheck]]
type FactCheckProviderFactory = Callable[[str], tuple[FactCheckProvider, ...]]
type AnalyticsRunner = Callable[[AnalyticsQuery, datetime], AnalyticsResult]
type QuestionRecorder = Callable[[str, AnalyticsQuery, datetime], None]


@dataclass(frozen=True)
class FactCheckOptions:
    engine: FactCheckEngine = "openai"
    use_rss_context: bool = True
    fast: bool = False
    response_language: ResponseLanguage = "match"
    include_triage: bool = True


DEFAULT_FACT_CHECK_OPTIONS = FactCheckOptions()


@dataclass(frozen=True)
class NoPersistence:
    pass


NO_PERSISTENCE = NoPersistence()


@dataclass(frozen=True)
class SyncPersistence:
    store: FactCheckStore


@dataclass(frozen=True)
class BackgroundPersistence:
    save: BackgroundFactCheckSaver
    claims_only: bool = True


type PersistencePolicy = NoPersistence | SyncPersistence | BackgroundPersistence


@dataclass(frozen=True)
class FactCheckChannelRequest:
    channel: FactCheckChannelName
    text: str
    source_kind: SourceKind
    options: FactCheckOptions = DEFAULT_FACT_CHECK_OPTIONS
    persistence: PersistencePolicy = NO_PERSISTENCE


@dataclass(frozen=True)
class FactCheckChannelResult:
    fact_check: FactCheck
    cache_hit: bool
    elapsed_ms: float
    persisted: bool


@dataclass(frozen=True)
class FactCheckCacheKey:
    version: Literal["v2"]
    engine: FactCheckEngine
    fast: bool
    use_rss_context: bool
    include_triage: bool
    response_language: ResponseLanguage
    stripped_text: str


@dataclass
class InFlightFactCheck:
    done: threading.Event = field(default_factory=threading.Event)
    result: FactCheck | None = None
    error: FactCheckError | None = None


def run_with_failover[InputT, OutputT](
    providers: tuple[tuple[str, Callable[[InputT], OutputT]], ...],
    payload: InputT,
    *,
    stage: str,
) -> OutputT:
    if not providers:
        raise FactCheckError(f"No providers configured for {stage}.")
    last_error: FactCheckError | None = None
    for index, (provider_name, handler) in enumerate(providers):
        try:
            return handler(payload)
        except FactCheckError as error:
            last_error = error
            if index + 1 < len(providers):
                LOGGER.warning(
                    "%s provider %s failed, failing over to %s: %s",
                    stage,
                    provider_name,
                    providers[index + 1][0],
                    error,
                )
    if last_error is not None:
        raise last_error
    raise FactCheckError(f"All providers failed for {stage}.")


SMART_PUNCTUATION_MAP: dict[str, str] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u0060": "'",
    "\u00b4": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u201f": '"',
    "\u00ab": '"',
    "\u00bb": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2026": "...",
    "\u00a0": " ",
}
SENTENCE_PATTERN = re.compile(r"[^.!?\n]+[.!?]*")
WORD_PATTERN = re.compile(r"\w+")
MIN_PARAPHRASE_WORDS = 3
MIN_PARAPHRASE_WORD_SHARE = 0.75
MIN_PAGE_QUOTE_WORD_SHARE = 0.6
MAX_PAGE_QUOTE_CHARS = 280
SURROUNDING_QUOTE_CHARS = "\"'\u00ab\u00bb\u201c\u201d\u2018\u2019"


def fold_with_index_map(text: str, *, alnum_only: bool) -> tuple[str, tuple[int, ...]]:
    folded_chars: list[str] = []
    index_map: list[int] = []
    previous_was_space = True
    for original_index, raw_char in enumerate(text):
        mapped = SMART_PUNCTUATION_MAP.get(raw_char, raw_char)
        decomposed = unicodedata.normalize("NFKD", mapped)
        for piece in decomposed:
            if not unicodedata.combining(piece):
                for lowered in piece.casefold():
                    if alnum_only:
                        if lowered.isalnum():
                            folded_chars.append(lowered)
                            index_map.append(original_index)
                    elif lowered.isspace():
                        if not previous_was_space:
                            folded_chars.append(" ")
                            index_map.append(original_index)
                            previous_was_space = True
                    else:
                        folded_chars.append(lowered)
                        index_map.append(original_index)
                        previous_was_space = False
    while folded_chars and folded_chars[-1] == " ":
        folded_chars.pop()
        index_map.pop()
    return "".join(folded_chars), tuple(index_map)


def find_boundary_aligned_span(
    source_text: str,
    folded_source: str,
    index_map: tuple[int, ...],
    folded_claim: str,
) -> str | None:
    if folded_claim:
        check_start = folded_claim[0].isalnum()
        check_end = folded_claim[-1].isalnum()
        search_from = 0
        while True:
            position = folded_source.find(folded_claim, search_from)
            if position == -1:
                break
            original_start = index_map[position]
            original_end = index_map[position + len(folded_claim) - 1] + 1
            starts_ok = (
                not check_start
                or original_start == 0
                or not source_text[original_start - 1].isalnum()
            )
            ends_ok = (
                not check_end
                or original_end == len(source_text)
                or not source_text[original_end].isalnum()
            )
            if starts_ok and ends_ok:
                candidate = source_text[original_start:original_end].strip()
                if candidate and candidate in source_text:
                    return candidate
            search_from = position + 1
    return None


def find_exact_boundary_span(source_text: str, candidate_text: str) -> str | None:
    if candidate_text:
        check_start = candidate_text[0].isalnum()
        check_end = candidate_text[-1].isalnum()
        search_from = 0
        while True:
            position = source_text.find(candidate_text, search_from)
            if position == -1:
                break
            end_position = position + len(candidate_text)
            starts_ok = not check_start or position == 0 or not source_text[position - 1].isalnum()
            ends_ok = (
                not check_end
                or end_position == len(source_text)
                or not source_text[end_position].isalnum()
            )
            if starts_ok and ends_ok:
                return candidate_text
            search_from = position + 1
    return None


def folded_words(text: str) -> set[str]:
    folded, _index_map = fold_with_index_map(text, alnum_only=False)
    return set(WORD_PATTERN.findall(folded))


def find_paraphrased_sentence(
    source_text: str,
    claim_text: str,
    *,
    min_word_share: float = MIN_PARAPHRASE_WORD_SHARE,
    max_sentence_chars: int | None = None,
) -> str | None:
    claim_words = folded_words(claim_text)
    if len(claim_words) >= MIN_PARAPHRASE_WORDS:
        sentences: list[str] = SENTENCE_PATTERN.findall(source_text)
        scored_sentences = [
            (len(claim_words & folded_words(sentence)) / len(claim_words), sentence.strip())
            for sentence in sentences
            if sentence.strip()
            and (max_sentence_chars is None or len(sentence.strip()) <= max_sentence_chars)
        ]
        if scored_sentences:
            word_share, sentence = max(scored_sentences)
            if word_share >= min_word_share:
                return sentence
    return None


def align_claim_quote(source_text: str, claim_text: str) -> str | None:
    stripped_claim = claim_text.strip()
    if stripped_claim:
        exact_match = find_exact_boundary_span(source_text, stripped_claim)
        if exact_match is not None:
            return exact_match
        unquoted_claim = stripped_claim.strip(SURROUNDING_QUOTE_CHARS).strip()
        unquoted_match = find_exact_boundary_span(source_text, unquoted_claim)
        if unquoted_match is not None:
            return unquoted_match
        folded_source, folded_map = fold_with_index_map(source_text, alnum_only=False)
        folded_claim, _claim_map = fold_with_index_map(stripped_claim, alnum_only=False)
        folded_match = find_boundary_aligned_span(
            source_text,
            folded_source,
            folded_map,
            folded_claim,
        )
        if folded_match is not None:
            return folded_match
        alnum_source, alnum_map = fold_with_index_map(source_text, alnum_only=True)
        alnum_claim, _alnum_claim_map = fold_with_index_map(stripped_claim, alnum_only=True)
        alnum_match = find_boundary_aligned_span(
            source_text,
            alnum_source,
            alnum_map,
            alnum_claim,
        )
        if alnum_match is not None:
            return alnum_match
        return find_paraphrased_sentence(source_text, stripped_claim)
    return None


@dataclass(frozen=True)
class StagedEngine:
    triage: Callable[[str], TextTriage]
    extract_claims: Callable[[str], tuple[str, ...]]
    load_rss_evidence: Callable[[], tuple[EvidenceSnippet, ...]]
    search_web: Callable[[tuple[str, ...], ClaimTopic], tuple[tuple[EvidenceSnippet, ...], ...]]
    select_evidence: Callable[[str, tuple[EvidenceSnippet, ...]], tuple[EvidenceSnippet, ...]]
    judge: Callable[[str, tuple[EvidenceSnippet, ...]], Verdict]
    explain: Callable[[ClaimToExplain], Explanation]


def check_staged_claim(
    source_text: str,
    claim_text: str,
    candidates: tuple[EvidenceSnippet, ...],
    *,
    engine: StagedEngine,
    pipeline: PipelineConfig,
) -> Claim | None:
    evidence = engine.select_evidence(claim_text, candidates)[: pipeline.max_sources_per_claim]
    if evidence or pipeline.no_evidence == NoEvidencePolicy.AMBER:
        verdict = engine.judge(claim_text, evidence) if evidence else Verdict.AMBER
        explanation = engine.explain(
            ClaimToExplain(
                source_text=source_text,
                claim_text=claim_text,
                verdict=verdict,
                evidence=evidence,
            )
        )
        return Claim(
            text=claim_text,
            catalan_text=claim_text,
            verdict=verdict,
            reason=explanation.reason,
            suggested_rewrite=explanation.suggested_rewrite,
            sources=tuple(EvidenceLink(title=item.title, url=item.url) for item in evidence),
        )
    return None


def run_staged_fact_check(
    text: str,
    *,
    engine: StagedEngine,
    pipeline: PipelineConfig,
    include_triage: bool,
) -> FactCheck:
    triage = engine.triage(text)
    if triage.is_verifiable:
        claim_texts = engine.extract_claims(text)[: pipeline.max_claims]
        if claim_texts:
            rss_evidence = engine.load_rss_evidence()
            web_evidence = engine.search_web(claim_texts, triage.topic)
            with ThreadPoolExecutor(max_workers=len(claim_texts)) as executor:
                checked = tuple(
                    executor.map(
                        lambda claim_text, web: check_staged_claim(
                            text,
                            claim_text,
                            (*web, *prefilter_snippets(claim_text, rss_evidence)),
                            engine=engine,
                            pipeline=pipeline,
                        ),
                        claim_texts,
                        web_evidence,
                    )
                )
            claims = tuple(
                replace(claim, sources=rank_sources_by_trust(claim.sources, triage.topic))
                for claim in checked
                if claim is not None
            )
            if claims and include_triage:
                return FactCheck(
                    claims=claims,
                    topic=triage.topic,
                    danger_level=triage.danger_level,
                    danger_score=triage.danger_score,
                )
            return FactCheck(claims=claims)
    return FactCheck(claims=())


def find_page_quote(page_text: str, quote: str) -> str:
    folded_page, page_index_map = fold_with_index_map(page_text, alnum_only=False)
    folded_quote, _quote_index_map = fold_with_index_map(quote.strip(), alnum_only=False)
    page_quote = find_boundary_aligned_span(
        page_text, folded_page, page_index_map, folded_quote
    ) or find_paraphrased_sentence(
        page_text,
        quote,
        min_word_share=MIN_PAGE_QUOTE_WORD_SHARE,
        max_sentence_chars=MAX_PAGE_QUOTE_CHARS,
    )
    return " ".join((page_quote or "").split())


def confirm_source_quote(source: EvidenceLink, read_page: Callable[[str], str]) -> EvidenceLink:
    page_quote = ""
    if source.quote.strip():
        try:
            page_text = read_page(source.url)
        except SourcePageError as error:
            LOGGER.info("source_quote unconfirmed: %s", error)
        else:
            page_quote = find_page_quote(page_text, source.quote)
    return replace(source, quote=page_quote)


def confirm_source_quotes(fact_check: FactCheck, read_page: Callable[[str], str]) -> FactCheck:
    sources = [source for claim in fact_check.claims for source in claim.sources]
    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as executor:
        confirmed = iter(
            tuple(executor.map(lambda source: confirm_source_quote(source, read_page), sources))
        )
    return replace(
        fact_check,
        claims=tuple(
            replace(claim, sources=tuple(next(confirmed) for _source in claim.sources))
            for claim in fact_check.claims
        ),
    )


def apply_pipeline_limits(fact_check: FactCheck, pipeline: PipelineConfig) -> FactCheck:
    return replace(
        fact_check,
        claims=tuple(
            replace(claim, sources=claim.sources[: pipeline.max_sources_per_claim])
            for claim in fact_check.claims[: pipeline.max_claims]
        ),
    )


def check_facts(text: str, fact_checker: Callable[[str], FactCheck]) -> FactCheck:
    result = fact_checker(text)
    aligned_claims: list[Claim] = []
    for claim in result.claims:
        aligned_text = align_claim_quote(text, claim.text)
        if aligned_text is None:
            raise FactCheckError("The fact checker returned a claim not quoted from the input.")
        if aligned_text == claim.text:
            aligned_claims.append(claim)
        else:
            aligned_claims.append(replace(claim, text=aligned_text))
    return replace(result, claims=tuple(aligned_claims))


def make_fact_check_cache_key(options: FactCheckOptions, stripped_text: str) -> FactCheckCacheKey:
    return FactCheckCacheKey(
        version=FACT_CHECK_CACHE_VERSION,
        engine=options.engine,
        fast=options.fast,
        use_rss_context=options.use_rss_context,
        include_triage=options.include_triage,
        response_language=options.response_language,
        stripped_text=stripped_text,
    )


def wrap_aligned_provider(handler: Callable[[str], FactCheck]) -> Callable[[str], FactCheck]:
    def run(value: str) -> FactCheck:
        return check_facts(value, handler)

    return run


def run_fact_check_providers(
    providers: tuple[FactCheckProvider, ...],
    text: str,
) -> FactCheck:
    aligned_providers = tuple(
        (provider_name, wrap_aligned_provider(handler)) for provider_name, handler in providers
    )
    return run_with_failover(aligned_providers, text, stage="fact_check")


def persist_channel_result(
    request: FactCheckChannelRequest,
    *,
    fact_check: FactCheck,
    cache_hit: bool,
    now: datetime,
) -> bool:
    if not cache_hit:
        policy = request.persistence
        if isinstance(policy, SyncPersistence):
            policy.store(request.text, request.source_kind, fact_check, now)
            return True
        if isinstance(policy, BackgroundPersistence) and (
            not policy.claims_only or bool(fact_check.claims)
        ):
            policy.save(request.text, request.source_kind, fact_check, now)
            return True
    return False


class FactCheckChannel:
    def __init__(
        self,
        *,
        cache_ttl: timedelta = FACT_CHECK_CACHE_TTL,
        cache_max_items: int = FACT_CHECK_CACHE_MAX_ITEMS,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._cache_ttl = cache_ttl
        self._cache_max_items = cache_max_items
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: dict[FactCheckCacheKey, tuple[datetime, FactCheck]] = {}
        self._in_flight: dict[FactCheckCacheKey, InFlightFactCheck] = {}

    def _get_cached(self, key: FactCheckCacheKey, now: datetime) -> FactCheck | None:
        entry = self._cache.get(key)
        if entry is not None:
            cached_at, fact_check = entry
            if now - cached_at < self._cache_ttl:
                return fact_check
            self._cache.pop(key, None)
        return None

    def _put_cached(self, key: FactCheckCacheKey, fact_check: FactCheck, now: datetime) -> None:
        if len(self._cache) >= self._cache_max_items:
            oldest_key = min(self._cache, key=lambda item: self._cache[item][0])
            self._cache.pop(oldest_key, None)
        self._cache[key] = (now, fact_check)

    def _run_single_flight(
        self,
        stripped_text: str,
        options: FactCheckOptions,
        build_providers: FactCheckProviderFactory,
        now: datetime,
    ) -> tuple[FactCheck, bool]:
        cache_key = make_fact_check_cache_key(options, stripped_text)
        flight: InFlightFactCheck | None = None
        existing: InFlightFactCheck | None = None
        with self._lock:
            cached = self._get_cached(cache_key, now)
            if cached is not None:
                return cached, True
            existing = self._in_flight.get(cache_key)
            if existing is None:
                flight = InFlightFactCheck()
                self._in_flight[cache_key] = flight
        if existing is not None:
            existing.done.wait()
            if existing.error is not None:
                raise existing.error
            if existing.result is not None:
                return existing.result, True
            raise FactCheckError("In-flight fact check did not produce a result.")
        if flight is not None:
            try:
                providers = build_providers(stripped_text)
                result = run_fact_check_providers(providers, stripped_text)
            except FactCheckError as error:
                flight.error = error
                raise
            else:
                completed_at = self._clock()
                with self._lock:
                    self._put_cached(cache_key, result, completed_at)
                flight.result = result
                return result, False
            finally:
                with self._lock:
                    self._in_flight.pop(cache_key, None)
                flight.done.set()
        raise FactCheckError("Fact check single-flight state was not initialized.")

    def check(
        self,
        request: FactCheckChannelRequest,
        build_providers: FactCheckProviderFactory,
    ) -> FactCheckChannelResult:
        started_at = time.perf_counter()
        now = self._clock()
        stripped_text = request.text.strip()
        if stripped_text:
            fact_check, cache_hit = self._run_single_flight(
                stripped_text,
                request.options,
                build_providers,
                now,
            )
            persisted = persist_channel_result(
                request,
                fact_check=fact_check,
                cache_hit=cache_hit,
                now=now,
            )
        else:
            fact_check = FactCheck(claims=())
            cache_hit = True
            persisted = False
        elapsed_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
        LOGGER.info(
            "fact_check channel=%s source=%s engine=%s fast=%s cache_hit=%s persisted=%s claims=%d total_ms=%.1f",
            request.channel.value,
            request.source_kind.value,
            request.options.engine,
            request.options.fast,
            cache_hit,
            persisted,
            len(fact_check.claims),
            elapsed_ms,
        )
        return FactCheckChannelResult(
            fact_check=fact_check,
            cache_hit=cache_hit,
            elapsed_ms=elapsed_ms,
            persisted=persisted,
        )

    def check_audio(
        self,
        audio: AudioRecording,
        *,
        transcribe: Callable[[AudioRecording], str],
        request: FactCheckChannelRequest,
        build_providers: FactCheckProviderFactory,
    ) -> FactCheckChannelResult:
        transcript = transcribe(audio)
        return self.check(
            replace(request, text=transcript, source_kind=SourceKind.AUDIO),
            build_providers,
        )


def fetch_recent_fact_checks(
    limit: int,
    load: Callable[[int], tuple[StoredFactCheck, ...]],
) -> tuple[StoredFactCheck, ...]:
    return load(limit)


def build_analytics_panel(
    query: AnalyticsQuery, run: AnalyticsRunner, now: datetime
) -> AnalyticsPanel:
    result = run(query, now)
    return AnalyticsPanel(
        query=query, chart=chart_kind(query), sql=result.sql, points=result.points
    )


def build_analytics_dashboard(
    queries: tuple[AnalyticsQuery, ...], run: AnalyticsRunner
) -> tuple[AnalyticsPanel, ...]:
    now = datetime.now(UTC)
    with ThreadPoolExecutor(max_workers=len(queries)) as executor:
        return tuple(executor.map(lambda query: build_analytics_panel(query, run, now), queries))


def answer_analytics_question(
    question: str,
    plan: Callable[[str], AnalyticsQuery],
    run: AnalyticsRunner,
    record: QuestionRecorder,
) -> AnalyticsAnswer:
    now = datetime.now(UTC)
    query = plan(question)
    answer = AnalyticsAnswer(question=question, panel=build_analytics_panel(query, run, now))
    record(question, query, now)
    return answer


def answer_spoken_analytics_question(
    audio: AudioRecording,
    transcribe: Callable[[AudioRecording], str],
    plan: Callable[[str], AnalyticsQuery],
    run: AnalyticsRunner,
    record: QuestionRecorder,
) -> AnalyticsAnswer:
    question = transcribe(audio).strip()
    if question:
        return answer_analytics_question(question, plan, run, record)
    raise EmptyQuestionError("No question was heard in the recording.")


def reopen_analytics_question(asked: AskedQuestion, run: AnalyticsRunner) -> AnalyticsAnswer:
    now = datetime.now(UTC)
    return AnalyticsAnswer(
        question=asked.question, panel=build_analytics_panel(asked.query, run, now)
    )
