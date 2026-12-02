import asyncio
import tempfile
import threading
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from backend.app.core.config import APP_TIMEZONE
from backend.app.services import question_answering
from backend.app.services.live_sessions import LiveQuestionSnapshot
from backend.app.services.performance_telemetry import performance_telemetry
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionProviderMetrics,
)


def result(
    frame_id,
    filename,
    similarity=0.8,
    object_detections=None,
    ocr_results=None,
    timestamp="2026-11-16T12:00:00",
):
    return {
        "id": frame_id,
        "filename": filename,
        "timestamp": timestamp,
        "similarity": similarity,
        "object_detections": object_detections or [],
        "ocr_results": ocr_results or [],
    }


def jpeg_image():
    image = np.full((80, 120, 3), 220, dtype=np.uint8)
    cv2.rectangle(image, (20, 15), (100, 65), (40, 40, 40), 3)
    encoded, content = cv2.imencode(".jpg", image)
    if not encoded:
        raise RuntimeError("Could not encode test image")
    return content.tobytes()


class QuestionAnsweringTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.capture_patch = patch.object(
            question_answering, "CAPTURED_FRAMES", self.directory
        )
        self.capture_patch.start()

    def tearDown(self):
        self.capture_patch.stop()
        self.temporary_directory.cleanup()

    def run_answer(self, question, language, provider, max_images=3):
        return asyncio.run(
            question_answering.answer_question(
                question,
                language,
                provider,
                max_images=max_images,
            )
        )

    def test_languages_and_context_safe_image_limit(self):
        retrieval = []

        for frame_id in range(1, 5):
            filename = f"{frame_id}.jpg"
            (self.directory / filename).write_bytes(b"image")
            retrieval.append(result(frame_id, filename))

        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "Grounded answer",
            False,
            (1, 2),
            ("object",),
        )

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(
                question_answering,
                "semantic_search",
                side_effect=lambda embedding, limit, **kwargs: retrieval[:limit],
            ) as search,
        ):
            for language in ("en", "fr", "ar"):
                answer = self.run_answer("  Where is it?  ", language, provider)
                self.assertEqual(answer.language, language)
                self.assertEqual(len(answer.evidence), 2)

        self.assertTrue(all(call.args[1] == 6 for call in search.call_args_list))
        self.assertTrue(all(len(call.args[2]) == 2 for call in provider.answer.call_args_list))

    def test_missing_images_are_filtered_without_fabricated_ids(self):
        (self.directory / "present.jpg").write_bytes(b"image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "Visible evidence only",
            True,
            (1,),
            ("object",),
        )
        retrieval = [result(10, "missing.jpg"), result(20, "present.jpg")]

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(question_answering, "semantic_search", return_value=retrieval),
        ):
            answer = self.run_answer("Question", "en", provider)

        self.assertEqual([item.frame_id for item in answer.evidence], [20])
        self.assertTrue(answer.uncertain)

    def test_image_bytes_and_metadata_remain_aligned(self):
        (self.directory / "first.jpg").write_bytes(b"first-image")
        (self.directory / "second.jpg").write_bytes(b"second-image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "Grounded answer",
            False,
            (2,),
            ("cup",),
        )
        retrieval = [
            result(
                10,
                "first.jpg",
                object_detections=[{"label": "person", "confidence": 0.91}],
                ocr_results=[
                    {
                        "recognized_text": "EXIT",
                        "language": "en",
                        "confidence": 0.88,
                    }
                ],
            ),
            result(
                20,
                "second.jpg",
                object_detections=[{"label": "cup", "confidence": 0.82}],
            ),
        ]

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(question_answering, "semantic_search", return_value=retrieval),
        ):
            answer = self.run_answer("What is visible?", "en", provider)

        images = provider.answer.call_args.args[2]
        self.assertEqual([image.frame_id for image in images], [10, 20])
        self.assertEqual(
            [image.timestamp for image in images],
            ["2026-11-16T12:00:00", "2026-11-16T12:00:00"],
        )
        self.assertEqual(
            [image.content for image in images],
            [b"first-image", b"second-image"],
        )
        self.assertEqual(images[0].detections[0].label, "person")
        self.assertEqual(images[0].detections[0].confidence, 0.91)
        self.assertEqual(images[0].ocr_results[0].recognized_text, "EXIT")
        self.assertEqual(images[1].detections[0].label, "cup")
        self.assertEqual([item.frame_id for item in answer.evidence], [20])

    def test_low_confidence_yolo_label_is_not_sent_as_qwen_evidence(self):
        (self.directory / "frame-362.jpg").write_bytes(b"laptop image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "A laptop is visible.",
            False,
            (1,),
            ("laptop",),
        )
        retrieval = [
            result(
                362,
                "frame-362.jpg",
                object_detections=[
                    {"label": "cell phone", "confidence": 0.607735},
                ],
                timestamp="2026-11-28T04:34:53.880145+02:00",
            )
        ]

        with (
            patch.object(
                question_answering,
                "chronological_search",
                return_value=retrieval,
            ),
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "What did I see yesterday?",
                    "en",
                    provider,
                    now=datetime(
                        2026,
                        11,
                        29,
                        13,
                        12,
                        tzinfo=APP_TIMEZONE,
                    ),
                )
            )

        sent_image = provider.answer.call_args.args[2][0]
        self.assertEqual(sent_image.detections, ())
        self.assertEqual([item.frame_id for item in answer.evidence], [362])

    def test_duplicate_filter_preserves_image_metadata_and_evidence_alignment(self):
        content = jpeg_image()
        (self.directory / "old.jpg").write_bytes(content)
        (self.directory / "new.jpg").write_bytes(content)
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "The phone was last seen in a hand.",
            False,
            (1,),
            ("person", "cell phone"),
        )
        detections = [
            {"label": "person", "confidence": 0.9},
            {"label": "cell phone", "confidence": 0.8},
        ]
        retrieval = [
            result(
                10,
                "old.jpg",
                similarity=0.95,
                object_detections=detections,
                timestamp="2026-11-16T12:00:00+02:00",
            ),
            result(
                20,
                "new.jpg",
                similarity=0.85,
                object_detections=detections,
                timestamp="2026-11-16T12:05:00+02:00",
            ),
        ]

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(question_answering, "semantic_search", return_value=retrieval),
        ):
            answer = self.run_answer(
                "Where did I last see my phone?",
                "en",
                provider,
            )

        sent_images = provider.answer.call_args.args[2]
        self.assertEqual([image.frame_id for image in sent_images], [20])
        self.assertEqual(sent_images[0].detections[1].label, "cell phone")
        self.assertEqual([item.frame_id for item in answer.evidence], [20])
        self.assertIn("last seen", answer.answer)

    def test_empty_retrieval_returns_localized_uncertainty(self):
        provider = Mock()

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(question_answering, "semantic_search", return_value=[]),
        ):
            answer = self.run_answer("أين هاتفي؟", "ar", provider)

        self.assertEqual(answer.evidence, [])
        self.assertTrue(answer.uncertain)
        provider.answer.assert_not_called()

    def test_temporal_no_results_never_falls_back_to_old_frames(self):
        provider = Mock()
        now = datetime(2026, 11, 21, 15, 30, tzinfo=APP_TIMEZONE)

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError(
                    "general temporal questions must not require E5"
                ),
            ),
            patch.object(
                question_answering,
                "chronological_search",
                return_value=[],
            ) as search,
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "شو شفت اليوم؟",
                    "ar",
                    provider,
                    now=now,
                )
            )

        self.assertEqual(
            answer.answer,
            question_answering.NO_TEMPORAL_EVIDENCE_ANSWERS["ar"],
        )
        self.assertTrue(answer.uncertain)
        self.assertEqual(answer.evidence, [])
        provider.answer.assert_not_called()
        self.assertEqual(search.call_args.args, (6,))
        self.assertEqual(
            search.call_args.kwargs,
            {
                "captured_from": datetime(
                    2026,
                    11,
                    21,
                    tzinfo=APP_TIMEZONE,
                ),
                "captured_before": datetime(
                    2026,
                    11,
                    21,
                    15,
                    30,
                    tzinfo=APP_TIMEZONE,
                ),
            },
        )

    def test_reported_greeting_variant_uses_identical_temporal_evidence(self):
        (self.directory / "frame-438.jpg").write_bytes(b"newest clear image")
        (self.directory / "frame-437.jpg").write_bytes(b"older image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "People, chairs, a cup, and a bottle are visible.",
            False,
            (1,),
            ("person", "chair", "cup", "bottle"),
        )
        now = datetime(2026, 11, 29, 13, 12, tzinfo=APP_TIMEZONE)
        retrieval = [
            result(
                438,
                "frame-438.jpg",
                similarity=0.0,
                timestamp="2026-11-28T23:50:30.712915+02:00",
            ),
            result(
                437,
                "frame-437.jpg",
                similarity=0.0,
                timestamp="2026-11-28T23:50:24.427943+02:00",
            ),
        ]

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError(
                    "greetings must not force broad date questions into E5"
                ),
            ),
            patch.object(
                question_answering,
                "semantic_search",
                side_effect=AssertionError(
                    "greetings must not force broad date questions into semantics"
                ),
            ),
            patch.object(
                question_answering,
                "chronological_search",
                return_value=retrieval,
            ) as chronological,
        ):
            plain = asyncio.run(
                question_answering.answer_question(
                    "What did I see yesterday?",
                    "en",
                    provider,
                    now=now,
                )
            )
            conversational = asyncio.run(
                question_answering.answer_question(
                    "Hi Nora, what did I see yesterday ?",
                    "en",
                    provider,
                    now=now,
                )
            )

        self.assertEqual(
            [item.frame_id for item in plain.evidence],
            [438],
        )
        self.assertEqual(conversational.evidence, plain.evidence)
        self.assertEqual(
            [call.args[0] for call in provider.answer.call_args_list],
            [
                "What did I see yesterday?",
                "Hi Nora, what did I see yesterday ?",
            ],
        )
        self.assertEqual(chronological.call_count, 2)
        for call in chronological.call_args_list:
            self.assertEqual(
                call.kwargs,
                {
                    "captured_from": datetime(
                        2026,
                        11,
                        28,
                        tzinfo=APP_TIMEZONE,
                    ),
                    "captured_before": datetime(
                        2026,
                        11,
                        29,
                        tzinfo=APP_TIMEZONE,
                    ),
                },
            )

    def test_empty_temporal_period_is_localized_in_all_languages(self):
        cases = (
            ("What did I see today?", "en"),
            ("What did I just see?", "en"),
            ("Qu’est-ce que j’ai vu aujourd’hui ?", "fr"),
            ("Qu'est-ce que je viens de voir ?", "fr"),
            ("شو شفت اليوم؟", "ar"),
            ("شو شفت هلأ؟", "ar"),
        )
        provider = Mock()

        with patch.object(
            question_answering,
            "chronological_search",
            return_value=[],
        ):
            for question, language in cases:
                with self.subTest(language=language):
                    answer = self.run_answer(question, language, provider)
                    self.assertEqual(
                        answer.answer,
                        question_answering.NO_TEMPORAL_EVIDENCE_ANSWERS[
                            language
                        ],
                    )
                    self.assertTrue(answer.uncertain)
                    self.assertEqual(answer.evidence, [])

        provider.answer.assert_not_called()

    def test_record_19_immediate_past_retrieves_frame_322_chronologically(self):
        (self.directory / "future.jpg").write_bytes(b"future")
        (self.directory / "frame-322.jpg").write_bytes(b"newest stored")
        (self.directory / "frame-320.jpg").write_bytes(b"older stored")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "Several people are visible near a table.",
            False,
            (1,),
            ("people", "table"),
        )
        request_time = datetime(
            2026,
            11,
            27,
            0,
            49,
            27,
            212337,
            tzinfo=APP_TIMEZONE,
        )
        retrieval = [
            result(
                323,
                "future.jpg",
                timestamp="2026-11-27T00:50:00",
            ),
            result(
                322,
                "frame-322.jpg",
                timestamp="2026-11-27T00:48:28.873586",
            ),
            result(
                320,
                "frame-320.jpg",
                timestamp="2026-11-27T00:42:23.436749",
            ),
        ]

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError(
                    "immediate-past questions must not require E5"
                ),
            ),
            patch.object(
                question_answering,
                "semantic_search",
                side_effect=AssertionError(
                    "immediate-past questions must not use semantics"
                ),
            ),
            patch.object(
                question_answering,
                "chronological_search",
                return_value=retrieval,
            ) as search,
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "What did I see now?",
                    "en",
                    provider,
                    now=request_time,
                )
            )

        search.assert_called_once_with(
            6,
            captured_from=None,
            captured_before=request_time,
        )
        sent_images = provider.answer.call_args.args[2]
        self.assertEqual([image.frame_id for image in sent_images], [322])
        self.assertEqual([item.frame_id for item in answer.evidence], [322])
        self.assertNotIn("233", answer.answer)
        self.assertIn("November 27, 2026 at 12:48 AM", answer.answer)
        self.assertIn("less than one minute before this question", answer.answer)
        self.assertIn("In a stored image:", answer.answer)

    def test_old_latest_observation_reports_capture_time_and_age(self):
        (self.directory / "old-latest.jpg").write_bytes(b"old image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "A bottle and laptop are visible.",
            False,
            (1,),
            ("bottle", "laptop"),
        )
        request_time = datetime(
            2026,
            11,
            27,
            0,
            49,
            27,
            tzinfo=APP_TIMEZONE,
        )

        with patch.object(
            question_answering,
            "chronological_search",
            return_value=[
                result(
                    233,
                    "old-latest.jpg",
                    timestamp="2026-11-26T00:28:54.303851",
                )
            ],
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "What did I just see?",
                    "en",
                    provider,
                    now=request_time,
                )
            )

        self.assertIn("November 26, 2026 at 12:28 AM", answer.answer)
        self.assertIn("about 1 day before this question", answer.answer)

    def test_latest_observation_context_is_localized(self):
        captured_at = "2026-11-27T00:42:23.436749"
        reference_time = datetime(
            2026,
            11,
            27,
            0,
            49,
            27,
            tzinfo=APP_TIMEZONE,
        )
        cases = (
            ("en", "November 27, 2026 at 12:42 AM", "7 minutes"),
            ("fr", "27 novembre 2026 à 00:42", "7 minutes"),
            ("ar", "27 نوفمبر 2026 الساعة 00:42", "7 دقائق"),
        )

        for language, expected_time, expected_age in cases:
            with self.subTest(language=language):
                answer = question_answering._add_latest_observation_context(
                    "answer",
                    language,
                    captured_at,
                    reference_time,
                )
                self.assertIn(expected_time, answer)
                self.assertIn(expected_age, answer)

    def test_temporal_bounds_are_rechecked_and_only_one_capture_reaches_qwen(self):
        for filename in ("recent.jpg", "old.jpg", "recent-second.jpg"):
            (self.directory / filename).write_bytes(b"image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "A bottle and laptop are visible.",
            False,
            (1,),
            ("bottle", "laptop"),
        )
        retrieval = [
            result(
                233,
                "recent.jpg",
                timestamp="2026-11-26T00:28:54.303851",
            ),
            result(
                211,
                "old.jpg",
                timestamp="2026-11-23T01:23:54.654488",
            ),
            result(
                232,
                "recent-second.jpg",
                timestamp="2026-11-25T23:55:47.687837",
            ),
        ]
        now = datetime(2026, 11, 26, 0, 55, tzinfo=APP_TIMEZONE)

        with patch.object(
            question_answering,
            "chronological_search",
            return_value=retrieval,
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "What did I see recently?",
                    "en",
                    provider,
                    now=now,
                )
            )

        sent_images = provider.answer.call_args.args[2]
        self.assertEqual([image.frame_id for image in sent_images], [233])
        self.assertEqual([item.frame_id for item in answer.evidence], [233])

    def test_arabic_yesterday_answer_localizes_canonical_object_labels(self):
        (self.directory / "frame-230.jpg").write_bytes(b"image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "لaptop وbottle",
            False,
            (1,),
            ("laptop", "bottle"),
        )
        now = datetime(2026, 11, 26, 13, 11, tzinfo=APP_TIMEZONE)
        retrieval = [
            result(
                230,
                "frame-230.jpg",
                timestamp="2026-11-25T23:55:27.757815",
                object_detections=[
                    {"label": "laptop", "confidence": 0.86},
                    {"label": "bottle", "confidence": 0.82},
                ],
            )
        ]

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError(
                    "generic Arabic date questions must not require E5"
                ),
            ),
            patch.object(
                question_answering,
                "chronological_search",
                return_value=retrieval,
            ) as search,
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "ماذا رأيت البارحة؟",
                    "ar",
                    provider,
                    now=now,
                )
            )

        search.assert_called_once_with(
            6,
            captured_from=datetime(2026, 11, 25, tzinfo=APP_TIMEZONE),
            captured_before=datetime(2026, 11, 26, tzinfo=APP_TIMEZONE),
        )
        self.assertEqual([item.frame_id for item in answer.evidence], [230])
        self.assertIn("حاسوب محمول", answer.answer)
        self.assertIn("زجاجة", answer.answer)
        self.assertNotIn("laptop", answer.answer)
        self.assertNotIn("bottle", answer.answer)

    def test_general_temporal_search_can_use_frame_without_embedding(self):
        (self.directory / "latest.jpg").write_bytes(b"latest image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "In the latest stored image, a bottle is visible.",
            False,
            (1,),
            ("bottle",),
        )
        retrieval = [
            result(
                224,
                "latest.jpg",
                similarity=0.0,
                object_detections=[{"label": "bottle", "confidence": 0.8}],
            )
        ]

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError(
                    "general temporal questions must not require E5"
                ),
            ),
            patch.object(
                question_answering,
                "semantic_search",
                side_effect=AssertionError(
                    "general temporal questions must use chronology"
                ),
            ),
            patch.object(
                question_answering,
                "chronological_search",
                return_value=retrieval,
            ) as search,
        ):
            now = datetime(2026, 11, 26, 0, 5, tzinfo=APP_TIMEZONE)
            answer = asyncio.run(
                question_answering.answer_question(
                    "What was the last thing I saw?",
                    "en",
                    provider,
                    now=now,
                )
            )

        search.assert_called_once_with(
            6,
            captured_from=None,
            captured_before=now,
        )
        self.assertEqual([item.frame_id for item in answer.evidence], [224])
        self.assertEqual(answer.evidence[0].similarity, 0.0)

    def test_combined_temporal_semantic_search_filters_before_ranking(self):
        provider = Mock()
        now = datetime(2026, 11, 26, 0, 5, tzinfo=APP_TIMEZONE)

        with (
            patch.object(
                question_answering,
                "embed_query",
                return_value=[0.0] * 384,
            ),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[],
            ) as search,
        ):
            asyncio.run(
                question_answering.answer_question(
                    "Did I see a bottle yesterday?",
                    "en",
                    provider,
                    now=now,
                )
            )

        search.assert_called_once_with(
            [0.0] * 384,
            6,
            captured_from=datetime(2026, 11, 25, tzinfo=APP_TIMEZONE),
            captured_before=datetime(2026, 11, 26, tzinfo=APP_TIMEZONE),
            prioritize_recency=False,
        )

    def test_latest_object_search_expands_semantic_candidate_pool(self):
        provider = Mock()
        now = datetime(2026, 11, 26, 0, 5, tzinfo=APP_TIMEZONE)

        with (
            patch.object(
                question_answering,
                "embed_query",
                return_value=[0.0] * 384,
            ),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[],
            ) as search,
        ):
            asyncio.run(
                question_answering.answer_question(
                    "Where did I last see my phone?",
                    "en",
                    provider,
                    now=now,
                )
            )

        search.assert_called_once_with(
            [0.0] * 384,
            6,
            captured_from=None,
            captured_before=now,
            prioritize_recency=True,
            candidate_limit=(
                question_answering.VISION_TEMPORAL_SEMANTIC_CANDIDATES
            ),
        )

    def test_unsupported_temporal_period_returns_uncertainty_without_search(self):
        for question, language in (
            ("What did I see last week?", "en"),
            ("Qu’ai-je vu la semaine dernière ?", "fr"),
            ("شو شفت الأسبوع الماضي؟", "ar"),
        ):
            with self.subTest(language=language):
                provider = Mock()
                with (
                    patch.object(question_answering, "embed_query") as embed,
                    patch.object(question_answering, "semantic_search") as search,
                ):
                    answer = self.run_answer(question, language, provider)

                self.assertTrue(answer.uncertain)
                self.assertEqual(answer.evidence, [])
                self.assertEqual(
                    answer.answer,
                    question_answering.UNSUPPORTED_TEMPORAL_ANSWERS[language],
                )
                embed.assert_not_called()
                search.assert_not_called()
                provider.answer.assert_not_called()

    def test_untimed_question_preserves_plain_semantic_search(self):
        provider = Mock()

        with (
            patch.object(
                question_answering,
                "embed_query",
                return_value=[0.0] * 384,
            ),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[],
            ) as search,
        ):
            self.run_answer("Where is my phone?", "en", provider)

        search.assert_called_once_with([0.0] * 384, 6)

    def test_current_location_wording_in_memory_preserves_semantic_search(self):
        provider = Mock()

        with (
            patch.object(
                question_answering,
                "embed_query",
                return_value=[0.0] * 384,
            ),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[],
            ) as search,
            patch.object(
                question_answering,
                "chronological_search",
            ) as chronological,
        ):
            self.run_answer("Where is my phone now?", "en", provider)

        search.assert_called_once_with([0.0] * 384, 6)
        chronological.assert_not_called()

    def test_live_question_uses_explicit_snapshot_without_semantic_search(self):
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            "A bottle is visible.",
            False,
            (1,),
            ("bottle",),
        )
        snapshot = LiveQuestionSnapshot(
            content=b"current-camera-image",
            captured_at=datetime(2026, 11, 21, 14, 14, 10, tzinfo=UTC),
            frame_id=60,
            sequence=7,
            object_detections=(
                {"label": "bottle", "confidence": 0.88},
            ),
            ocr_results=(
                {
                    "recognized_text": "WATER",
                    "language": "en",
                    "confidence": 0.92,
                },
            ),
        )

        with (
            patch.object(
                question_answering,
                "embed_query",
                side_effect=AssertionError("live questions must not use E5"),
            ),
            patch.object(
                question_answering,
                "semantic_search",
                side_effect=AssertionError(
                    "live questions must not search historical frames"
                ),
            ),
        ):
            answer = asyncio.run(
                question_answering.answer_live_question(
                    "What is visible?",
                    "en",
                    provider,
                    snapshot,
                )
            )

        self.assertEqual(answer.answer, "A bottle is visible.")
        self.assertFalse(answer.uncertain)
        self.assertEqual(answer.evidence.frame_id, 60)
        self.assertEqual(
            answer.evidence.captured_at,
            "2026-11-21T14:14:10+00:00",
        )
        images = provider.answer.call_args.args[2]
        self.assertEqual(images[0].content, b"current-camera-image")
        self.assertEqual(images[0].detections[0].label, "bottle")
        self.assertEqual(images[0].ocr_results[0].recognized_text, "WATER")
        self.assertEqual(
            provider.answer.call_args.kwargs,
            {
                "evidence_context": "live",
            },
        )

    def test_historical_request_records_stage_and_provider_telemetry(self):
        (self.directory / "frame.jpg").write_bytes(b"image")
        provider = Mock()
        provider.answer.return_value = VisionAnswer(
            answer="A bottle is visible.",
            uncertain=False,
            supported_image_indices=(1,),
            visible_objects=("bottle",),
            provider_metrics=VisionProviderMetrics(
                model_identifier="local-qwen",
                model_loading_ms=1.0,
                prompt_evaluation_ms=20.0,
                token_generation_ms=10.0,
                input_tokens=100,
                output_tokens=20,
            ),
        )
        performance_telemetry.clear()

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[result(30, "frame.jpg")],
            ),
        ):
            self.run_answer("Private question text", "en", provider)

        event = performance_telemetry.snapshot()[-1]
        self.assertEqual(event.request_type, "historical")
        self.assertEqual(event.outcome, "success")
        self.assertEqual(event.evidence_image_count, 1)
        self.assertEqual(event.input_tokens, 100)
        self.assertEqual(event.output_tokens, 20)
        self.assertIn("e5_embedding", event.stages_ms)
        self.assertIn("database_retrieval", event.stages_ms)
        self.assertIn("image_preparation", event.stages_ms)
        self.assertIn("answer_validation", event.stages_ms)
        self.assertNotIn("Private question text", repr(event))

    def test_live_and_historical_requests_share_global_inference_limit(self):
        (self.directory / "frame.jpg").write_bytes(b"image")
        snapshot = LiveQuestionSnapshot(
            content=b"live-image",
            captured_at=datetime(2026, 11, 21, 14, 14, 10, tzinfo=UTC),
            frame_id=60,
            sequence=7,
        )

        class TrackingProvider:
            def __init__(self):
                self.active = 0
                self.maximum_active = 0
                self.lock = threading.Lock()

            def answer(self, *args, **kwargs):
                with self.lock:
                    self.active += 1
                    self.maximum_active = max(self.maximum_active, self.active)
                time.sleep(0.03)
                with self.lock:
                    self.active -= 1
                return VisionAnswer(
                    "A bottle is visible.",
                    False,
                    (1,),
                    ("bottle",),
                )

        provider = TrackingProvider()

        async def run_both():
            return await asyncio.gather(
                question_answering.answer_question(
                    "What is visible?",
                    "en",
                    provider,
                ),
                question_answering.answer_live_question(
                    "What is visible?",
                    "en",
                    provider,
                    snapshot,
                ),
            )

        with (
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[result(30, "frame.jpg")],
            ),
        ):
            asyncio.run(run_both())

        self.assertEqual(provider.maximum_active, 1)

    def test_oversized_images_are_not_sent_to_provider(self):
        (self.directory / "large.jpg").write_bytes(b"oversized")
        provider = Mock()

        with (
            patch.object(question_answering, "VISION_MAX_IMAGE_BYTES", 4),
            patch.object(question_answering, "embed_query", return_value=[0.0] * 384),
            patch.object(
                question_answering,
                "semantic_search",
                return_value=[result(30, "large.jpg")],
            ),
        ):
            answer = self.run_answer("Question", "en", provider)

        self.assertEqual(answer.evidence, [])
        self.assertTrue(answer.uncertain)
        provider.answer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
