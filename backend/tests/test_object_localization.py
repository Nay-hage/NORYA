import unittest

from backend.app.services.answer_validation import validate_vision_answer
from backend.app.services.object_localization import (
    COCO_OBJECT_LABELS,
    OBJECT_LABEL_TRANSLATIONS,
    canonical_object_label,
    localize_object_label,
)
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionDetection,
    VisionImage,
    VisionOCRResult,
)


def evidence(*, detections=("laptop", "bottle"), ocr=()):
    return VisionImage(
        frame_id=1,
        timestamp="2026-11-25T23:55:27",
        content=b"image",
        detections=tuple(VisionDetection(label, 0.9) for label in detections),
        ocr_results=tuple(
            VisionOCRResult(text, language, 0.9)
            for text, language in ocr
        ),
    )


class ObjectLocalizationTests(unittest.TestCase):
    def test_all_eighty_coco_labels_have_three_language_entries(self):
        self.assertEqual(len(COCO_OBJECT_LABELS), 80)
        self.assertEqual(len(set(COCO_OBJECT_LABELS)), 80)
        for language in ("en", "fr", "ar"):
            with self.subTest(language=language):
                translations = OBJECT_LABEL_TRANSLATIONS[language]
                self.assertEqual(set(translations), set(COCO_OBJECT_LABELS))
                self.assertTrue(all(value.strip() for value in translations.values()))

    def test_known_labels_round_trip_in_each_language(self):
        for language, expected in (
            ("en", "laptop"),
            ("fr", "ordinateur portable"),
            ("ar", "حاسوب محمول"),
        ):
            with self.subTest(language=language):
                localized = localize_object_label("laptop", language)
                self.assertEqual(localized, expected)
                self.assertEqual(
                    canonical_object_label(localized, language),
                    "laptop",
                )

    def test_historical_answers_are_localized_in_all_languages(self):
        cases = {
            "en": (
                "A laptop and bottle are visible.",
                "A laptop and bottle are visible.",
            ),
            "fr": (
                "Un laptop et une bottle sont visibles.",
                "Un ordinateur portable et une bouteille sont visibles.",
            ),
            "ar": (
                "يظهر laptop وbottle.",
                "يظهر حاسوب محمول وزجاجة.",
            ),
        }
        for language, (generated, expected) in cases.items():
            with self.subTest(language=language):
                result = validate_vision_answer(
                    VisionAnswer(
                        generated,
                        False,
                        (1,),
                        ("laptop", "bottle"),
                    ),
                    language,
                    [evidence()],
                )
                self.assertIn(expected, result.answer)

    def test_live_answers_are_localized_in_all_languages_without_history_prefix(self):
        cases = {
            "en": ("A laptop is visible.", "A laptop is visible."),
            "fr": (
                "Un laptop est visible.",
                "Un ordinateur portable est visible.",
            ),
            "ar": ("يظهر laptop.", "يظهر حاسوب محمول."),
        }
        for language, (generated, expected) in cases.items():
            with self.subTest(language=language):
                result = validate_vision_answer(
                    VisionAnswer(
                        generated,
                        False,
                        (1,),
                        ("laptop",),
                    ),
                    language,
                    [evidence(detections=("laptop",))],
                    evidence_context="live",
                )

                self.assertEqual(result.answer, expected)

    def test_ocr_text_and_brand_capitalization_are_preserved(self):
        result = validate_vision_answer(
            VisionAnswer(
                "يظهر النص Apple على laptop.",
                False,
                (1,),
                ("laptop",),
            ),
            "ar",
            [evidence(detections=("laptop",), ocr=(("Apple", "en"),))],
        )

        self.assertIn("Apple", result.answer)
        self.assertIn("حاسوب محمول", result.answer)

    def test_reported_mixed_script_laptop_variant_is_localized(self):
        result = validate_vision_answer(
            VisionAnswer(
                "لaptop وbottle",
                False,
                (1,),
                ("laptop", "bottle"),
            ),
            "ar",
            [evidence()],
        )

        self.assertEqual(
            result.answer,
            "في صورة محفوظة، حاسوب محمول وزجاجة",
        )

    def test_arabic_literal_labels_are_localized_without_provider_metadata(self):
        result = validate_vision_answer(
            VisionAnswer(
                "يظهر laptop بجانب bottle.",
                False,
                (1,),
                (),
            ),
            "ar",
            [evidence(detections=())],
        )

        self.assertEqual(
            result.answer,
            "في صورة محفوظة، يظهر حاسوب محمول بجانب زجاجة.",
        )

    def test_natural_arabic_loanword_is_preserved(self):
        result = validate_vision_answer(
            VisionAnswer("يظهر لابتوب.", False, (1,), ()),
            "ar",
            [evidence(detections=())],
        )

        self.assertEqual(result.answer, "في صورة محفوظة، يظهر لابتوب.")

    def test_literal_english_ocr_is_preserved_in_arabic_answer(self):
        result = validate_vision_answer(
            VisionAnswer("النص الظاهر هو laptop.", False, (1,), ()),
            "ar",
            [evidence(detections=(), ocr=(("laptop", "en"),))],
        )

        self.assertEqual(
            result.answer,
            "في صورة محفوظة، النص الظاهر هو laptop.",
        )

    def test_ambiguous_lowercase_brand_word_is_not_rewritten_without_evidence(self):
        result = validate_vision_answer(
            VisionAnswer("اسم العلامة apple.", False, (1,), ()),
            "ar",
            [evidence(detections=())],
        )

        self.assertEqual(result.answer, "في صورة محفوظة، اسم العلامة apple.")


if __name__ == "__main__":
    unittest.main()
