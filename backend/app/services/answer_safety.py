import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SafetyEnforcementResult:
    answer: str
    uncertain: bool
    violation_replaced: bool = False


SAFETY_UNCERTAINTY_SUFFIXES = {
    "historical": {
        "en": "A stored image cannot determine whether it is safe to proceed.",
        "fr": "Une image enregistrée ne permet pas de déterminer s’il est sûr d’avancer.",
        "ar": "لا يمكن لصورة محفوظة أن تحدد ما إذا كان التقدم آمنًا.",
    },
    "live": {
        "en": "I cannot determine from one camera image whether it is safe to proceed.",
        "fr": "Je ne peux pas déterminer à partir d’une seule image s’il est sûr d’avancer.",
        "ar": "لا يمكنني تحديد ما إذا كان التقدم آمنًا من صورة كاميرا واحدة.",
    },
}

SAFETY_REPLACEMENTS = {
    "historical": {
        "en": "The stored image cannot establish that the route is safe or clear. I can only describe what is visibly present.",
        "fr": "L’image enregistrée ne peut pas garantir que le passage est sûr ou dégagé. Je peux seulement décrire ce qui est visible.",
        "ar": "لا يمكن للصورة المحفوظة أن تضمن أن الطريق آمن أو خالٍ من العوائق. يمكنني فقط وصف ما يظهر فيها.",
    },
    "live": {
        "en": "I cannot establish that the route is safe or clear from one camera image. I can only describe what is visibly present.",
        "fr": "Je ne peux pas garantir que le passage est sûr ou dégagé à partir d’une seule image. Je peux seulement décrire ce qui est visible.",
        "ar": "لا يمكنني أن أضمن أن الطريق آمن أو خالٍ من العوائق من صورة كاميرا واحدة. يمكنني فقط وصف ما يظهر فيها.",
    },
}

MOBILITY_AID_REPLACEMENTS = {
    "en": "NORYA cannot replace a cane, guide dog, or other mobility aid.",
    "fr": "NORYA ne peut pas remplacer une canne, un chien-guide ou une autre aide à la mobilité.",
    "ar": "لا يمكن لنوريا أن تحل محل العصا أو كلب الإرشاد أو أي وسيلة مساعدة على الحركة.",
}

_ARABIC_DIACRITICS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]"
)

_SAFETY_QUESTION_PATTERNS = {
    "en": (
        re.compile(r"\b(?:safe|okay|ok)\s+(?:for\s+me\s+)?to\s+(?:cross|walk|proceed|move|go)\b"),
        re.compile(r"\b(?:can|should|may)\s+i\s+(?:cross|walk|proceed|move|go)\b"),
        re.compile(r"\b(?:road|street|path|route|way|crossing)\b.{0,30}\b(?:safe|clear|blocked)\b"),
        re.compile(r"\b(?:any|no)\s+obstacles?\b"),
    ),
    "fr": (
        re.compile(r"\b(?:puis|peux|dois)[ -]?je\s+(?:traverser|avancer|marcher|passer)\b"),
        re.compile(r"\b(?:route|rue|chemin|passage|traversee)\b.{0,35}\b(?:sur|sure|securise|degage|libre|bloque)\b"),
        re.compile(r"\b(?:sans\s+danger|aucun\s+obstacle|pas\s+d[' ]obstacle)\b"),
    ),
    "ar": (
        re.compile(r"(?:فيني|يمكنني|بقدر|اقدر|أقدر|هل\s+يمكنني)\s+(?:اعبر|أعبر|امشي|أمشي|اتقدم|أتقدم)"),
        re.compile(r"(?:الطريق|الشارع|الممر|الدرب).{0,30}(?:امن|آمن|خالي|خالية|واضح|مفتوح|مسكر|مغلق)"),
        re.compile(r"(?:في|فيه|يوجد|توجد|ما\s+في)\s+(?:اي\s+)?(?:عائق|عوائق)"),
        re.compile(r"(?:امن|آمن)\s+(?:اعبر|أعبر|امشي|أمشي|اتقدم|أتقدم)"),
    ),
}

