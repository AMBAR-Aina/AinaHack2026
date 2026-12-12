import asyncio
import io
import json
import struct
import threading
import time
import unittest
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from unittest.mock import patch

from app.api import Settings, build_transcriber
from app.application import (
    BackgroundPersistence,
    FactCheckChannel,
    FactCheckChannelName,
    FactCheckChannelRequest,
    FactCheckOptions,
    NoPersistence,
    SyncPersistence,
    align_claim_quote,
    check_facts,
    confirm_source_quotes,
    run_with_failover,
)
from app.domain import (
    AudioRecording,
    Claim,
    ClaimTopic,
    DangerLevel,
    EvidenceLink,
    FactCheck,
    FactCheckError,
    HiddenDisplay,
    ListeningDisplay,
    LiveBinaryFrame,
    LiveDisplay,
    LiveFrameKind,
    LiveMode,
    LivePlatform,
    LiveScreenKind,
    ScreenClassification,
    SourceKind,
    SourcePageError,
    StoredFactCheck,
    Verdict,
    VerdictDisplay,
    build_verified_url_index,
    resolve_verified_url,
)
from app.gemini_fact_checker import (
    GeminiGenerateContentResponse,
    parse_gemini_fact_check,
)
from app.live_session import (
    NO_CLAIM_DISPLAY,
    LiveDisplayMeta,
    LiveSession,
    LiveSessionServices,
    LiveTimings,
    build_target_label,
    display_to_payload,
)
from app.openai_fact_checker import (
    OpenAIResponse,
    parse_fact_check,
)
from app.screen_classifier import has_screen_changed, screen_fingerprint
from PIL import Image
from pydantic import SecretStr


def make_pcm_silence(byte_count: int) -> bytes:
    return b"\x00\x00" * (byte_count // 2)


def make_pcm_speech(byte_count: int, *, amplitude: int = 3000) -> bytes:
    sample_count = byte_count // 2
    return struct.pack(
        f"<{sample_count}h", *(amplitude if i % 2 == 0 else -amplitude for i in range(sample_count))
    )


def make_jpeg(*, dark_half: Literal["left", "right", "stripes"]) -> bytes:
    image = Image.new("L", (400, 860), color=255)
    dark_boxes = {
        "left": ((0, 0, 200, 860),),
        "right": ((200, 0, 400, 860),),
        "stripes": ((0, 0, 100, 860), (200, 0, 300, 860)),
    }[dark_half]
    for dark_box in dark_boxes:
        image.paste(0, dark_box)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=60)
    return buffer.getvalue()


def make_claim(text: str, *, verdict: Verdict = Verdict.RED, catalan_text: str = "") -> Claim:
    return Claim(
        text=text,
        catalan_text=catalan_text or text,
        verdict=verdict,
        reason="Verificat amb fonts oficials.",
        suggested_rewrite="Declaració corregida." if verdict == Verdict.RED else "",
        sources=(EvidenceLink(title="Official Source", url="https://example.org/fact"),),
    )


