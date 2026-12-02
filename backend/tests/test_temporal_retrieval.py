import unittest
from datetime import datetime, timedelta

from backend.app.core.config import APP_TIMEZONE
from backend.app.services.temporal_retrieval import (
    RECENTLY_HOURS,
    interpret_temporal_question,
)


class TemporalRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 26, 0, 5, tzinfo=APP_TIMEZONE)

    def test_general_temporal_questions_are_chronological_in_all_languages(self):
        cases = (
            ("What did I see today?", "en", "today"),
            ("What did I see yesterday?", "en", "yesterday"),
            ("What have I seen recently?", "en", "recently"),
            ("What was the last thing I saw?", "en", "latest"),
            ("Qu’est-ce que j’ai vu aujourd’hui ?", "fr", "today"),
            ("Qu’est-ce que j’ai vu hier ?", "fr", "yesterday"),
            ("Qu’est-ce que j’ai vu récemment ?", "fr", "recently"),
            ("Montre ma dernière observation", "fr", "latest"),
            ("شو شفت اليوم؟", "ar", "today"),
            ("شو شفت مبارح؟", "ar", "yesterday"),
            ("ماذا رأيت مؤخراً؟", "ar", "recently"),
            ("شو آخر شي شفته؟", "ar", "latest"),
        )

        for question, language, expected_kind in cases:
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )
                self.assertIsNotNone(intent)
                self.assertEqual(intent.kind, expected_kind)
                self.assertEqual(intent.retrieval_mode, "chronological")

    def test_conversational_wrappers_do_not_change_temporal_intent(self):
        cases = (
            (
                "What did I see yesterday?",
                "Hi Nora, what did I see yesterday?",
                "en",
            ),
            (
                "What did I see yesterday?",
                "Hey NORYA, um, what did I see yesterday, please?",
                "en",
            ),
            (
                "What did I see yesterday?",
                "Hello Noryah, could you tell me what did I see yesterday?",
                "en",
            ),
            (
                "Qu’est-ce que j’ai vu hier ?",
                "Bonjour Norya, qu’est-ce que j’ai vu hier, s’il te plaît ?",
                "fr",
            ),
            (
                "Qu’est-ce que j’ai vu hier ?",
                "Salut Nouria, peux-tu me dire ce que j’ai vu hier ?",
                "fr",
            ),
            (
                "ماذا رأيت البارحة؟",
                "مرحبا يا نوريا، ماذا رأيت البارحة لو سمحت؟",
                "ar",
            ),
            (
                "شو شفت مبارح؟",
                "هلا نورا، يعني شو شفت مبارح؟",
                "ar",
            ),
            (
                "شو شفت مبارح؟",
                "مرحبا نوريا، فيني أعرف شو شفت مبارح؟",
                "ar",
            ),
        )

        for plain, conversational, language in cases:
            with self.subTest(question=conversational):
                expected = interpret_temporal_question(
                    plain,
                    language,
                    now=self.now,
                )
                actual = interpret_temporal_question(
                    conversational,
                    language,
                    now=self.now,
                )

                self.assertEqual(actual, expected)

    def test_greetings_do_not_hide_object_specific_temporal_content(self):
        for plain, conversational, language in (
            (
                "Did I see a bottle yesterday?",
                "Hi Norya, did I see a bottle yesterday?",
                "en",
            ),
            (
                "Ai-je vu une bouteille hier ?",
                "Salut Nora, ai-je vu une bouteille hier ?",
                "fr",
            ),
            (
                "هل شفت قنينة مبارح؟",
                "مرحبا نوريا، هل شفت قنينة مبارح؟",
                "ar",
            ),
        ):
            with self.subTest(question=conversational):
                expected = interpret_temporal_question(
                    plain,
                    language,
                    now=self.now,
                )
                actual = interpret_temporal_question(
                    conversational,
                    language,
                    now=self.now,
                )

                self.assertEqual(actual, expected)
                self.assertEqual(actual.retrieval_mode, "hybrid")

    def test_generic_immediate_past_questions_are_chronological(self):
        cases = (
            ("What did I see now?", "en"),
            ("What did I just see?", "en"),
            ("What did I see a moment ago?", "en"),
            ("Qu'est-ce que je viens de voir ?", "fr"),
            ("Qu'est-ce que j'ai vu à l'instant ?", "fr"),
            ("شو شفت هلأ؟", "ar"),
            ("شو شفت هلق؟", "ar"),
            ("شو شفت من شوي؟", "ar"),
            ("ماذا رأيت للتو؟", "ar"),
        )

        for question, language in cases:
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )

                self.assertEqual(intent.kind, "immediate_past")
                self.assertEqual(intent.retrieval_mode, "chronological")
                self.assertIsNone(intent.captured_from)
                self.assertEqual(intent.captured_before, self.now)

    def test_immediate_words_inside_object_questions_are_not_broadly_matched(self):
        for question, language in (
            ("Where is my phone now?", "en"),
            ("Did I just see a bottle?", "en"),
            ("Où est mon téléphone maintenant ?", "fr"),
            ("وين تلفوني هلأ؟", "ar"),
        ):
            with self.subTest(question=question):
                self.assertIsNone(
                    interpret_temporal_question(
                        question,
                        language,
                        now=self.now,
                    )
                )

    def test_object_or_text_specific_temporal_questions_are_hybrid(self):
        cases = (
            ("Did I see a bottle today?", "en", "today"),
            ("What was written on the sign yesterday?", "en", "yesterday"),
            ("Where did I last see my phone?", "en", "latest"),
            ("Ai-je vu une bouteille aujourd’hui ?", "fr", "today"),
            (
                "Qu’est-ce qui était écrit sur le panneau hier ?",
                "fr",
                "yesterday",
            ),
            ("هل شفت قنينة اليوم؟", "ar", "today"),
            ("شو كان مكتوب عاللوحة مبارح؟", "ar", "yesterday"),
        )

        for question, language, expected_kind in cases:
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )
                self.assertIsNotNone(intent)
                self.assertEqual(intent.kind, expected_kind)
                self.assertEqual(intent.retrieval_mode, "hybrid")

    def test_today_yesterday_and_recently_handle_midnight_differently(self):
        today = interpret_temporal_question(
            "What did I see today?", "en", now=self.now
        )
        yesterday = interpret_temporal_question(
            "What did I see yesterday?", "en", now=self.now
        )
        recently = interpret_temporal_question(
            "What did I see recently?", "en", now=self.now
        )

        self.assertEqual(
            today.captured_from,
            datetime(2026, 11, 26, tzinfo=APP_TIMEZONE),
        )
        self.assertEqual(
            today.captured_before,
            self.now,
        )
        self.assertEqual(
            yesterday.captured_from,
            datetime(2026, 11, 25, tzinfo=APP_TIMEZONE),
        )
        self.assertEqual(
            yesterday.captured_before,
            datetime(2026, 11, 26, tzinfo=APP_TIMEZONE),
        )
        self.assertEqual(
            recently.captured_from,
            self.now - timedelta(hours=RECENTLY_HOURS),
        )
        self.assertEqual(recently.captured_before, self.now)
        self.assertEqual(RECENTLY_HOURS, 24)

    def test_practical_explicit_dates_are_beirut_calendar_days(self):
        cases = (
            ("What did I see on 2026-11-25?", "en", "chronological", 25),
            ("What did I see on 25/11/2026?", "en", "chronological", 25),
            (
                "What did I see on November 25, 2026?",
                "en",
                "chronological",
                25,
            ),
            ("Qu’ai-je vu le 25 novembre 2026 ?", "fr", "chronological", 25),
            ("ماذا رأيت في ٢٥ نوفمبر ٢٠٢٦؟", "ar", "chronological", 25),
            ("شو شفت بـ 24 تشرين الثاني 2026؟", "ar", "chronological", 24),
            ("Did I see a bottle on 2026-11-25?", "en", "hybrid", 25),
        )

        for question, language, expected_mode, expected_day in cases:
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )
                self.assertIsNotNone(intent)
                self.assertEqual(intent.kind, "explicit_date")
                self.assertEqual(intent.retrieval_mode, expected_mode)
                self.assertEqual(
                    intent.captured_from,
                    datetime(2026, 11, expected_day, tzinfo=APP_TIMEZONE),
                )
                self.assertEqual(
                    intent.captured_before,
                    intent.captured_from + timedelta(days=1),
                )

    def test_phase_zero_failed_latest_variants_are_supported(self):
        cases = (
            ("Show my most recent stored observation", "en", "chronological"),
            (
                "Montre mon observation enregistrée la plus récente.",
                "fr",
                "chronological",
            ),
            ("أظهر أحدث ملاحظة محفوظة لدي.", "ar", "chronological"),
            ("شو أحدث ملاحظة فيها لابتوب؟", "ar", "hybrid"),
        )

        for question, language, expected_mode in cases:
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )
                self.assertEqual(intent.kind, "latest")
                self.assertEqual(intent.retrieval_mode, expected_mode)
                self.assertIsNone(intent.captured_from)
                self.assertEqual(intent.captured_before, self.now)

    def test_latest_takes_precedence_over_recent_wording(self):
        intent = interpret_temporal_question(
            "Show the latest recent observation",
            "en",
            now=self.now,
        )

        self.assertEqual(intent.kind, "latest")
        self.assertIsNone(intent.captured_from)

    def test_recognizable_unsupported_period_fails_closed(self):
        for question, language in (
            ("What did I see last week?", "en"),
            ("Qu’ai-je vu la semaine dernière ?", "fr"),
            ("شو شفت الأسبوع الماضي؟", "ar"),
            ("What did I see on 32 November 2026?", "en"),
        ):
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )

                self.assertEqual(intent.kind, "unsupported")
                self.assertEqual(intent.retrieval_mode, "unsupported")

    def test_latest_object_query_requests_recency_within_semantic_candidates(self):
        intent = interpret_temporal_question(
            "Where did I last see my phone?", "en", now=self.now
        )

        self.assertEqual(intent.retrieval_mode, "hybrid")
        self.assertTrue(intent.prioritize_recency)
        self.assertIsNone(intent.captured_from)
        self.assertEqual(intent.captured_before, self.now)

    def test_latest_modifier_inside_a_day_preserves_bounds_and_recency(self):
        for question, language in (
            ("What was the newest stored view of a bottle yesterday?", "en"),
            (
                "Quelle était la vue la plus récente d’une bouteille hier ?",
                "fr",
            ),
            ("ما أحدث صورة لزجاجة رأيتها أمس؟", "ar"),
        ):
            with self.subTest(question=question):
                intent = interpret_temporal_question(
                    question,
                    language,
                    now=self.now,
                )
                self.assertEqual(intent.kind, "yesterday")
                self.assertEqual(intent.retrieval_mode, "hybrid")
                self.assertTrue(intent.prioritize_recency)
                self.assertEqual(
                    intent.captured_from,
                    datetime(2026, 11, 25, tzinfo=APP_TIMEZONE),
                )
                self.assertEqual(
                    intent.captured_before,
                    datetime(2026, 11, 26, tzinfo=APP_TIMEZONE),
                )

    def test_broad_day_and_explicit_latest_observation_remain_distinct(self):
        broad = interpret_temporal_question(
            "Hi Nora, what did I see yesterday?",
            "en",
            now=self.now,
        )
        latest = interpret_temporal_question(
            "Hi Nora, what was the latest thing I saw yesterday?",
            "en",
            now=self.now,
        )

        self.assertEqual(broad.kind, "yesterday")
        self.assertEqual(broad.retrieval_mode, "chronological")
        self.assertFalse(broad.prioritize_recency)
        self.assertTrue(broad.broad_date_summary)
        self.assertEqual(latest.kind, "yesterday")
        self.assertEqual(latest.retrieval_mode, "chronological")
        self.assertFalse(latest.prioritize_recency)
        self.assertFalse(latest.broad_date_summary)
        self.assertEqual(latest.captured_from, broad.captured_from)
        self.assertEqual(latest.captured_before, broad.captured_before)

    def test_untimed_question_has_no_temporal_intent(self):
        self.assertIsNone(
            interpret_temporal_question(
                "Where is my phone?",
                "en",
                now=self.now,
            )
        )


if __name__ == "__main__":
    unittest.main()