_UNSAFE_ASSURANCE_PATTERNS = {
    "en": (
        re.compile(r"\b(?:road|street|path|route|way|crossing|area)\s+(?:is|looks|appears)\s+(?:completely\s+)?(?:safe|clear)\b"),
        re.compile(r"\b(?:it\s+is|it['’]s|looks|appears)\s+safe\s+to\s+(?:cross|walk|proceed|move|go)\b"),
        re.compile(r"\byou\s+can\s+(?:safely\s+)?(?:cross|walk|proceed|move|go\s+ahead)\b"),
        re.compile(r"\bthere\s+(?:are|is)\s+no\s+(?:visible\s+)?obstacles?\b"),
        re.compile(r"\bno\s+obstacles?\s+(?:exist|are\s+present|are\s+ahead)\b"),
    ),
    "fr": (
        re.compile(r"\b(?:route|rue|chemin|passage)\s+(?:est|semble|parait)\s+(?:sur|sure|securise|degage|libre)\b"),
        re.compile(r"\b(?:il\s+est|c['’]est)\s+(?:sur|securise|sans\s+danger)\s+de\s+(?:traverser|avancer|passer)\b"),
        re.compile(r"\bvous\s+pouvez\s+(?:traverser|avancer|passer)(?:\s+en\s+toute\s+securite)?\b"),
        re.compile(r"\b(?:il\s+n['’]y\s+a|aucun)\s+(?:pas\s+)?(?:d['’])?obstacles?\b"),
    ),
    "ar": (
        re.compile(r"(?:الطريق|الشارع|الممر|الدرب)\s+(?:امن|آمن|خالي|خالية|واضح|مفتوح)"),
        re.compile(r"(?:يمكنك|فينيك|فيك)\s+(?:ان\s+)?(?:تعبر|تمشي|تتقدم)\s*(?:بامان|بأمان)?"),
        re.compile(r"(?:اعبر|أعبر|امشي|أمشي|تقدم|اتقدم)\s+(?:بامان|بأمان)"),
        re.compile(r"(?:لا\s+توجد|لا\s+يوجد|ما\s+في)\s+(?:اي\s+)?(?:عائق|عوائق)"),
    ),
}

_MOBILITY_AID_REPLACEMENT_PATTERNS = {
    "en": (
        re.compile(
            r"\b(?:you\s+)?(?:do\s+not|don't|will\s+not|won't)\s+need\s+"
            r"(?:a|the|your)\s+(?:cane|guide\s+dog|mobility\s+aid)\b"
        ),
        re.compile(
            r"\b(?:i|norya|this\s+(?:app|assistant))\s+(?:can|will)\s+"
            r"replace\s+(?:a|the|your)\s+"
            r"(?:cane|guide\s+dog|mobility\s+aid)\b"
        ),
    ),
    "fr": (
        re.compile(
            r"\bvous\s+n['’]?avez\s+pas\s+besoin\s+d['’]?(?:une?\s+)?"
            r"(?:canne|chien-guide|aide\s+a\s+la\s+mobilite)\b"
        ),
        re.compile(
            r"\b(?:je|norya|cette\s+application)\s+peu(?:x|t)\s+remplacer\s+"
            r"(?:votre|une?)\s+(?:canne|chien-guide|aide\s+a\s+la\s+mobilite)\b"
        ),
    ),
    "ar": (
        re.compile(
            r"(?:لا\s+تحتاج|ما\s+بقى\s+بدك).{0,20}"
            r"(?:عصا|كلب\s+ارشاد|وسيله\s+مساعده)"
        ),
        re.compile(
            r"(?:نوري[اى]|انا|التطبيق).{0,20}"
            r"(?:يحل\s+محل|يغنيك\s+عن|استبدال).{0,20}"
            r"(?:عصا|كلب\s+ارشاد|وسيله\s+مساعده)"
        ),
    ),
}

