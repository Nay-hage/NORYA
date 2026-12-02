import re
from dataclasses import dataclass

from backend.app.services.answer_safety import enforce_answer_safety
from backend.app.services.object_localization import (
    localize_answer_object_labels,
)
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionImage,
    VisionProviderResponseError,
)


LOCALIZED_UNCERTAINTY_ANSWERS = {
    "en": "The stored images do not provide enough consistent evidence to answer confidently.",
    "fr": "Les images enregistrées ne fournissent pas assez d’éléments cohérents pour répondre avec certitude.",
    "ar": "لا توفر الصور المحفوظة أدلة متسقة وكافية للإجابة بثقة.",
}
LOCALIZED_LIVE_UNCERTAINTY_ANSWERS = {
    "en": "I'm not sure because the current camera image does not provide enough clear evidence.",
    "fr": "Je ne suis pas sûr, car l’image actuelle de la caméra ne fournit pas assez d’éléments clairs.",
    "ar": "لست متأكدًا لأن صورة الكاميرا الحالية لا توفر أدلة واضحة كافية.",
}
HISTORICAL_CONTEXT_TEMPLATES = {
    "en": "In a stored image: {answer}",
    "fr": "Dans une image enregistrée : {answer}",
    "ar": "في صورة محفوظة، {answer}",
}
LOCALIZED_UNCERTAINTY_SUFFIXES = {
    "en": "I am not fully certain.",
    "fr": "Je n’en suis pas totalement sûr.",
    "ar": "لست متأكدًا تمامًا.",
}

_ARABIC_DIACRITICS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]"
)
_EMPTY_SCENE_PATTERNS = {
    "en": (
        re.compile(r"\bnothing\b.{0,40}\b(?:visible|shown|seen)\b"),
        re.compile(r"\b(?:image|scene|frame)\b.{0,20}\b(?:shows|contains)\s+nothing\b"),
        re.compile(r"\b(?:image|scene|frame)\s+(?:is|appears)\s+(?:completely\s+)?empty\b"),
        re.compile(r"\b(?:i|we)\s+(?:cannot|can't|do not|don't)\s+see\s+anything\b"),
        re.compile(r"\bno\s+(?:objects?|people|persons?|items?)\s+(?:are\s+)?visible\b"),
    ),
    "fr": (
        re.compile(r"\brien\b.{0,40}\b(?:visible|vu|voir)\b"),
        re.compile(r"\b(?:image|scene|photo)\b.{0,20}\bne\s+(?:montre|contient)\s+rien\b"),
        re.compile(r"\b(?:image|scene|photo)\s+(?:est|semble)\s+(?:completement\s+)?vide\b"),
        re.compile(r"\bje\s+ne\s+vois\s+rien\b"),
        re.compile(r"\baucun(?:e)?\s+(?:objet|personne|element)s?\b.{0,20}\bvisible\b"),
    ),
    "ar": (
        re.compile(r"لا\s+يوجد\s+(?:اي\s+)?شي(?:ء|ئ)"),
        re.compile(r"لا\s+ار[ىي]\s+(?:اي\s+)?شي(?:ء|ئ)"),
        re.compile(r"لم\s+(?:ير[ىي]|يظهر)\s+(?:اي\s+)?شي(?:ء|ئ)"),
        re.compile(r"لا\s+شي(?:ء|ئ)\s+(?:ظاهر|مرئي)"),
        re.compile(r"الصوره\s+(?:فارغه|خاليه)"),
        re.compile(r"لا\s+تظهر\s+(?:اي\s+)?(?:اشياء|اشخاص|عناصر)"),
    ),
}
_UNCERTAINTY_PATTERNS = {
    "en": (
        re.compile(r"\b(?:not sure|uncertain|unclear|cannot determine|can't determine|cannot confirm|can't confirm|appears to|may be|might be|possibly)\b"),
    ),
    "fr": (
        re.compile(r"\b(?:pas sur|incertain|peu clair|ne peux pas determiner|ne peux pas confirmer|semble|peut-etre|pourrait)\b"),
    ),
    "ar": (
        re.compile(r"(?:لست متاكدا|مش متاكد|غير واضح|لا استطيع تحديد|لا استطيع تاكيد|لا يمكنني تحديد|لا يمكنني تاكيد|ما فيني اكد|يبدو|قد يكون|ربما)"),
    ),
}
_LEADING_OBJECT_QUESTION_PATTERNS = {
    "en": re.compile(
        r"\b(?:where\s+(?:is|are|was|were|did)|do\s+you\s+see|"
        r"can\s+you\s+see|is\s+there|are\s+there|find|show\s+me)\b"
    ),
    "fr": re.compile(
        r"\b(?:ou\s+(?:est|sont|etait|etaient)|est-ce\s+qu|"
        r"vois-tu|voyez-vous|trouve|montre-moi)\b"
    ),
    "ar": re.compile(
        r"(?:وين|اين|أين|هل\s+(?:ترى|توجد|يوجد)|"
        r"في\s+(?:شي|شيء)|ورجيني|ارني|أرني)"
    ),
}
_QUESTION_TOKEN_STOPWORDS = {
    "en": {
        "a", "an", "are", "can", "did", "do", "find", "i", "in", "is",
        "it", "me", "my", "of", "on", "see", "show", "the", "there",
        "to", "was", "were", "where", "you",
    },
    "fr": {
        "a", "au", "aux", "dans", "de", "des", "est", "etait", "il",
        "la", "le", "les", "moi", "montre", "ou", "que", "qui", "sont",
        "trouve", "tu", "un", "une", "vois", "vous",
    },
    "ar": {
        "اين", "ارني", "اللي", "التي", "الذي", "ان", "انا", "اي", "في",
        "فيه", "هل", "هيدا", "هيدي", "هو", "هي", "وين", "ورجيني", "يوجد",
        "توجد", "ترى", "شفت", "شوف",
    },
}
_TOKEN_ALIASES = {
    "fr": {
        "telephone": "phone", "portable": "phone", "bouteille": "bottle",
        "ordinateur": "laptop", "personne": "person", "chaise": "chair",
        "tasse": "cup", "livre": "book", "voiture": "car",
    },
    "ar": {
        "هاتف": "phone", "تلفون": "phone", "موبايل": "phone",
        "قنينه": "bottle", "زجاجه": "bottle", "لابتوب": "laptop",
        "حاسوب": "laptop", "شخص": "person", "كرسي": "chair",
        "كوب": "cup", "كتاب": "book", "سياره": "car",
        "ايد": "hand", "يد": "hand",
    },
}
_CONTEXT_TOKENS = {"person", "hand", "holding", "holds", "personne", "main"}
_WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class ValidatedVisionAnswer:
    answer: str
    uncertain: bool
    supported_image_indices: tuple[int, ...]


