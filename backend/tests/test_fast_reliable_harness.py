import asyncio
import io
import json
import struct
import threading
import time
import unittest
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Literal
from unittest.mock import patch

import numpy as np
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
    GroundedCheckOptions,
    HiddenDisplay,
    ListeningDisplay,
    LiveDisplay,
    LivePlatform,
    LiveScreenKind,
    ReelObservation,
    ScreenClassification,
    SharedVerdict,
    SourceKind,
    SourcePageError,
    StoredFactCheck,
    Verdict,
    VerdictDisplay,
    build_verified_url_index,
    resolve_verified_url,
)
from app.gemini_fact_checker import (
    GEMINI_FACT_CHECK_MODEL,
    GeminiGenerateContentResponse,
    build_gemini_request_body,
    parse_gemini_fact_check,
)
from app.live_session import (
    AUDIO_BUFFER_MAX_BYTES,
    FIRST_AUDIO_CHECK_BYTES,
    MAX_REEL_AUDIO_WINDOWS,
    PCM_BYTES_PER_SECOND,
    ROLLING_AUDIO_INCREMENT_BYTES,
    LiveDisplayMeta,
    LiveSession,
    LiveSessionServices,
    SharedVerdictStore,
    build_target_label,
    display_to_payload,
    is_same_content,
)
from app.openai_fact_checker import (
    FAST_MODEL,
    STANDARD_MODEL,
    OpenAIResponse,
    build_request_body,
    parse_fact_check,
)
from app.screen_classifier import CLASSIFIER_MODEL, GEMINI_CLASSIFIER_MODEL
from PIL import Image
from pydantic import SecretStr


def make_pcm_silence(byte_count: int) -> bytes:
    return b"\x00\x00" * (byte_count // 2)


def make_pcm_speech(byte_count: int, *, amplitude: int = 3000) -> bytes:
    sample_count = byte_count // 2
    return struct.pack(
        f"<{sample_count}h", *(amplitude if i % 2 == 0 else -amplitude for i in range(sample_count))
    )


def make_jpeg(*, dark_half: Literal["left", "right"]) -> bytes:
    image = Image.new("L", (400, 860), color=255)
    dark_box = (0, 0, 200, 860) if dark_half == "left" else (200, 0, 400, 860)
    image.paste(0, dark_box)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=60)
    return buffer.getvalue()


def make_claim(text: str, *, verdict: Verdict = Verdict.RED) -> Claim:
    return Claim(
        text=text,
        verdict=verdict,
        reason="Verificat amb fonts oficials.",
        suggested_rewrite="Declaració corregida." if verdict == Verdict.RED else "",
        sources=(EvidenceLink(title="Official Source", url="https://example.org/fact"),),
    )


async def drain_tasks(session: LiveSession) -> None:
    while session.background_tasks or session.classification_tasks:
        pending = list(session.background_tasks | session.classification_tasks)
        await asyncio.gather(*pending, return_exceptions=True)