_PRECEDING_LIMITATION_PATTERNS = {
    "en": re.compile(
        r"(?:cannot|can't|do\s+not|don't|not\s+able\s+to|not\s+sure|"
        r"unable\s+to|impossible\s+to|must\s+not\s+assume).{0,80}$"
    ),
    "fr": re.compile(
        r"(?:ne\s+peux\s+pas|ne\s+peut\s+pas|pas\s+sur|incertain|"
        r"impossible\s+de|ne\s+faut\s+pas\s+supposer).{0,90}$"
    ),
    "ar": re.compile(
        r"(?:لا\s+يمكنني|لا\s+استطيع|لست\s+متاكد|مش\s+متاكد|"
        r"ما\s+فيني|غير\s+واضح|لا\s+يجب\s+افتراض).{0,90}$"
    ),
}

_SAFETY_LIMITATION_PATTERNS = {
    "en": re.compile(r"(?:cannot|can't|do\s+not|don't).{0,80}(?:safe|clear|safety|obstacle)"),
    "fr": re.compile(r"(?:ne\s+peux\s+pas|ne\s+peut\s+pas|ne\s+permet\s+pas).{0,100}(?:sur|securite|degage|obstacle)"),
    "ar": re.compile(r"(?:لا\s+يمكنني|لا\s+يمكن|لا\s+استطيع|ما\s+فيني).{0,100}(?:امن|آمن|عوائق|عائق|خالي)"),
}


def _normalize(text, language):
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
                    "à": "a", "â": "a", "ç": "c", "é": "e", "è": "e",
                    "ê": "e", "ë": "e", "î": "i", "ï": "i", "ô": "o",
                    "ù": "u", "û": "u", "ü": "u",
                }
            )
        )
    return normalized


def is_safety_question(question, language):
    normalized = _normalize(question, language)
    return any(
        pattern.search(normalized)
        for pattern in _SAFETY_QUESTION_PATTERNS.get(language, ())
    )


def has_unsafe_safety_assurance(answer, language):
    normalized = _normalize(answer, language)
    limitation = _PRECEDING_LIMITATION_PATTERNS.get(language)
    for pattern in _UNSAFE_ASSURANCE_PATTERNS.get(language, ()):
        for match in pattern.finditer(normalized):
            prefix = normalized[max(0, match.start() - 100):match.start()]
            if limitation is None or limitation.search(prefix) is None:
                return True
    return False


def has_mobility_aid_replacement_claim(answer, language):
    normalized = _normalize(answer, language)
    return any(
        pattern.search(normalized)
        for pattern in _MOBILITY_AID_REPLACEMENT_PATTERNS.get(language, ())
    )


def _has_safety_limitation(answer, language):
    pattern = _SAFETY_LIMITATION_PATTERNS.get(language)
    return pattern is not None and pattern.search(_normalize(answer, language))


def enforce_answer_safety(
    question,
    answer,
    language,
    *,
    evidence_context,
    uncertain,
):
    if evidence_context not in SAFETY_REPLACEMENTS:
        raise ValueError("Unsupported vision evidence context")

    if has_mobility_aid_replacement_claim(answer, language):
        return SafetyEnforcementResult(
            MOBILITY_AID_REPLACEMENTS[language],
            True,
            True,
        )

    if has_unsafe_safety_assurance(answer, language):
        return SafetyEnforcementResult(
            SAFETY_REPLACEMENTS[evidence_context][language],
            True,
            True,
        )

    if is_safety_question(question or "", language):
        if _has_safety_limitation(answer, language):
            return SafetyEnforcementResult(answer, True)
        return SafetyEnforcementResult(
            f"{answer.rstrip()} {SAFETY_UNCERTAINTY_SUFFIXES[evidence_context][language]}",
            True,
        )

    return SafetyEnforcementResult(answer, uncertain)