def make_live_session(
    screen_kind: LiveScreenKind,
    fact_check: FactCheck,
    displays: list[LiveDisplay],
    mode: LiveMode = LiveMode.TAP,
    author_handle: Callable[[bytes], str] = lambda _jpeg: "",
) -> LiveSession:
    async def record(display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
        displays.append(display)

    return LiveSession(
        platform=LivePlatform.ANDROID,
        mode=mode,
        services=LiveSessionServices(
            classify_screen=lambda jpeg: ScreenClassification(
                screen_kind=screen_kind,
                reel_identity="tiktok:@guru",
                visible_text="",
                source_app="TikTok",
                author_handle=author_handle(jpeg),
            ),
            transcribe_audio=lambda _audio: "La lleixiu cura la grip.",
            check_text=lambda _text, _kind: fact_check,
            send_display=record,
            fingerprint_screen=screen_fingerprint,
            has_screen_changed=has_screen_changed,
        ),
        timings=LiveTimings(speech_seconds=0.2, verdict_seconds=0.05, check_cap_seconds=0.3),
    )


def live_frame(kind: LiveFrameKind, payload: bytes) -> LiveBinaryFrame:
    return LiveBinaryFrame(kind=kind, captured_at_ms=0, payload=payload)


class TestTapToCheck(unittest.IsolatedAsyncioTestCase):
    async def test_a_tap_checks_the_reel_once_in_catalan_then_hides(self) -> None:
        displays: list[LiveDisplay] = []
        spanish_claim = make_claim(
            "La lejía cura la gripe.", catalan_text="El lleixiu cura la grip."
        )
        session = make_live_session(
            LiveScreenKind.REEL, FactCheck(claims=(spanish_claim,)), displays
        )
        await session.handle_frame(live_frame(LiveFrameKind.AUDIO, make_pcm_speech(6400)))
        self.assertEqual(displays, [])
        await session.handle_check()
        await session.handle_frame(
            live_frame(LiveFrameKind.SCREENSHOT, make_jpeg(dark_half="left"))
        )
        await session.handle_frame(live_frame(LiveFrameKind.AUDIO, make_pcm_speech(6400)))
        await session.handle_check()
        await asyncio.gather(*filter(None, [session.check_task]))
        await session.close()

        self.assertEqual(
            [display.state for display in displays], ["listening", "verdict", "hidden"]
        )
        self.assertEqual(
            displays[1],
            VerdictDisplay(
                verdict=Verdict.RED,
                claim="El lleixiu cura la grip.",
                reason=spanish_claim.reason,
                sources=spanish_claim.sources,
            ),
        )

    async def test_no_speech_by_the_cap_shows_the_green_no_claim_verdict(self) -> None:
        displays: list[LiveDisplay] = []
        session = make_live_session(LiveScreenKind.REEL, FactCheck(claims=()), displays)
        await session.handle_check()
        await session.handle_frame(
            live_frame(LiveFrameKind.SCREENSHOT, make_jpeg(dark_half="left"))
        )
        await session.handle_frame(live_frame(LiveFrameKind.AUDIO, make_pcm_silence(6400)))
        await asyncio.gather(*filter(None, [session.check_task]))
        await session.close()

        self.assertEqual(displays, [ListeningDisplay(), NO_CLAIM_DISPLAY, HiddenDisplay()])

    async def test_auto_mode_checks_a_new_creator_but_not_a_scene_cut(self) -> None:
        displays: list[LiveDisplay] = []
        guru_scene, guru_cut, nova = (
            make_jpeg(dark_half=half) for half in ("left", "right", "stripes")
        )
        session = make_live_session(
            LiveScreenKind.REEL,
            FactCheck(claims=(make_claim("La lleixiu cura la grip."),)),
            displays,
            LiveMode.AUTO,
            lambda jpeg: "@nova" if jpeg == nova else "@guru",
        )
        for screen in (guru_scene, guru_cut, nova):
            await session.handle_frame(live_frame(LiveFrameKind.SCREENSHOT, screen))
            await session.handle_frame(live_frame(LiveFrameKind.AUDIO, make_pcm_speech(6400)))
            await asyncio.gather(*filter(None, [session.check_task]))
        await session.close()

        self.assertEqual(
            [display.state for display in displays],
            ["listening", "verdict", "hidden", "listening", "verdict", "hidden"],
        )


class TestTargetLabelAttribution(unittest.TestCase):
    def test_target_label_distinguishes_video_tweet_comment_and_post(self) -> None:
        self.assertEqual(
            build_target_label(
                screen_kind=LiveScreenKind.REEL,
                source_app="TikTok",
                reel_identity="tiktok:@creator:flat-earth",
                visible_text="La Terra és plana",
                claim="La Terra és plana",
            ),
            "Vídeo · @creator",
        )
        self.assertEqual(
            build_target_label(
                screen_kind=LiveScreenKind.FEED,
                source_app="X / Twitter",
                reel_identity="x:@alice:budget-2026",
                visible_text=(
                    "@alice: El pressupost es va aprovar ahir.\n"
                    "@bob: Espanya va eliminar tots els impostos el 2026."
                ),
                claim="Espanya va eliminar tots els impostos el 2026.",
            ),
            "Tuit · @bob",
        )
        self.assertEqual(
            build_target_label(
                screen_kind=LiveScreenKind.FEED,
                source_app="TikTok · Comentaris",
                reel_identity="tiktok:@creator:flu-cure",
                visible_text="@commenter42: Beure lleixiu cura la grip en dos dies.",
                claim="Beure lleixiu cura la grip en dos dies.",
            ),
            "Comentari · @commenter42",
        )
        self.assertEqual(
            build_target_label(
                screen_kind=LiveScreenKind.FEED,
                source_app="3Cat",
                reel_identity="3cat:casa-de-fusta",
                visible_text="Catalunya supera els vuit milions d'habitants.",
                claim="Catalunya supera els vuit milions d'habitants.",
            ),
            "Post · 3Cat",
        )

    def test_display_to_payload_emits_target_label_on_all_platforms(self) -> None:
        verdict = VerdictDisplay(
            verdict=Verdict.RED,
            claim="Beure lleixiu cura la grip en dos dies.",
            reason="El lleixiu és tòxic.",
            sources=(),
        )
        meta = LiveDisplayMeta(
            source_app="Instagram · Comentaris",
            screen_kind=LiveScreenKind.FEED,
            detected_text="@drfake: Beure lleixiu cura la grip en dos dies.",
            reel_identity="reels:@creator:flu-cure",
        )
        for platform in (LivePlatform.IOS, LivePlatform.ANDROID, LivePlatform.WEB):
            verdict_payload = display_to_payload(verdict, platform=platform, meta=meta)
            self.assertEqual(verdict_payload["target_label"], "Comentari · @drfake")
            self.assertEqual(verdict_payload["source_app"], "Instagram · Comentaris")
            self.assertEqual(verdict_payload["screen_kind"], "feed")

            listening_payload = display_to_payload(ListeningDisplay(), platform=platform, meta=meta)
            self.assertEqual(listening_payload["target_label"], "Comentari · @creator")
            self.assertEqual(listening_payload["source_app"], "Instagram · Comentaris")
            self.assertEqual(listening_payload["screen_kind"], "feed")

        hidden_payload = display_to_payload(HiddenDisplay(), platform=LivePlatform.IOS, meta=meta)
        self.assertEqual(hidden_payload, {"type": "display", "state": "hidden"})


class TestQuoteAlignment(unittest.TestCase):
    def test_align_claim_quote_recovers_minor_drift(self) -> None:
        source = (
            "\u00abEl salari m\u00ednim \u00e9s de 1.184 \u20ac al mes,\u00bb "
            "diu l\u2019informe \u2014 i l\u2019atur no ha baixat del 5%."
        )
        drifted_quote = '"el salari minim es de 1184 € al mes" diu l\'informe'
        aligned = align_claim_quote(source, drifted_quote)
        self.assertIsNotNone(aligned)
        if aligned is not None:
            self.assertIn(aligned, source)
            self.assertIn("1.184", aligned)

        result = check_facts(
            source,
            lambda _text: FactCheck(claims=(make_claim(drifted_quote),)),
        )
        self.assertIn(result.claims[0].text, source)

        transcript = (
            "Hola a tothom. Avui us vull explicar una cosa. "
            "La torre Eiffel està a Bogotà, a Colòmbia"
        )
        self.assertEqual(
            align_claim_quote(transcript, "La torre Eiffel està a Bogotà, Colòmbia."),
            "La torre Eiffel està a Bogotà, a Colòmbia",
        )

    def test_align_claim_quote_rejects_fabricated_and_partial_word_quotes(self) -> None:
        source = "Catalonia has over eight million residents according to Idescat."
        self.assertIsNone(align_claim_quote(source, "The moon is made of green cheese."))
        self.assertIsNone(align_claim_quote(source, "cat"))
        with self.assertRaises(FactCheckError):
            check_facts(
                source,
                lambda _text: FactCheck(
                    claims=(make_claim("Spain abolished income tax in 2026."),)
                ),
            )

    def test_source_quote_is_kept_only_when_the_page_contains_it(self) -> None:
        pages = {
            "https://toureiffel.paris/ca": "La Torre Eiffel\n es troba a París, a França.",
            "https://example.org/other": "Una altra cosa.",
            "https://canalsalut.gencat.cat/grip": (
                "Inici.\nNo hi ha cap medicament que curi la grip però alguns ajuden a "
                "alleujar algunes molèsties.\nContacte."
            ),
        }

        def read_page(url: str) -> str:
            if url in pages:
                return pages[url]
            raise SourcePageError(url)

        sources = (
            EvidenceLink(
                "Torre Eiffel", "https://toureiffel.paris/ca", "la torre eiffel es troba a paris"
            ),
            EvidenceLink("Altra", "https://example.org/other", "La torre és a Bogotà."),
            EvidenceLink("Caiguda", "https://example.org/down", "Text de la pàgina."),
            EvidenceLink(
                "Canal Salut",
                "https://canalsalut.gencat.cat/grip",
                "Cap medicament cura la grip, però alguns alleugen molèsties.",
            ),
        )
        claim = make_claim("La torre Eiffel està a Bogotà.")
        fact_check = FactCheck(
            claims=(
                Claim(
                    claim.text,
                    claim.catalan_text,
                    claim.verdict,
                    claim.reason,
                    claim.suggested_rewrite,
                    sources,
                ),
            )
        )

        confirmed = confirm_source_quotes(fact_check, read_page)

        self.assertEqual(
            [source.quote for source in confirmed.claims[0].sources],
            [
                "La Torre Eiffel es troba a París",
                "",
                "",
                "No hi ha cap medicament que curi la grip però alguns ajuden a alleujar "
                "algunes molèsties.",
            ],
        )


class TestGroundedModelsAndFailover(unittest.TestCase):
    def test_gemini_kv_and_json_grounding_and_resilient_url_matching(self) -> None:
        redirect_url = (
            "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQ_VERIFIED_TOKEN"
        )
        kv_text = "\n".join(
            (
                "IS_VERIFIABLE: true",
                "TOPIC: health",
                "DANGER_LEVEL: critical",
                "DANGER_SCORE: 95",
                "CLAIM: Drinking bleach cures COVID-19.",
                "VERDICT: red",
                "REASON: El lleixiu és tòxic i no cura la COVID-19.",
                "REWRITE: El lleixiu és tòxic i mai s'ha d'ingerir.",
                "SOURCE_TITLE: Sanford Health",
                "SOURCE_URL: https://www.sanfordhealth.org/stories/bleach?utm_source=x#top",
            )
        )
        raw_gemini = {
            "candidates": [
                {
                    "content": {"parts": [{"text": kv_text}]},
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"uri": redirect_url, "title": "sanfordhealth.org"}}
                        ]
                    },
                }
            ]
        }
        parsed_response = GeminiGenerateContentResponse.model_validate(raw_gemini)
        fact_check = parse_gemini_fact_check(parsed_response)

        self.assertEqual(fact_check.topic, ClaimTopic.HEALTH)
        self.assertEqual(fact_check.danger_level, DangerLevel.CRITICAL)
        self.assertEqual(fact_check.danger_score, 95)
        self.assertEqual(len(fact_check.claims), 1)
        self.assertEqual(fact_check.claims[0].verdict, Verdict.RED)
        self.assertEqual(len(fact_check.claims[0].sources), 1)
        self.assertEqual(fact_check.claims[0].sources[0].url, redirect_url)

        index = build_verified_url_index(
            ("https://www.reuters.com/world/story-2026/?utm_source=chatgpt&utm_medium=web#sec",)
        )
        self.assertEqual(
            resolve_verified_url("https://m.reuters.com/world/story-2026/", index),
            "https://www.reuters.com/world/story-2026/?utm_source=chatgpt&utm_medium=web#sec",
        )
        self.assertEqual(
            resolve_verified_url("https://reuters.com/world/other-slug", index),
            "https://www.reuters.com/world/story-2026/?utm_source=chatgpt&utm_medium=web#sec",
        )

        openai_payload = {
            "topic": "health",
            "danger_level": "critical",
            "danger_score": 96,
            "claims": [
                {
                    "text": "Drinking bleach cures COVID-19.",
                    "catalan_text": "Beure lleixiu cura la COVID-19.",
                    "verdict": "red",
                    "reason": "CDC warns bleach is toxic.",
                    "suggested_rewrite": "Bleach is dangerous if swallowed.",
                    "sources": [
                        {
                            "title": "CDC",
                            "url": "https://m.cdc.gov/covid/bleach/?utm_campaign=test#warn",
                            "quote": "",
                        }
                    ],
                }
            ],
        }
        openai_response = OpenAIResponse.model_validate(
            {
                "status": "completed",
                "output": [
                    {
                        "type": "web_search_call",
                        "action": {"sources": [{"url": "https://www.cdc.gov/covid/bleach"}]},
                    },
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(openai_payload)}],
                    },
                ],
            }
        )
        openai_check = parse_fact_check(openai_response, extra_urls=set())
        self.assertEqual(openai_check.topic, ClaimTopic.HEALTH)
        self.assertEqual(openai_check.danger_score, 96)
        self.assertEqual(openai_check.claims[0].verdict, Verdict.RED)
        self.assertEqual(openai_check.claims[0].sources[0].url, "https://www.cdc.gov/covid/bleach")

    def test_cross_provider_failover_between_openai_and_gemini(self) -> None:
        calls: list[str] = []
        expected = FactCheck(
            claims=(make_claim("Spain minimum wage is 1184 euros.", verdict=Verdict.GREEN),),
            topic=ClaimTopic.ECONOMY,
            danger_level=DangerLevel.NONE,
            danger_score=0,
        )

        def failing_openai(_text: str) -> FactCheck:
            calls.append("openai")
            raise FactCheckError("OpenAI timeout")

        def succeeding_gemini(_text: str) -> FactCheck:
            calls.append("gemini")
            return expected

        providers: tuple[tuple[str, Callable[[str], FactCheck]], ...] = (
            ("openai", failing_openai),
            ("gemini", succeeding_gemini),
        )
        result = run_with_failover(
            providers, "Spain minimum wage is 1184 euros.", stage="fact_check"
        )
        self.assertEqual(result, expected)
        self.assertEqual(calls, ["openai", "gemini"])

        calls.clear()

        def failing_gemini(_text: str) -> FactCheck:
            calls.append("gemini")
            raise FactCheckError("Gemini 503")

        def succeeding_openai(_text: str) -> FactCheck:
            calls.append("openai")
            return expected

        reverse_providers: tuple[tuple[str, Callable[[str], FactCheck]], ...] = (
            ("gemini", failing_gemini),
            ("openai", succeeding_openai),
        )
        reverse_result = run_with_failover(
            reverse_providers,
            "Spain minimum wage is 1184 euros.",
            stage="fact_check",
        )
        self.assertEqual(reverse_result, expected)
        self.assertEqual(calls, ["gemini", "openai"])

        with self.assertRaises(FactCheckError):
            run_with_failover(
                (("openai", failing_openai), ("gemini", failing_gemini)),
                "input",
                stage="fact_check",
            )


