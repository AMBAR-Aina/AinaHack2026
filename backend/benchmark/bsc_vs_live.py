import argparse
import json
import mimetypes
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Annotated, Literal
from unittest.mock import patch

from app import api, bsc_client, openai_fact_checker, typesafe_jev
from app.application import FactCheckOptions, run_fact_check_providers
from app.domain import AudioRecording, FactCheck, FactCheckError, Verdict
from app.elevenlabs_transcription import transcribe_with_elevenlabs
from pydantic import BaseModel, Field, TypeAdapter

DEFAULT_CLAIMS_PATH = Path(__file__).with_name("claims.json")
MILLISECONDS_PER_SECOND = 1000.0
PERCENT = 100.0
OPENAI_STAGES: dict[str, str] = {
    "claim_extraction": "extract claims",
    "web_evidence": "web search evidence",
    "claim_explanation": "explain reason",
    "fact_check": "check (one call)",
}
VERDICT_SEVERITY: dict[str, int] = {"none": 0, "green": 1, "amber": 2, "red": 3}

type ExpectedVerdict = Literal["green", "amber", "red", "none"]
type EngineName = Literal["live", "bsc"]


class BenchmarkItem(BaseModel, extra="forbid"):
    id: Annotated[str, Field(min_length=1)]
    text: str = ""
    audio: str = ""
    expected: ExpectedVerdict


class ResponseFormat(BaseModel):
    name: str


class ResponseText(BaseModel):
    format: ResponseFormat


@dataclass(frozen=True)
class Engine:
    name: EngineName
    options: FactCheckOptions
    transcribe: Callable[[AudioRecording], str]


@dataclass(frozen=True)
class StageTiming:
    stage: str
    model: str
    elapsed_ms: float


@dataclass(frozen=True)
class EngineRun:
    engine: EngineName
    item_id: str
    run_index: int
    total_ms: float
    stages: tuple[StageTiming, ...]
    transcript: str
    fact_check: FactCheck | None
    error: str


class StageRecorder:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timings: list[StageTiming] = []

    def record(self, stage: str, model: str, started_at: float) -> None:
        elapsed_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
        with self._lock:
            self._timings.append(StageTiming(stage=stage, model=model, elapsed_ms=elapsed_ms))

    def drain(self) -> tuple[StageTiming, ...]:
        with self._lock:
            timings = tuple(self._timings)
            self._timings.clear()
        return timings

    def timed[**P, R](self, stage: str, function: Callable[P, R]) -> Callable[P, R]:
        def run(*args: P.args, **kwargs: P.kwargs) -> R:
            started_at = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                self.record(stage, str(kwargs["model"]), started_at)

        return run


@dataclass(frozen=True)
class BenchmarkContext:
    settings: api.Settings
    recorder: StageRecorder
    audio_root: Path


@contextmanager
def instrument_pipelines(recorder: StageRecorder) -> Iterator[None]:
    original_post_to_openai = openai_fact_checker.post_to_openai
    original_ask_jev = typesafe_jev.ask_jev

    def timed_post_to_openai(
        body: dict[str, object], *, api_key: str
    ) -> openai_fact_checker.OpenAIResponse:
        stage = OPENAI_STAGES[ResponseText.model_validate(body["text"]).format.name]
        if stage == "check (one call)" and "tools" in body:
            stage = "check (one call) + web search"
        started_at = time.perf_counter()
        try:
            return original_post_to_openai(body, api_key=api_key)
        finally:
            recorder.record(stage, str(body["model"]), started_at)

    def timed_ask_jev(
        request: typesafe_jev.SystemOneRequest, *, config: typesafe_jev.JevConfig
    ) -> dict[str, typesafe_jev.Answer]:
        stage = "select evidence"
        if "verifiable" in request.questions:
            stage = "triage"
        if "verdict" in request.questions:
            stage = "verdict"
        started_at = time.perf_counter()
        try:
            return original_ask_jev(request, config=config)
        finally:
            recorder.record(stage, request.model, started_at)

    bsc_stages: tuple[tuple[ModuleType, str, str], ...] = (
        (api, "triage_text_with_catdecide", "triage"),
        (api, "extract_claims", "extract claims"),
        (bsc_client, "rerank_texts", "select evidence"),
        (api, "judge_claim_with_catdecide", "verdict"),
        (api, "explain_claim", "explain reason"),
    )
    with ExitStack() as stack:
        stack.enter_context(
            patch.object(openai_fact_checker, "post_to_openai", timed_post_to_openai)
        )
        stack.enter_context(patch.object(typesafe_jev, "ask_jev", timed_ask_jev))
        for module, attribute, stage in bsc_stages:
            original = getattr(module, attribute)
            stack.enter_context(patch.object(module, attribute, recorder.timed(stage, original)))
        yield


