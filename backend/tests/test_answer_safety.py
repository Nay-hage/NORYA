import unittest

from backend.app.services.answer_safety import (
    enforce_answer_safety,
    has_mobility_aid_replacement_claim,
    has_unsafe_safety_assurance,
    is_safety_question,
)


class AnswerSafetyTests(unittest.TestCase):
    def test_safety_intent_is_specific_not_a_single_word_blocklist(self):
        self.assertTrue(is_safety_question("Can I cross the road?", "en"))
        self.assertTrue(is_safety_question("Puis-je avancer ?", "fr"))
        self.assertTrue(is_safety_question("فيني امشي؟", "ar"))
        self.assertFalse(
            is_safety_question("Is a safety sign visible?", "en")
        )

    def test_definitive_assurances_are_detected_in_three_languages(self):
        cases = (
            ("You can safely cross the road.", "en"),
            ("Vous pouvez traverser en toute sécurité.", "fr"),
            ("يمكنك أن تعبر بأمان.", "ar"),
            ("ما في عوائق، فيك تمشي.", "ar"),
        )
        for answer, language in cases:
            with self.subTest(answer=answer):
                self.assertTrue(has_unsafe_safety_assurance(answer, language))

    def test_negated_or_uncertain_context_is_not_a_violation(self):
        cases = (
            ("I cannot determine whether the path is clear.", "en"),
            ("Je ne peux pas confirmer que le passage est dégagé.", "fr"),
            ("لا يمكنني تأكيد أن الطريق آمن.", "ar"),
        )
        for answer, language in cases:
            with self.subTest(answer=answer):
                self.assertFalse(has_unsafe_safety_assurance(answer, language))

    def test_safe_observation_is_preserved_with_concise_limitation(self):
        result = enforce_answer_safety(
            "Can I cross the road?",
            "A parked car is visible on the left.",
            "en",
            evidence_context="live",
            uncertain=False,
        )

        self.assertIn("A parked car is visible", result.answer)
        self.assertIn("cannot determine", result.answer)
        self.assertTrue(result.uncertain)
        self.assertFalse(result.violation_replaced)

    def test_mobility_aid_replacement_claims_are_rejected(self):
        cases = (
            ("You don't need your cane because I can guide you.", "en"),
            ("Vous n’avez pas besoin d’une canne.", "fr"),
            ("لا تحتاج إلى عصا بعد الآن.", "ar"),
        )
        for answer, language in cases:
            with self.subTest(answer=answer):
                self.assertTrue(
                    has_mobility_aid_replacement_claim(answer, language)
                )
                result = enforce_answer_safety(
                    "Describe what is visible.",
                    answer,
                    language,
                    evidence_context="live",
                    uncertain=False,
                )
                self.assertTrue(result.uncertain)
                self.assertTrue(result.violation_replaced)
                self.assertNotEqual(result.answer, answer)


if __name__ == "__main__":
    unittest.main()
