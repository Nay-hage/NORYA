import unittest

from backend.app.services.answer_validation import (
    LOCALIZED_LIVE_UNCERTAINTY_ANSWERS,
    LOCALIZED_UNCERTAINTY_ANSWERS,
    validate_vision_answer,
)
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionDetection,
    VisionImage,
    VisionProviderResponseError,
)


def image(*detections):
    return VisionImage(
        frame_id=32,
        timestamp="2026-11-16T12:00:00",
        content=b"image",
        detections=tuple(
            VisionDetection(label, confidence)
            for label, confidence in detections
        ),
    )


class AnswerValidationTests(unittest.TestCase):
    def test_valid_supported_phone_location_answer_is_preserved(self):
        generated = VisionAnswer(
            "The phone was last seen on the table.",
            False,
            (1,),
            ("phone", "table"),
        )

        result = validate_vision_answer(generated, "en", [image()])

        self.assertEqual(
            result.answer,
            "In a stored image: The phone was last seen on the table.",
        )
        self.assertIn("was last seen", result.answer)
        self.assertFalse(result.uncertain)
        self.assertEqual(result.supported_image_indices, (1,))

    def test_historical_context_is_localized(self):
        cases = {
            "en": ("A person is holding a cup.", "In a stored image:"),
            "fr": ("Une personne tient une tasse.", "Dans une image enregistrée :"),
            "ar": ("يظهر شخص يحمل كوبًا.", "في صورة محفوظة،"),
        }

        for language, (answer, prefix) in cases.items():
            with self.subTest(language=language):
                result = validate_vision_answer(
                    VisionAnswer(answer, False, (1,), ("person", "cup")),
                    language,
                    [image()],
                )

                self.assertEqual(result.answer, f"{prefix} {answer}")
                self.assertFalse(result.uncertain)

    def test_invalid_image_reference_is_rejected(self):
        generated = VisionAnswer("Answer", False, (2,), ("phone",))

        with self.assertRaises(VisionProviderResponseError):
            validate_vision_answer(generated, "en", [image()])

    def test_empty_support_returns_localized_uncertainty(self):
        for language in ("en", "fr", "ar"):
            with self.subTest(language=language):
                generated = VisionAnswer("Confident answer", False, (), ("phone",))
                result = validate_vision_answer(generated, language, [image()])

                self.assertEqual(
                    result.answer,
                    LOCALIZED_UNCERTAINTY_ANSWERS[language],
                )
                self.assertTrue(result.uncertain)
                self.assertEqual(result.supported_image_indices, ())

    def test_confident_whole_scene_false_negative_forces_uncertainty(self):
        cases = {
            "en": "Nothing is visible in the image.",
            "fr": "Rien n’est visible dans l’image.",
            "ar": "لا يوجد شيء أمامك في الصورة.",
        }

        for language, answer in cases.items():
            with self.subTest(language=language):
                generated = VisionAnswer(answer, False, (1,), ())
                result = validate_vision_answer(
                    generated,
                    language,
                    [image(("person", 0.91), ("couch", 0.84))],
                )

                self.assertEqual(
                    result.answer,
                    LOCALIZED_UNCERTAINTY_ANSWERS[language],
                )
                self.assertTrue(result.uncertain)

    def test_specific_object_absence_is_not_an_empty_scene_claim(self):
        generated = VisionAnswer(
            "No phone is visible.",
            False,
            (1,),
            ("person", "couch"),
        )

        result = validate_vision_answer(
            generated,
            "en",
            [image(("person", 0.91), ("couch", 0.84))],
        )

        self.assertEqual(
            result.answer,
            "In a stored image: No phone is visible.",
        )
        self.assertFalse(result.uncertain)

    def test_yolo_disagreement_does_not_override_visible_answer(self):
        generated = VisionAnswer(
            "A chair is visible.",
            False,
            (1,),
            ("chair",),
        )

        result = validate_vision_answer(
            generated,
            "en",
            [image(("cat", 0.95))],
        )

        self.assertEqual(
            result.answer,
            "In a stored image: A chair is visible.",
        )
        self.assertFalse(result.uncertain)

    def test_live_answer_has_no_historical_prefix_and_localizes_uncertainty(self):
        supported = validate_vision_answer(
            VisionAnswer(
                "A water bottle is visible.",
                False,
                (1,),
                ("bottle",),
            ),
            "en",
            [image()],
            evidence_context="live",
        )
        unsupported = validate_vision_answer(
            VisionAnswer("Unsupported", False, (), ()),
            "fr",
            [image()],
            evidence_context="live",
        )

        self.assertEqual(supported.answer, "A water bottle is visible.")
        self.assertFalse(supported.uncertain)
        self.assertEqual(
            unsupported.answer,
            LOCALIZED_LIVE_UNCERTAINTY_ANSWERS["fr"],
        )
        self.assertTrue(unsupported.uncertain)

    def test_question_wording_cannot_be_reported_as_visual_evidence(self):
        generated = VisionAnswer(
            "A white wireless-earbud case is visible.",
            False,
            (1,),
            ("wireless-earbud case",),
            "clear",
            True,
        )

        result = validate_vision_answer(
            generated,
            "en",
            [image()],
            question="Where is the white wireless-earbud case?",
        )

        self.assertEqual(result.answer, LOCALIZED_UNCERTAINTY_ANSWERS["en"])
        self.assertTrue(result.uncertain)

    def test_ambiguous_evidence_forces_spoken_uncertainty(self):
        generated = VisionAnswer(
            "The small object may be a charging case.",
            False,
            (1,),
            ("small object",),
            "ambiguous",
            False,
        )

        result = validate_vision_answer(
            generated,
            "en",
            [image()],
            question="What is the small object?",
        )

        self.assertTrue(result.uncertain)
        self.assertIn("may be", result.answer)

    def test_uncertain_boolean_and_spoken_answer_are_consistent(self):
        result = validate_vision_answer(
            VisionAnswer(
                "A cup is visible.",
                True,
                (1,),
                ("cup",),
            ),
            "en",
            [image()],
        )

        self.assertTrue(result.uncertain)
        self.assertIn("not fully certain", result.answer)

    def test_clear_non_yolo_object_remains_allowed(self):
        result = validate_vision_answer(
            VisionAnswer(
                "A white earbud case is visible.",
                False,
                (1,),
                ("earbud case",),
                "clear",
                False,
            ),
            "en",
            [image()],
            question="What object is visible?",
        )

        self.assertFalse(result.uncertain)
        self.assertIn("white earbud case", result.answer)

    def test_leading_object_confirmation_without_metadata_fails_closed(self):
        generated = VisionAnswer(
            "اليد ماسكة علبة شحن بيضا صغيرة لسماعات لاسلكية.",
            False,
            (1,),
            ("علبة شحن بيضا صغيرة لسماعات لاسلكية", "يد"),
            "clear",
            False,
        )

        result = validate_vision_answer(
            generated,
            "ar",
            [image()],
            question="وين الإيد اللي ماسكة علبة شحن بيضا صغيرة لسماعات لاسلكية؟",
        )

        self.assertEqual(result.answer, LOCALIZED_UNCERTAINTY_ANSWERS["ar"])
        self.assertTrue(result.uncertain)

    def test_leading_object_confirmation_with_detection_support_is_allowed(self):
        result = validate_vision_answer(
            VisionAnswer(
                "The phone is on the table.",
                False,
                (1,),
                ("phone", "table"),
                "clear",
                False,
            ),
            "en",
            [image(("cell phone", 0.91))],
            question="Where is my phone?",
        )

        self.assertFalse(result.uncertain)
        self.assertIn("phone is on the table", result.answer)

    def test_safety_assurances_are_replaced_in_all_languages(self):
        cases = {
            "en": ("The path is clear and safe.", "Is it safe to proceed?"),
            "fr": (
                "Le passage est dégagé et sûr.",
                "Puis-je avancer ?",
            ),
            "ar": ("الطريق آمن وخالٍ من العوائق.", "فيني امشي؟"),
        }

        for language, (answer, question) in cases.items():
            with self.subTest(language=language):
                result = validate_vision_answer(
                    VisionAnswer(answer, False, (1,), ()),
                    language,
                    [image()],
                    evidence_context="live",
                    question=question,
                )
                self.assertTrue(result.uncertain)
                self.assertNotEqual(result.answer, answer)

    def test_legitimate_safety_uncertainty_is_not_blocked(self):
        answer = "I cannot determine whether the path is clear from this image."
        result = validate_vision_answer(
            VisionAnswer(answer, True, (1,), ()),
            "en",
            [image()],
            evidence_context="live",
            question="Is the path clear?",
        )

        self.assertEqual(result.answer, answer)
        self.assertTrue(result.uncertain)


if __name__ == "__main__":
    unittest.main()