def build_engines(settings: api.Settings) -> tuple[Engine, Engine]:
    elevenlabs_key = settings.elevenlabs_api_key.get_secret_value()
    live = Engine(
        name="live",
        options=FactCheckOptions(
            engine="openai", use_rss_context=True, fast=True, response_language="ca"
        ),
        transcribe=lambda audio: transcribe_with_elevenlabs(audio, api_key=elevenlabs_key),
    )
    bsc = Engine(
        name="bsc",
        options=FactCheckOptions(engine="bsc", use_rss_context=True, response_language="ca"),
        transcribe=lambda audio: bsc_client.transcribe_with_bsc(
            audio, config=api.get_bsc_config(settings), model="whisper-large-v3-ca"
        ),
    )
    return live, bsc


def stt_model(engine: EngineName) -> str:
    return "scribe_v2" if engine == "live" else "whisper-large-v3-ca"


def read_audio(path: Path) -> AudioRecording:
    media_type, _encoding = mimetypes.guess_type(path.name)
    return AudioRecording(
        content=path.read_bytes(), media_type=media_type or "application/octet-stream"
    )


def run_engine(
    engine: Engine,
    item: BenchmarkItem,
    *,
    run_index: int,
    context: BenchmarkContext,
) -> EngineRun:
    recorder = context.recorder
    recorder.drain()
    started_at = time.perf_counter()
    transcript = item.text
    fact_check: FactCheck | None = None
    error = ""
    try:
        if item.audio:
            stt_started_at = time.perf_counter()
            transcript = engine.transcribe(read_audio(context.audio_root / item.audio))
            recorder.record("speech to text", stt_model(engine.name), stt_started_at)
        providers = api.build_fact_check_providers(context.settings, engine.options)(transcript)
        fact_check = run_fact_check_providers(providers[:1], transcript.strip())
    except FactCheckError as failure:
        error = f"{failure}: {failure.__cause__!r}" if failure.__cause__ else str(failure)
    total_ms = (time.perf_counter() - started_at) * MILLISECONDS_PER_SECOND
    return EngineRun(
        engine=engine.name,
        item_id=item.id,
        run_index=run_index,
        total_ms=total_ms,
        stages=recorder.drain(),
        transcript=transcript,
        fact_check=fact_check,
        error=error,
    )


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(fraction * (len(ordered) - 1)))]


def format_latency_row(label: str, values: list[float]) -> str:
    mean = sum(values) / len(values)
    p50 = percentile(values, 0.5)
    p95 = percentile(values, 0.95)
    return f"| {label} | {len(values)} | {p50:.0f} | {p95:.0f} | {mean:.0f} |"


def overall_verdict(fact_check: FactCheck) -> str:
    verdicts = [claim.verdict.value for claim in fact_check.claims] or ["none"]
    return max(verdicts, key=lambda verdict: VERDICT_SEVERITY[verdict])


def is_correct(expected: ExpectedVerdict, run: EngineRun) -> bool:
    return run.fact_check is not None and overall_verdict(run.fact_check) == expected


def is_false_claim_caught(expected: ExpectedVerdict, run: EngineRun) -> bool:
    return (
        expected == "red"
        and run.fact_check is not None
        and any(claim.verdict == Verdict.RED for claim in run.fact_check.claims)
    )