class TestLiveSessionContentRules(unittest.IsolatedAsyncioTestCase):
    async def assert_feed_checks_immediately(
        self,
        platform: LivePlatform,
        reel_id: str,
        visible_text: str,
    ) -> None:
        displays: list[tuple[LiveDisplay, LiveDisplayMeta]] = []
        checked_texts: list[str] = []
        persisted_kinds: list[SourceKind] = []
        stt_calls = 0

        def fake_stt(_audio: AudioRecording) -> str:
            nonlocal stt_calls
            stt_calls += 1
            return "unexpected"

        def fake_check(text: str, source_kind: SourceKind) -> FactCheck:
            checked_texts.append(text)
            persisted_kinds.append(source_kind)
            return FactCheck(
                claims=(make_claim(text),),
                topic=ClaimTopic.HEALTH,
                danger_level=DangerLevel.CRITICAL,
                danger_score=95,
            )

        async def fake_send(display: LiveDisplay, meta: LiveDisplayMeta) -> None:
            displays.append((display, meta))

        classification = ScreenClassification(
            screen_kind=LiveScreenKind.FEED,
            reel_identity=reel_id,
            visible_text=visible_text,
            source_app="X / Twitter",
        )
        session = LiveSession(
            platform=platform,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: classification,
                transcribe_audio=fake_stt,
                check_text=fake_check,
                send_display=fake_send,
            ),
        )
        await session.apply_classification(classification)
        await drain_tasks(session)
        await session.close()

        self.assertEqual(stt_calls, 0)
        self.assertEqual(checked_texts, [visible_text])
        self.assertEqual(persisted_kinds, [SourceKind.TEXT])
        self.assertIsInstance(displays[-1][0], VerdictDisplay)
        verdict_display, verdict_meta = displays[-1]
        if isinstance(verdict_display, VerdictDisplay):
            self.assertEqual(verdict_display.verdict, Verdict.RED)
            self.assertEqual(verdict_display.topic, ClaimTopic.HEALTH)
            self.assertEqual(verdict_display.danger_score, 95)
            payload = display_to_payload(verdict_display, platform=platform, meta=verdict_meta)
            self.assertEqual(payload["source_app"], "X / Twitter")
            self.assertEqual(payload["screen_kind"], "feed")
            self.assertIn("target_label", payload)

    async def test_mobile_feed_checks_immediately_on_frame_one_without_audio(self) -> None:
        await self.assert_feed_checks_immediately(
            LivePlatform.IOS,
            "x:@politician:solar-subsidies",
            "Spain cancelled every solar subsidy in 2026 according to the ministry.",
        )
        await self.assert_feed_checks_immediately(
            LivePlatform.ANDROID,
            "tiktok:@creator:bleach-comments",
            "Top comment: Drinking diluted bleach cures influenza in two days.",
        )

    async def test_reel_starts_hidden_waits_for_speech_and_survives_hook_window(self) -> None:
        displays: list[LiveDisplay] = []
        stt_wav_lengths: list[int] = []
        checked_inputs: list[str] = []
        persisted_kinds: list[SourceKind] = []
        transcripts = iter(
            (
                "Wait until you hear this wild story from yesterday.",
                "Wait until you hear this wild story from yesterday. "
                "Doctors proved drinking raw bleach cures flu overnight.",
            )
        )

        def fake_stt(audio: AudioRecording) -> str:
            stt_wav_lengths.append(len(audio.content))
            return next(transcripts)

        def fake_check(text: str, source_kind: SourceKind) -> FactCheck:
            checked_inputs.append(text)
            if "bleach cures flu" in text:
                persisted_kinds.append(source_kind)
                return FactCheck(
                    claims=(make_claim("Drinking raw bleach cures flu overnight."),),
                    topic=ClaimTopic.HEALTH,
                    danger_level=DangerLevel.CRITICAL,
                    danger_score=98,
                )
            return FactCheck(claims=())

        async def fake_send(display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            displays.append(display)

        reel_classification = ScreenClassification(
            screen_kind=LiveScreenKind.REEL,
            reel_identity="tiktok:@guru:flu-cure",
            visible_text="SECRET FLU CURE DOCTORS HIDE FROM YOU!!",
            source_app="TikTok",
        )
        session = LiveSession(
            platform=LivePlatform.IOS,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: reel_classification,
                transcribe_audio=fake_stt,
                check_text=fake_check,
                send_display=fake_send,
            ),
        )

        await session.apply_classification(reel_classification)
        await drain_tasks(session)
        self.assertEqual(checked_inputs, [])
        self.assertEqual(displays, [])
        self.assertEqual(session.last_sent_display, HiddenDisplay())

        await session.handle_audio(make_pcm_silence(PCM_BYTES_PER_SECOND * 3))
        await drain_tasks(session)
        self.assertEqual(stt_wav_lengths, [])
        self.assertEqual(checked_inputs, [])
        self.assertEqual(session.last_sent_display, HiddenDisplay())

        await session.handle_audio(make_pcm_speech(FIRST_AUDIO_CHECK_BYTES))
        await drain_tasks(session)
        self.assertEqual(len(stt_wav_lengths), 1)
        self.assertEqual(len(checked_inputs), 1)
        self.assertEqual(displays, [ListeningDisplay(), HiddenDisplay()])

        await session.handle_audio(make_pcm_speech(ROLLING_AUDIO_INCREMENT_BYTES))
        await drain_tasks(session)
        await session.close()

        self.assertEqual(len(stt_wav_lengths), 2)
        self.assertGreaterEqual(
            stt_wav_lengths[1],
            FIRST_AUDIO_CHECK_BYTES + ROLLING_AUDIO_INCREMENT_BYTES,
        )
        self.assertEqual(len(checked_inputs), 2)
        self.assertEqual(checked_inputs[1].count("wild story"), 1)
        self.assertIn("bleach cures flu", checked_inputs[1])
        self.assertEqual(persisted_kinds, [SourceKind.AUDIO])
        self.assertIsInstance(displays[-1], VerdictDisplay)

    async def test_looping_reel_without_a_claim_is_checked_again_on_the_next_loop(self) -> None:
        checked_inputs: list[str] = []

        def fake_check(text: str, _source_kind: SourceKind) -> FactCheck:
            checked_inputs.append(text)
            return FactCheck(claims=())

        async def fake_send(_display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            return None

        reel_classification = ScreenClassification(
            screen_kind=LiveScreenKind.REEL,
            reel_identity="instagram:@guru:long-story",
            visible_text="",
            source_app="Instagram Reels",
        )
        session = LiveSession(
            platform=LivePlatform.ANDROID,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: reel_classification,
                transcribe_audio=lambda _audio: "A story with no checkable claim yet.",
                check_text=fake_check,
                send_display=fake_send,
            ),
        )
        await session.apply_classification(reel_classification)
        await session.handle_audio(make_pcm_speech(FIRST_AUDIO_CHECK_BYTES))
        await drain_tasks(session)
        for _ in range(MAX_REEL_AUDIO_WINDOWS - 1):
            await session.handle_audio(make_pcm_speech(ROLLING_AUDIO_INCREMENT_BYTES))
            await drain_tasks(session)
        self.assertEqual(len(checked_inputs), MAX_REEL_AUDIO_WINDOWS)

        await session.handle_audio(make_pcm_speech(AUDIO_BUFFER_MAX_BYTES))
        await drain_tasks(session)
        await session.close()

        self.assertEqual(len(checked_inputs), MAX_REEL_AUDIO_WINDOWS + 1)

    async def test_short_reel_claim_is_checked_when_the_speaker_pauses(self) -> None:
        checked_inputs: list[str] = []

        def fake_check(text: str, _source_kind: SourceKind) -> FactCheck:
            checked_inputs.append(text)
            return FactCheck(claims=(make_claim("La Lluna és de formatge."),))

        async def fake_send(_display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            return None

        reel_classification = ScreenClassification(
            screen_kind=LiveScreenKind.REEL,
            reel_identity="instagram:@guru:moon",
            visible_text="",
            source_app="Instagram Reels",
        )
        session = LiveSession(
            platform=LivePlatform.ANDROID,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: reel_classification,
                transcribe_audio=lambda _audio: "La Lluna és de formatge.",
                check_text=fake_check,
                send_display=fake_send,
            ),
        )
        await session.apply_classification(reel_classification)
        await session.handle_audio(make_pcm_speech(PCM_BYTES_PER_SECOND * 3 // 2))
        await drain_tasks(session)
        self.assertEqual(checked_inputs, [])

        await session.handle_audio(make_pcm_silence(PCM_BYTES_PER_SECOND // 5))
        await drain_tasks(session)
        await session.close()

        self.assertEqual(checked_inputs, ["La Lluna és de formatge."])
        self.assertIsInstance(session.last_sent_display, VerdictDisplay)

    async def test_streamed_reel_checks_each_committed_sentence_without_batch_stt(self) -> None:
        checked_inputs: list[str] = []
        sent_pcm: list[bytes] = []
        audio_arrived = asyncio.Event()

        class FakeSpeechStream:
            async def send_pcm(self, pcm_chunk: bytes) -> None:
                sent_pcm.append(pcm_chunk)
                audio_arrived.set()

            async def sentences(self) -> AsyncIterator[str]:
                await audio_arrived.wait()
                yield "Wait for this."
                yield "Doctors proved bleach cures flu."

            async def close(self) -> None:
                return None

        async def open_fake_stream() -> FakeSpeechStream:
            return FakeSpeechStream()

        def fail_batch_stt(_audio: AudioRecording) -> str:
            raise AssertionError("Batch STT must not run while streaming.")

        def fake_check(text: str, _source_kind: SourceKind) -> FactCheck:
            checked_inputs.append(text)
            return FactCheck(claims=(make_claim("Bleach cures flu."),))

        async def fake_send(_display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            return None

        reel_classification = ScreenClassification(
            screen_kind=LiveScreenKind.REEL,
            reel_identity="tiktok:@guru:flu-cure",
            visible_text="FLU CURE",
            source_app="TikTok",
        )
        session = LiveSession(
            platform=LivePlatform.IOS,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: reel_classification,
                transcribe_audio=fail_batch_stt,
                check_text=fake_check,
                send_display=fake_send,
                open_speech_stream=open_fake_stream,
            ),
        )
        await session.apply_classification(reel_classification)
        await session.handle_audio(make_pcm_speech(PCM_BYTES_PER_SECOND // 5))
        await drain_tasks(session)
        await session.close()

        self.assertEqual(len(sent_pcm), 1)
        self.assertEqual(
            checked_inputs,
            ["FLU CURE\nWait for this. Doctors proved bleach cures flu."],
        )
        self.assertIsInstance(session.last_sent_display, VerdictDisplay)

    async def test_feed_scroll_switches_on_new_handle_or_topic_despite_text_overlap(self) -> None:
        displays: list[LiveDisplay] = []
        checked_texts: list[str] = []

        def fake_check(text: str, _source_kind: SourceKind) -> FactCheck:
            checked_texts.append(text)
            return FactCheck(claims=(make_claim(text, verdict=Verdict.GREEN),))

        async def fake_send(display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            displays.append(display)

        session = LiveSession(
            platform=LivePlatform.IOS,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: ScreenClassification(
                    screen_kind=LiveScreenKind.OTHER,
                    reel_identity="",
                    visible_text="",
                ),
                transcribe_audio=lambda _audio: "",
                check_text=fake_check,
                send_display=fake_send,
            ),
        )
        shared_tail = "Shared thread reply about Catalonia budget numbers and public transit."
        tweet_one = f"Ripoll municipal budget doubled in 2026. {shared_tail}"
        tweet_two = f"Vaccine uptake fell below 40 percent in Europe. {shared_tail}"
        tweet_three = f"Solar power reached 70 percent of electricity grid. {shared_tail}"

        await session.apply_classification(
            ScreenClassification(
                screen_kind=LiveScreenKind.FEED,
                reel_identity="x:@alice:ripoll-budget",
                visible_text=tweet_one,
                source_app="X / Twitter",
            )
        )
        await drain_tasks(session)

        await session.apply_classification(
            ScreenClassification(
                screen_kind=LiveScreenKind.FEED,
                reel_identity="x:@bob:vaccine-uptake",
                visible_text=tweet_two,
                source_app="X / Twitter",
            )
        )
        await drain_tasks(session)

        await session.apply_classification(
            ScreenClassification(
                screen_kind=LiveScreenKind.FEED,
                reel_identity="x:@bob:solar-grid",
                visible_text=tweet_three,
                source_app="X / Twitter",
            )
        )
        await drain_tasks(session)
        await session.close()

        self.assertEqual(checked_texts, [tweet_one, tweet_two, tweet_three])
        self.assertEqual(session.current_reel_id, "x:@bob:solar-grid")
        self.assertIsInstance(displays[-1], VerdictDisplay)
        if isinstance(displays[-1], VerdictDisplay):
            self.assertEqual(displays[-1].claim, tweet_three)

    async def test_concurrent_classification_drops_stale_frame_and_preserves_drift(self) -> None:
        displays: list[LiveDisplay] = []

        old_frame = make_jpeg(dark_half="left")
        new_frame = make_jpeg(dark_half="right")

        def slow_then_fast_classifier(jpeg: bytes) -> ScreenClassification:
            if jpeg == old_frame:
                time.sleep(0.08)
                return ScreenClassification(
                    screen_kind=LiveScreenKind.FEED,
                    reel_identity="x:@stale:old-tweet",
                    visible_text="Stale tweet text that should never overwrite frame two.",
                    source_app="X / Twitter",
                )
            return ScreenClassification(
                screen_kind=LiveScreenKind.FEED,
                reel_identity="x:@fresh:energy-prices",
                visible_text="Electricity prices dropped 30 percent across Catalonia in 2026.",
                source_app="X / Twitter",
            )

        async def fake_send(display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            displays.append(display)

        session = LiveSession(
            platform=LivePlatform.IOS,
            services=LiveSessionServices(
                classify_screen=slow_then_fast_classifier,
                transcribe_audio=lambda _audio: "",
                check_text=lambda text, _kind: FactCheck(
                    claims=(make_claim(text, verdict=Verdict.GREEN),)
                ),
                send_display=fake_send,
            ),
        )
        worker = asyncio.create_task(session.run_screenshot_worker())
        session.enqueue_screenshot(old_frame)
        await asyncio.sleep(0.01)
        session.enqueue_screenshot(new_frame)
        await asyncio.sleep(0.15)
        await drain_tasks(session)

        await session.apply_classification(
            ScreenClassification(
                screen_kind=LiveScreenKind.FEED,
                reel_identity="x:@fresh:energy-prices-2026",
                visible_text="Electricity prices dropped 30 percent across Catalonia in 2026.",
                source_app="X / Twitter",
            )
        )
        await drain_tasks(session)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        await session.close()

        self.assertEqual(session.current_reel_id, "x:@fresh:energy-prices")
        self.assertIn("x:@fresh:energy-prices-2026", session.verdict_cache)
        self.assertIsInstance(displays[-1], VerdictDisplay)
        if isinstance(displays[-1], VerdictDisplay):
            self.assertIn("Electricity prices", displays[-1].claim)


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

    def test_two_reels_from_one_author_are_different_reels(self) -> None:
        self.assertFalse(
            is_same_content(
                "instagram:@el_guru_cat:lleixiu-cura-grip",
                "@el_guru_cat La cura secreta",
                "instagram:@el_guru_cat:torre-eiffel-bogota",
                "@el_guru_cat Viatge a Colòmbia",
            )
        )
        self.assertTrue(
            is_same_content(
                "instagram:@el_guru_cat:lleixiu-cura-grip",
                "",
                "instagram:@el_guru_cat:lleixiu-grip",
                "",
            )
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
                Claim(claim.text, claim.verdict, claim.reason, claim.suggested_rewrite, sources),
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
    def test_benchmark_winner_model_configuration(self) -> None:
        self.assertEqual(FAST_MODEL, "gpt-4.1-mini")
        self.assertEqual(STANDARD_MODEL, "gpt-6.2-sol")
        self.assertEqual(GEMINI_FACT_CHECK_MODEL, "gemini-3.5-flash-lite")
        self.assertEqual(GEMINI_CLASSIFIER_MODEL, "gemini-2.5-flash")
        self.assertEqual(CLASSIFIER_MODEL, "gpt-4.1-mini")

        fast_body = build_request_body(
            "La Terra és plana.",
            options=GroundedCheckOptions(fast=True, response_language="ca"),
        )
        self.assertEqual(fast_body["model"], "gpt-4.1-mini")
        self.assertEqual(fast_body["tools"], [{"type": "web_search", "search_context_size": "low"}])

        gemini_body = build_gemini_request_body(
            "La Terra és plana.",
            options=GroundedCheckOptions(fast=True, response_language="ca"),
        )
        generation_config = gemini_body["generationConfig"]
        self.assertIsInstance(generation_config, dict)
        if isinstance(generation_config, dict):
            self.assertEqual(generation_config["thinkingConfig"], {"thinkingLevel": "MINIMAL"})
            self.assertNotIn("responseMimeType", generation_config)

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


def make_voice_track(seconds: float, *, seed: int) -> bytes:
    rng = np.random.default_rng(seed)
    times = np.arange(int(seconds * 16000)) / 16000
    signal = 0.3 * rng.standard_normal(times.size)
    for frequency in rng.uniform(200, 2500, 12):
        envelope = np.clip(
            np.sin(2 * np.pi * rng.uniform(2, 6) * times + rng.uniform(0, 6)), 0, None
        )
        signal += envelope * np.sin(2 * np.pi * frequency * times)
    return (signal / np.abs(signal).max() * 12000).astype("<i2").tobytes()


class InMemorySharedVerdicts:
    def __init__(self) -> None:
        self.rows: list[SharedVerdict] = []

    def find(self, author_handle: str) -> tuple[SharedVerdict, ...]:
        return tuple(row for row in self.rows if row.reel.author_handle == author_handle)

    def insert(self, reel: ReelObservation, display: VerdictDisplay) -> None:
        self.rows.append(
            SharedVerdict(id=str(len(self.rows)), reel=reel, display=display, agreeing_checks=1)
        )

    def update(self, shared: SharedVerdict) -> None:
        self.rows = [shared if row.id == shared.id else row for row in self.rows]

    def store(self) -> SharedVerdictStore:
        return SharedVerdictStore(find=self.find, insert=self.insert, update=self.update)


class TestSharedVerdicts(unittest.IsolatedAsyncioTestCase):
    async def watch_reel(self, shared: InMemorySharedVerdicts, audio: bytes) -> int:
        checks = 0

        def fake_check(_text: str, _source_kind: SourceKind) -> FactCheck:
            nonlocal checks
            checks += 1
            return FactCheck(claims=(make_claim("La lleixiu cura la grip."),))

        async def ignore_display(_display: LiveDisplay, _meta: LiveDisplayMeta) -> None:
            return None

        reel = ScreenClassification(
            screen_kind=LiveScreenKind.REEL,
            reel_identity="tiktok:@guru:flu-cure",
            visible_text="",
            source_app="TikTok",
            author_handle="@guru",
            caption="La cura secreta de la grip que els metges amaguen",
        )
        session = LiveSession(
            platform=LivePlatform.IOS,
            services=LiveSessionServices(
                classify_screen=lambda _jpeg: reel,
                transcribe_audio=lambda _audio: "La lleixiu cura la grip.",
                check_text=fake_check,
                send_display=ignore_display,
                shared_verdicts=shared.store(),
            ),
        )
        await session.apply_classification(reel)
        await session.handle_audio(audio[:FIRST_AUDIO_CHECK_BYTES])
        await drain_tasks(session)
        self.assertIsInstance(session.last_sent_display, VerdictDisplay)
        await session.close()
        return checks

    async def test_reel_verdict_is_reused_only_once_confirmed_and_only_for_the_same_audio(
        self,
    ) -> None:
        shared = InMemorySharedVerdicts()
        voice = make_voice_track(6, seed=1)
        late_start = PCM_BYTES_PER_SECOND // 2

        self.assertEqual(await self.watch_reel(shared, voice), 1)
        self.assertEqual(await self.watch_reel(shared, voice), 1)
        self.assertEqual(await self.watch_reel(shared, voice[late_start:]), 0)
        self.assertEqual(await self.watch_reel(shared, make_voice_track(6, seed=2)), 1)
        self.assertEqual([row.agreeing_checks for row in shared.rows], [2, 1])


if __name__ == "__main__":
    unittest.main()