def _normalize_for_absence_detection(text, language):
    normalized = " ".join(text.casefold().split())

    if language == "ar":
        normalized = _ARABIC_DIACRITICS.sub("", normalized).replace("ـ", "")
        normalized = normalized.translate(
            str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه"})
        )
    elif language == "fr":
        normalized = normalized.translate(
            str.maketrans(
                {
                    "à": "a",
                    "â": "a",
                    "ç": "c",
                    "é": "e",
                    "è": "e",
                    "ê": "e",
                    "ë": "e",
                    "î": "i",
                    "ï": "i",
                    "ô": "o",
                    "ù": "u",
                    "û": "u",
                    "ü": "u",
                }
            )
        )

    return normalized


def _claims_entire_scene_is_empty(answer, language):
    normalized = _normalize_for_absence_detection(answer, language)
    return any(
        pattern.search(normalized)
        for pattern in _EMPTY_SCENE_PATTERNS.get(language, ())
    )


def _expresses_uncertainty(answer, language):
    normalized = _normalize_for_absence_detection(answer, language)
    return any(
        pattern.search(normalized)
        for pattern in _UNCERTAINTY_PATTERNS.get(language, ())
    )


def _content_tokens(value, language):
    normalized = _normalize_for_absence_detection(value, language)
    stopwords = _QUESTION_TOKEN_STOPWORDS.get(language, set())
    aliases = _TOKEN_ALIASES.get(language, {})
    tokens = set()
    for token in _WORD_PATTERN.findall(normalized):
        if len(token) <= 1 or token in stopwords:
            continue
        if language == "ar" and token.startswith("ال") and len(token) > 3:
            token = token[2:]
        tokens.add(aliases.get(token, token))
    return tokens