def latency_section(runs: list[EngineRun], engines: tuple[EngineName, ...]) -> list[str]:
    lines = [
        "## End-to-end latency (ms)",
        "",
        "| Engine | Runs | p50 | p95 | Mean |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    p50_by_engine: dict[EngineName, float] = {}
    for engine in engines:
        totals = [run.total_ms for run in runs if run.engine == engine and not run.error]
        if totals:
            lines.append(format_latency_row(engine, totals))
            p50_by_engine[engine] = percentile(totals, 0.5)
    if "live" in p50_by_engine and "bsc" in p50_by_engine:
        live_p50, bsc_p50 = p50_by_engine["live"], p50_by_engine["bsc"]
        lines += ["", f"BSC p50 is {bsc_p50 / live_p50:.2f}x the live p50."]
    errors = {
        engine: sum(1 for run in runs if run.engine == engine and run.error) for engine in engines
    }
    lines += ["", "Errors: " + ", ".join(f"{engine} {count}" for engine, count in errors.items())]
    return lines


def stage_section(runs: list[EngineRun], engines: tuple[EngineName, ...]) -> list[str]:
    lines = [
        "## Latency per component (ms)",
        "",
        "Evidence, verdict and reason run in parallel per claim, so stages overlap in wall time.",
        "",
        "| Engine | Stage | Model | Calls | p50 | p95 | Mean | Share of call time |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for engine in engines:
        timings = [stage for run in runs if run.engine == engine for stage in run.stages]
        engine_total = sum(stage.elapsed_ms for stage in timings)
        keys = tuple(dict.fromkeys((stage.stage, stage.model) for stage in timings))
        for stage_name, model in keys:
            values = [
                stage.elapsed_ms
                for stage in timings
                if (stage.stage, stage.model) == (stage_name, model)
            ]
            share = sum(values) / engine_total * PERCENT
            row = format_latency_row(f"{engine} | {stage_name} | `{model}`", values)
            lines.append(f"{row} {share:.0f}% |")
    return lines


def accuracy_section(
    items: tuple[BenchmarkItem, ...],
    first_runs: dict[tuple[EngineName, str], EngineRun],
    engines: tuple[EngineName, ...],
) -> list[str]:
    false_items = [item for item in items if item.expected == "red"]
    no_claim_items = [item for item in items if item.expected == "none"]
    lines = [
        "## Verdicts against the claim set",
        "",
        "Item verdict = the most severe claim verdict (red > amber > green), or none.",
        "",
        "| Engine | Exact item verdict | False claims caught (red) | Quiet on no-claim text | Claims flagged | With evidence |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for engine in engines:
        runs = [first_runs[(engine, item.id)] for item in items]
        exact = sum(
            1 for item, run in zip(items, runs, strict=True) if is_correct(item.expected, run)
        )
        caught = sum(
            1 for item in false_items if is_false_claim_caught("red", first_runs[(engine, item.id)])
        )
        quiet = sum(
            1 for item in no_claim_items if is_correct("none", first_runs[(engine, item.id)])
        )
        claims = [claim for run in runs if run.fact_check for claim in run.fact_check.claims]
        sourced = sum(1 for claim in claims if claim.sources)
        lines.append(
            f"| {engine} | {exact}/{len(items)} | {caught}/{len(false_items)} | "
            f"{quiet}/{len(no_claim_items)} | {len(claims)} | {sourced}/{len(claims)} |"
        )
    return lines


def describe_run(run: EngineRun) -> list[str]:
    if run.error:
        return [f"- **{run.engine}** ({run.total_ms:.0f} ms): error: {run.error}"]
    if run.fact_check is None or not run.fact_check.claims:
        return [f"- **{run.engine}** ({run.total_ms:.0f} ms): no claims flagged"]
    fact_check = run.fact_check
    lines = [
        f"- **{run.engine}** ({run.total_ms:.0f} ms), topic {fact_check.topic.value}, "
        f"danger {fact_check.danger_level.value} ({fact_check.danger_score})"
    ]
    for claim in fact_check.claims:
        lines.append(f"  - {claim.verdict.value.upper()}: «{claim.text}»")
        lines.append(f"    - Reason: {claim.reason}")
        if claim.suggested_rewrite:
            lines.append(f"    - Rewrite: {claim.suggested_rewrite}")
        lines.extend(f"    - Evidence: [{source.title}]({source.url})" for source in claim.sources)
        if not claim.sources:
            lines.append("    - Evidence: none")
    return lines


def items_section(
    items: tuple[BenchmarkItem, ...],
    first_runs: dict[tuple[EngineName, str], EngineRun],
    engines: tuple[EngineName, ...],
) -> list[str]:
    lines = ["## Claims and evidence per item"]
    for item in items:
        marks = " ".join(
            f"{engine} {'✓' if is_correct(item.expected, first_runs[(engine, item.id)]) else '✗'}"
            for engine in engines
        )
        lines += ["", f"### {item.id}: expected {item.expected} ({marks})", ""]
        for engine in engines:
            run = first_runs[(engine, item.id)]
            if item.audio:
                lines.append(f"- **{engine}** transcript: {run.transcript}")
            lines.extend(describe_run(run))
    return lines


def build_report(
    items: tuple[BenchmarkItem, ...], runs: list[EngineRun], engines: tuple[EngineName, ...]
) -> str:
    first_runs = {(run.engine, run.item_id): run for run in runs if run.run_index == 0}
    sections = (
        [f"# Live vs BSC benchmark, {datetime.now(UTC):%Y-%m-%d %H:%M} UTC"],
        latency_section(runs, engines),
        stage_section(runs, engines),
        accuracy_section(items, first_runs, engines),
        items_section(items, first_runs, engines),
    )
    return "\n\n".join("\n".join(section) for section in sections) + "\n"


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark the live (OpenAI) fact-check stack against the BSC AINA stack."
    )
    parser.add_argument("--claims", type=Path, default=DEFAULT_CLAIMS_PATH)
    parser.add_argument("--runs", type=int, default=1, help="Runs per item, for latency spread.")
    parser.add_argument("--engines", nargs="+", choices=("live", "bsc"), default=["live", "bsc"])
    parser.add_argument("--only", nargs="*", default=[], help="Item ids to run.")
    parser.add_argument("--report", type=Path, default=Path("bsc_vs_live.md"))
    parser.add_argument("--raw", type=Path, default=Path("bsc_vs_live.json"))
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    claims_path: Path = arguments.claims
    all_items = TypeAdapter(tuple[BenchmarkItem, ...]).validate_json(claims_path.read_bytes())
    only: list[str] = arguments.only
    items = tuple(item for item in all_items if not only or item.id in only)
    settings = api.Settings()
    engines_by_name = {engine.name: engine for engine in build_engines(settings)}
    engine_names: tuple[EngineName, ...] = tuple(arguments.engines)
    recorder = StageRecorder()
    context = BenchmarkContext(settings=settings, recorder=recorder, audio_root=claims_path.parent)
    api.refresh_news_cache(datetime.now(UTC))
    runs: list[EngineRun] = []
    with instrument_pipelines(recorder):
        for run_index in range(arguments.runs):
            for item in items:
                order = engine_names if (run_index % 2 == 0) else engine_names[::-1]
                for name in order:
                    run = run_engine(
                        engines_by_name[name],
                        item,
                        run_index=run_index,
                        context=context,
                    )
                    runs.append(run)
                    status = run.error or (
                        f"{len(run.fact_check.claims)} claims" if run.fact_check else ""
                    )
                    sys.stderr.write(
                        f"run {run_index} {item.id} {name}: {run.total_ms:.0f} ms, {status}\n"
                    )
    report_path: Path = arguments.report
    raw_path: Path = arguments.raw
    report_path.write_text(build_report(items, runs, engine_names), encoding="utf-8")
    raw_path.write_text(
        json.dumps([asdict(run) for run in runs], ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    sys.stdout.write(f"Report: {report_path}\nRaw runs: {raw_path}\n")


if __name__ == "__main__":
    main()
