import logging
import re
from threading import Lock

import easyocr

from backend.app.core.config import (
    OCR_ARABIC_FALLBACK_CONFIDENCE,
    OCR_ARABIC_LANGUAGES,
    OCR_LATIN_LANGUAGES,
)

logger = logging.getLogger(__name__)
ocr_lock = Lock()
arabic_pattern = re.compile(
    "[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]"
)
french_pattern = re.compile(
    "[àâæçéèêëîïôœùûüÿ]",
    re.IGNORECASE,
)


def _create_reader(languages, detector=True):
    try:
        return easyocr.Reader(
            languages,
            gpu=False,
            verbose=False,
            detector=detector,
        )
    except Exception:
        logger.exception(
            "EasyOCR initialization failed for languages %s",
            languages,
        )
        return None


latin_reader = _create_reader(OCR_LATIN_LANGUAGES)
arabic_reader = _create_reader(OCR_ARABIC_LANGUAGES, detector=False)


def _box_key(box):
    return tuple(
        round(float(coordinate), 2)
        for point in box
        for coordinate in point
    )


def _normalize_result(result):
    box, text, confidence = result
    clean_text = text.strip()

    return {
        "box": box,
        "text": clean_text,
        "confidence": float(confidence),
    }


def _merge_results(latin_results, arabic_results):
    candidates = {}

    for results in (latin_results, arabic_results):
        for result in results:
            candidate = _normalize_result(result)

            if not candidate["text"]:
                continue

            key = _box_key(candidate["box"])
            existing = candidates.get(key)

            if (
                existing is None
                or candidate["confidence"] > existing["confidence"]
            ):
                candidates[key] = candidate

    merged = []
    seen = set()

    for candidate in candidates.values():
        normalized = candidate["text"].casefold()

        if normalized in seen:
            continue

        seen.add(normalized)
        merged.append(candidate)

    return merged


def _detect(frame):
    horizontal_lists, free_lists = latin_reader.detect(frame)
    return horizontal_lists[0], free_lists[0]


def _recognize(reader, frame, horizontal_list, free_list):
    return reader.recognize(
        frame,
        horizontal_list,
        free_list,
        detail=1,
    )


def _recognize_arabic_regions(
    frame,
    latin_results,
    horizontal_list,
    free_list,
):
    if arabic_reader is None:
        return []

    if not latin_results:
        return _recognize(
            arabic_reader,
            frame,
            horizontal_list,
            free_list,
        )

    fallback_boxes = [
        result[0]
        for result in latin_results
        if float(result[2]) < OCR_ARABIC_FALLBACK_CONFIDENCE
    ]

    if not fallback_boxes:
        return []

    return _recognize(
        arabic_reader,
        frame,
        [],
        fallback_boxes,
    )


def _language_for(results):
    has_arabic = any(
        arabic_pattern.search(result["text"])
        for result in results
    )
    has_latin = any(
        any(
            character.isalpha() and not arabic_pattern.match(character)
            for character in result["text"]
        )
        for result in results
    )

    if has_arabic and has_latin:
        return "mul"

    if has_arabic:
        return "ar"

    if any(french_pattern.search(result["text"]) for result in results):
        return "fr"

    return "en"


def extract_text_details(frame):
    if latin_reader is None:
        return None

    try:
        with ocr_lock:
            horizontal_list, free_list = _detect(frame)
            latin_results = _recognize(
                latin_reader,
                frame,
                horizontal_list,
                free_list,
            )
            arabic_results = []

            try:
                arabic_results = _recognize_arabic_regions(
                    frame,
                    latin_results,
                    horizontal_list,
                    free_list,
                )
            except Exception:
                logger.exception("Arabic OCR recognition failed")

        text_results = _merge_results(latin_results, arabic_results)
        recognized_text = " ".join(
            result["text"] for result in text_results
        )

        if recognized_text:
            return {
                "recognized_text": recognized_text,
                "language": _language_for(text_results),
                "confidence": sum(
                    result["confidence"] for result in text_results
                ) / len(text_results),
                # Region detail is transient and supports conservative
                # comparison of original and enhanced OCR candidates. Frame
                # persistence continues to store only text/confidence/language.
                "_regions": tuple(
                    {
                        "box": result["box"],
                        "text": result["text"],
                        "confidence": result["confidence"],
                    }
                    for result in text_results
                ),
            }
    except Exception:
        logger.exception("OCR failed")

    return None


def extract_text(frame):
    details = extract_text_details(frame)

    if details:
        return details["recognized_text"]

    return None