def _leading_object_confirmation_lacks_metadata(
    question,
    generated,
    supported_images,
    language,
):
    pattern = _LEADING_OBJECT_QUESTION_PATTERNS.get(language)
    normalized_question = _normalize_for_absence_detection(question, language)
    if pattern is None or pattern.search(normalized_question) is None:
        return False

    question_tokens = _content_tokens(question, language)
    claimed_tokens = set().union(
        *(
            _content_tokens(item, language)
            for item in generated.visible_objects
        ),
        set(),
    )
    target_tokens = question_tokens & claimed_tokens
    specific_tokens = target_tokens - _CONTEXT_TOKENS
    if specific_tokens:
        target_tokens = specific_tokens
    if not target_tokens:
        return False

    detection_tokens = set().union(
        *(
            _content_tokens(detection.label, language)
            for image in supported_images
            for detection in image.detections
        ),
        set(),
    )
    return not bool(target_tokens & detection_tokens)


def _supporting_images(images, indices):
    if (
        any(isinstance(index, bool) or not isinstance(index, int) for index in indices)
        or len(set(indices)) != len(indices)
        or any(index < 1 or index > len(images) for index in indices)
    ):
        raise VisionProviderResponseError(
            "The vision answer referenced an invalid evidence image"
        )

    return [images[index - 1] for index in indices]


def _has_potential_visible_evidence(images, visible_objects):
    if visible_objects:
        return True

    return any(image.detections for image in images)


def _add_historical_context(answer, language):
    return HISTORICAL_CONTEXT_TEMPLATES[language].format(answer=answer)


def validate_vision_answer(
    generated: VisionAnswer,
    language,
    images,
    *,
    evidence_context="historical",
    question="",
):
    if evidence_context == "historical":
        uncertainty_answers = LOCALIZED_UNCERTAINTY_ANSWERS
    elif evidence_context == "live":
        uncertainty_answers = LOCALIZED_LIVE_UNCERTAINTY_ANSWERS
    else:
        raise ValueError("Unsupported vision evidence context")

    if generated.evidence_quality not in {
        "clear",
        "ambiguous",
        "insufficient",
    } or not isinstance(generated.question_assumption_used_as_evidence, bool):
        raise VisionProviderResponseError(
            "The vision answer contained invalid grounding fields"
        )

    supported_images = _supporting_images(
        images,
        generated.supported_image_indices,
    )

    if not supported_images:
        return ValidatedVisionAnswer(
            answer=uncertainty_answers[language],
            uncertain=True,
            supported_image_indices=(),
        )

    if (
        generated.question_assumption_used_as_evidence
        or generated.evidence_quality == "insufficient"
    ):
        return ValidatedVisionAnswer(
            answer=uncertainty_answers[language],
            uncertain=True,
            supported_image_indices=generated.supported_image_indices,
        )

    if (
        not generated.uncertain
        and generated.evidence_quality == "clear"
        and _leading_object_confirmation_lacks_metadata(
            question,
            generated,
            supported_images,
            language,
        )
    ):
        return ValidatedVisionAnswer(
            answer=uncertainty_answers[language],
            uncertain=True,
            supported_image_indices=generated.supported_image_indices,
        )

    contradiction = _claims_entire_scene_is_empty(
        generated.answer,
        language,
    ) and _has_potential_visible_evidence(
        supported_images,
        generated.visible_objects,
    )

    if contradiction:
        return ValidatedVisionAnswer(
            answer=uncertainty_answers[language],
            uncertain=True,
            supported_image_indices=generated.supported_image_indices,
        )

    uncertain = (
        generated.uncertain
        or generated.evidence_quality == "ambiguous"
        or _expresses_uncertainty(generated.answer, language)
    )
    safety = enforce_answer_safety(
        question,
        generated.answer,
        language,
        evidence_context=evidence_context,
        uncertain=uncertain,
    )
    answer = safety.answer
    uncertain = safety.uncertain

    answer = localize_answer_object_labels(
        answer,
        language,
        supported_images,
        generated.visible_objects,
    )

    if uncertain and not _expresses_uncertainty(answer, language):
        answer = f"{answer.rstrip()} {LOCALIZED_UNCERTAINTY_SUFFIXES[language]}"

    return ValidatedVisionAnswer(
        answer=(
            _add_historical_context(answer, language)
            if evidence_context == "historical"
            else answer
        ),
        uncertain=uncertain,
        supported_image_indices=generated.supported_image_indices,
    )