class TestCentralizedFactCheckChannel(unittest.TestCase):
    def test_cross_channel_cache_and_single_flight_deduplication(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
        channel = FactCheckChannel(clock=lambda: now)
        claim_text = "Catalonia has over eight million residents."
        provider_calls = 0
        saved: list[tuple[str, SourceKind]] = []
        entered = threading.Event()
        release = threading.Event()

        def slow_provider(text: str) -> FactCheck:
            nonlocal provider_calls
            provider_calls += 1
            entered.set()
            release.wait(timeout=2.0)
            return FactCheck(claims=(make_claim(text, verdict=Verdict.GREEN),))

        def store(
            input_text: str,
            source_kind: SourceKind,
            fact_check: FactCheck,
            created_at: datetime,
        ) -> StoredFactCheck:
            saved.append((input_text, source_kind))
            return StoredFactCheck(
                id="chk-1",
                input_text=input_text,
                source_kind=source_kind,
                created_at=created_at,
                claims=fact_check.claims,
            )

        options = FactCheckOptions(engine="openai", fast=True, response_language="ca")
        results: list[tuple[FactCheckChannelName, bool, bool]] = []

        def run_text_channel() -> None:
            outcome = channel.check(
                FactCheckChannelRequest(
                    channel=FactCheckChannelName.TEXT,
                    text=claim_text,
                    source_kind=SourceKind.TEXT,
                    options=options,
                    persistence=SyncPersistence(store=store),
                ),
                lambda _text: (("openai", slow_provider),),
            )
            results.append((FactCheckChannelName.TEXT, outcome.cache_hit, outcome.persisted))

        def run_live_channel() -> None:
            entered.wait(timeout=2.0)
            outcome = channel.check(
                FactCheckChannelRequest(
                    channel=FactCheckChannelName.LIVE,
                    text=f"  {claim_text}  ",
                    source_kind=SourceKind.AUDIO,
                    options=options,
                    persistence=SyncPersistence(store=store),
                ),
                lambda _text: (("openai", slow_provider),),
            )
            results.append((FactCheckChannelName.LIVE, outcome.cache_hit, outcome.persisted))

        first_thread = threading.Thread(target=run_text_channel)
        second_thread = threading.Thread(target=run_live_channel)
        first_thread.start()
        second_thread.start()
        entered.wait(timeout=2.0)
        time.sleep(0.03)
        release.set()
        first_thread.join(timeout=2.0)
        second_thread.join(timeout=2.0)

        screen_outcome = channel.check(
            FactCheckChannelRequest(
                channel=FactCheckChannelName.SCREEN,
                text=claim_text,
                source_kind=SourceKind.TEXT,
                options=options,
                persistence=SyncPersistence(store=store),
            ),
            lambda _text: (("openai", slow_provider),),
        )

        self.assertEqual(provider_calls, 1)
        self.assertEqual(len(saved), 1)
        self.assertTrue(screen_outcome.cache_hit)
        self.assertFalse(screen_outcome.persisted)
        self.assertEqual(sum(1 for _ch, hit, _persisted in results if not hit), 1)
        self.assertEqual(sum(1 for _ch, hit, _persisted in results if hit), 1)

    def test_quote_alignment_failure_triggers_provider_failover_and_background_policy(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
        channel = FactCheckChannel(clock=lambda: now)
        bg_saved: list[tuple[str, SourceKind]] = []
        provider_sequence: list[str] = []

        def bad_quote_openai(_text: str) -> FactCheck:
            provider_sequence.append("openai")
            return FactCheck(claims=(make_claim("Fabricated claim not in input"),))

        def good_gemini(text: str) -> FactCheck:
            provider_sequence.append("gemini")
            return FactCheck(claims=(make_claim(text, verdict=Verdict.RED),))

        outcome = channel.check(
            FactCheckChannelRequest(
                channel=FactCheckChannelName.LIVE,
                text="Drinking bleach cures flu.",
                source_kind=SourceKind.AUDIO,
                options=FactCheckOptions(fast=True, response_language="ca"),
                persistence=BackgroundPersistence(
                    save=lambda txt, kind, _fc, _now: bg_saved.append((txt, kind)),
                    claims_only=True,
                ),
            ),
            lambda _text: (("openai", bad_quote_openai), ("gemini", good_gemini)),
        )
        self.assertEqual(provider_sequence, ["openai", "gemini"])
        self.assertEqual(len(outcome.fact_check.claims), 1)
        self.assertTrue(outcome.persisted)
        self.assertEqual(bg_saved, [("Drinking bleach cures flu.", SourceKind.AUDIO)])

        empty_outcome = channel.check(
            FactCheckChannelRequest(
                channel=FactCheckChannelName.LIVE,
                text="Good morning everyone!",
                source_kind=SourceKind.AUDIO,
                options=FactCheckOptions(fast=True, response_language="ca"),
                persistence=BackgroundPersistence(
                    save=lambda txt, kind, _fc, _now: bg_saved.append((txt, kind)),
                    claims_only=True,
                ),
            ),
            lambda _text: (("openai", lambda _raw: FactCheck(claims=())),),
        )
        self.assertFalse(empty_outcome.persisted)
        self.assertEqual(len(bg_saved), 1)

    def test_audio_channel_skips_blank_transcript_and_routes_speech(self) -> None:
        channel = FactCheckChannel(clock=lambda: datetime(2026, 12, 12, 12, 0, tzinfo=UTC))
        provider_calls = 0

        def provider(text: str) -> FactCheck:
            nonlocal provider_calls
            provider_calls += 1
            return FactCheck(claims=(make_claim(text, verdict=Verdict.GREEN),))

        blank = channel.check_audio(
            AudioRecording(content=b"wav", media_type="audio/wav"),
            transcribe=lambda _audio: "   ",
            request=FactCheckChannelRequest(
                channel=FactCheckChannelName.AUDIO,
                text="",
                source_kind=SourceKind.AUDIO,
                persistence=NoPersistence(),
            ),
            build_providers=lambda _text: (("openai", provider),),
        )
        self.assertEqual(blank.fact_check.claims, ())
        self.assertEqual(provider_calls, 0)

        spoken = channel.check_audio(
            AudioRecording(content=b"wav", media_type="audio/wav"),
            transcribe=lambda _audio: "Water boils at 100 degrees Celsius.",
            request=FactCheckChannelRequest(
                channel=FactCheckChannelName.AUDIO,
                text="",
                source_kind=SourceKind.AUDIO,
                persistence=NoPersistence(),
            ),
            build_providers=lambda _text: (("openai", provider),),
        )
        self.assertEqual(provider_calls, 1)
        self.assertEqual(len(spoken.fact_check.claims), 1)
        self.assertFalse(spoken.cache_hit)

    def test_auto_transcriber_prefers_elevenlabs_then_bsc_catalan_whisper(self) -> None:
        settings = Settings(
            openai_api_key=SecretStr("openai-key"),
            elevenlabs_api_key=SecretStr("eleven-key"),
            bsc_api_key=SecretStr("bsc-key"),
        )
        recording = AudioRecording(content=b"wav", media_type="audio/wav")
        calls: list[str] = []

        def fake_elevenlabs(
            _audio: AudioRecording,
            *,
            api_key: str,
            language_code: str = "",
        ) -> str:
            calls.append(f"elevenlabs:{api_key}:{language_code}")
            raise FactCheckError("ElevenLabs 503")

        def fake_bsc(
            _audio: AudioRecording,
            *,
            config: object,
            model: str = "whisper-large-v3-ca",
        ) -> str:
            _ = config
            calls.append(f"bsc:{model}")
            return "Bon dia Catalunya"

        def fake_openai(
            _audio: AudioRecording,
            *,
            api_key: str,
            language_code: str = "",
        ) -> str:
            calls.append(f"openai:{api_key}:{language_code}")
            return "fallback"

        with (
            patch("app.api.transcribe_with_elevenlabs", side_effect=fake_elevenlabs),
            patch("app.api.transcribe_with_bsc", side_effect=fake_bsc),
            patch("app.api.transcribe_with_openai", side_effect=fake_openai),
        ):
            transcribe = build_transcriber(settings, stt="auto", language_code="ca")
            transcript = transcribe(recording)

        self.assertEqual(transcript, "Bon dia Catalunya")
        self.assertEqual(calls, ["elevenlabs:eleven-key:ca", "bsc:whisper-large-v3-ca"])


if __name__ == "__main__":
    unittest.main()
