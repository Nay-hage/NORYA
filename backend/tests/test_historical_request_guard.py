import asyncio
import unittest
from unittest.mock import Mock, patch

from backend.app.services import question_answering
from backend.app.services.historical_request_guard import (
    clarify_historical_request,
)


class HistoricalRequestGuardTests(unittest.TestCase):
    def test_camera_commands_are_recognized_in_all_languages(self):
        cases = (
            ("Can you open the camera?", "en"),
            ("Hey Norya, please turn on the camera", "en"),
            ("Peux-tu ouvrir la caméra ?", "fr"),
            ("Norya, allume la caméra", "fr"),
            ("فيك تفتح الكاميرا؟", "ar"),
            ("يا نوريا شغلي الكاميرا", "ar"),
            ("فيك الكاميرا", "ar"),
        )
        for question, language in cases:
            with self.subTest(question=question):
                decision = clarify_historical_request(question, language)
                self.assertIsNotNone(decision)
                self.assertEqual(decision.reason, "camera_command")

    def test_wake_only_and_clear_fragments_are_incomplete(self):
        cases = (
            ("Hey Norya, hey Norya", "en"),
            ("Hey Nadia, hey Nadia", "en"),
            ("Bonjour Norya", "fr"),
            ("مرحبا يا نوريا", "ar"),
            ("هلا ناديا", "ar"),
            ("Can you please", "en"),
            ("Open", "en"),
            ("Peux-tu", "fr"),
            ("لو سمحت", "ar"),
        )
        for question, language in cases:
            with self.subTest(question=question):
                decision = clarify_historical_request(question, language)
                self.assertIsNotNone(decision)
                self.assertEqual(decision.reason, "incomplete")

    def test_legitimate_historical_questions_are_not_blocked(self):
        cases = (
            ("Where did I see the camera?", "en"),
            ("What did I see yesterday?", "en"),
            ("Où ai-je vu la caméra ?", "fr"),
            ("Qu’est-ce que j’ai vu hier ?", "fr"),
            ("وين شفت الكاميرا؟", "ar"),
            ("ماذا رأيت البارحة؟", "ar"),
        )
        for question, language in cases:
            with self.subTest(question=question):
                self.assertIsNone(
                    clarify_historical_request(question, language)
                )

    def test_guard_returns_clarification_without_retrieval_or_provider(self):
        provider = Mock()
        with (
            patch.object(question_answering, "embed_query") as embed,
            patch.object(question_answering, "semantic_search") as search,
        ):
            answer = asyncio.run(
                question_answering.answer_question(
                    "فيك تفتح الكاميرا؟",
                    "ar",
                    provider,
                )
            )

        self.assertTrue(answer.uncertain)
        self.assertEqual(answer.evidence, [])
        self.assertIn("الكاميرا", answer.answer)
        embed.assert_not_called()
        search.assert_not_called()
        provider.answer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
