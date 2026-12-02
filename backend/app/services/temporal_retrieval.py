import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from backend.app.core.config import APP_TIMEZONE


RECENTLY_HOURS = 24


@dataclass(frozen=True)
class TemporalIntent:
    kind: str
    retrieval_mode: str
    captured_from: datetime | None = None
    captured_before: datetime | None = None
    prioritize_recency: bool = False
    broad_date_summary: bool = False


_PATTERNS = {
    "en": (
        ("today", re.compile(r"\btoday\b", re.IGNORECASE)),
        ("yesterday", re.compile(r"\byesterday\b", re.IGNORECASE)),
        (
            "latest",
            re.compile(
                r"\b(?:latest|last|newest|most\s+recent)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "recently",
            re.compile(r"\b(?:recently|recent|lately)\b", re.IGNORECASE),
        ),
    ),
    "fr": (
        ("today", re.compile(r"\baujourd['’]hui\b", re.IGNORECASE)),
        ("yesterday", re.compile(r"\bhier\b", re.IGNORECASE)),
        (
            "latest",
            re.compile(
                r"\b(?:dernier|derni[eè]re|"
                r"plus\s+r[ée]cent(?:e|es|s)?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "recently",
            re.compile(
                r"\b(?:r[ée]cemment|derni[eè]rement|"
                r"r[ée]cent(?:e|es|s)?|p[ée]riode\s+r[ée]cente)\b",
                re.IGNORECASE,
            ),
        ),
    ),
    "ar": (
        ("today", re.compile(r"(?:اليوم|هاليوم)")),
        (
            "yesterday",
            re.compile(r"(?:مبارح|امبارح|البارحة|البارحه|امس|أمس)"),
        ),
        (
            "latest",
            re.compile(
                r"(?:(?:ال)?(?:أحدث|احدث)|(?:اخر|آخر)"
                r"(?:\s+(?:شي|شيء|مرة|مره|حاجة|حاجه))?)"
            ),
        ),
        (
            "recently",
            re.compile(
                r"(?:مؤخرا|مؤخراً|مؤخرًا|حديثا|حديثاً|"
                r"بالفترة\s+الأخيرة|بالفتره\s+الاخيره)"
            ),
        ),
    ),
}

_UNSUPPORTED_PATTERNS = {
    "en": re.compile(
        r"\b(?:this|last|previous|next)\s+(?:week|month|year)\b|"
        r"\b(?:before|after)\s+(?:today|yesterday|tomorrow)\b",
        re.IGNORECASE,
    ),
    "fr": re.compile(
        r"\b(?:cette|la|le)\s+(?:semaine|mois|ann[ée]e)\b|"
        r"\b(?:semaine|mois|ann[ée]e)\s+(?:derni[eè]re|prochain(?:e)?)\b",
        re.IGNORECASE,
    ),
    "ar": re.compile(
        r"(?:هذا|هيدا|هيدي|الماضي|الماضية|القادم|القادمة)\s*"
        r"(?:الأسبوع|الاسبوع|الشهر|السنة|السنه)|"
        r"(?:الأسبوع|الاسبوع|الشهر|السنة|السنه)\s*"
        r"(?:الماضي|الماضية|القادم|القادمة)|"
        r"(?:قبل|بعد)\s+(?:اليوم|مبارح|أمس|امس)"
    ),
}

_GENERIC_TEMPORAL_WORDS = {
    "en": {
        "a", "an", "and", "at", "did", "do", "from", "have", "i",
        "image", "images", "is", "last", "latest", "lately", "me",
        "most", "my", "observation", "observations", "object", "objects",
        "on", "recent", "recently", "saw", "scene", "scenes", "see",
        "seen", "show", "tell", "text", "the", "thing", "things",
        "saved", "stored", "today", "was", "were", "what", "when",
        "where", "yesterday",
    },
    "fr": {
        "ai", "aujourd", "ce", "ces", "cette", "chose", "choses", "de",
        "dernier", "derniere", "dernierement", "des", "du", "en", "est",
        "et", "hier", "hui", "image", "images", "j", "je", "l", "la",
        "le", "les", "ma", "me", "mes", "moi", "mon", "montre", "observation",
        "observations", "objet", "objets", "plus", "qu", "que", "quoi",
        "recent", "recente", "recemment", "scene", "scenes", "texte", "vu",
        "voir", "enregistre", "enregistree", "sauvegarde", "sauvegardee",
    },
    "ar": {
        "آخر", "أمس", "ارني", "اخر", "امبارح", "امس", "انا", "الأمس", "البارحة", "البارحه",
        "الشي", "اليوم", "بالفتره", "حديثا", "رأيت", "رايت", "شي", "شيء",
        "شو", "شفت", "شفته", "شفتها", "شفتو", "صوره", "صور", "كان", "ماذا", "مبارح", "مره",
        "في", "مؤخرا", "موخرا", "ما", "هاليوم", "ورجيني", "احدث",
        "الاحدث", "اظهر", "ملاحظه", "ملاحظة", "محفوظ", "محفوظه",
        "محفوظة", "لدي", "عندي", "ب", "بـ",
    },
}

_MONTHS = {
    "january": 1, "janvier": 1, "يناير": 1,
    "february": 2, "fevrier": 2, "فبراير": 2,
    "march": 3, "mars": 3, "مارس": 3,
    "april": 4, "avril": 4, "ابريل": 4,
    "may": 5, "mai": 5, "مايو": 5,
    "june": 6, "juin": 6, "يونيو": 6,
    "july": 7, "juillet": 7, "يوليو": 7,
    "august": 8, "aout": 8, "اغسطس": 8,
    "september": 9, "septembre": 9, "سبتمبر": 9,
    "october": 10, "octobre": 10, "اكتوبر": 10, "تشرين الاول": 10,
    "تشرين الأول": 10,
    "november": 11, "novembre": 11, "نوفمبر": 11,
    "تشرين الثاني": 11,
    "december": 12, "decembre": 12, "ديسمبر": 12,
    "كانون الاول": 12, "كانون الأول": 12,
    "كانون الثاني": 1,
}

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_ARABIC_DIACRITICS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]"
)
_WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)

_CONVERSATIONAL_PREFIXES = {
    "en": re.compile(
        r"^(?:(?:can you tell me|could you tell me|would you tell me|"
        r"tell me|can you show me|could you show me|hi|hello|hey|ok|"
        r"okay|please|um|uh|well|norya|noryah|noria|noraya|nouria|"
        r"nurya|nora|noura|nadia)\s+)*"
    ),
    "fr": re.compile(
        r"^(?:(?:est ce que tu peux me dire|peux tu me dire|"
        r"pouvez vous me dire|dis moi|dites moi|s il te plait|"
        r"s il vous plait|bonjour|salut|coucou|allo|ok|d accord|euh|"
        r"alors|stp|svp|norya|noryah|noria|noraya|nouria|nurya|"
        r"nora|noura|nadia)\s+)*"
    ),
    "ar": re.compile(
        r"^(?:(?:ممكن تخبريني|ممكن تخبرني|ممكن تقلي|فيني اعرف|"
        r"خبريني|خبرني|قل لي|قلي|لو سمحت|من فضلك|مرحبا|اهلا|هلا|"
        r"هاي|طيب|يعني|"
        r"يا (?:نوريا|نورايا|نورية|نورا|نوره|نورة|ناديا|نادية)|"
        r"نوريا|نورايا|نورية|نورا|نوره|نورة|ناديا|نادية)\s+)*"
    ),
}
_CONVERSATIONAL_SUFFIXES = {
    "en": re.compile(r"\s+(?:please|thanks|thank you)$"),
    "fr": re.compile(
        r"\s+(?:s il te plait|s il vous plait|stp|svp|merci)$"
    ),
    "ar": re.compile(r"\s+(?:لو سمحت|من فضلك|شكرا)$"),
}

_IMMEDIATE_PAST_QUESTIONS = {
    "en": re.compile(
        r"(?:what did i (?:just see|see (?:now|a moment ago))|"
        r"what have i just seen)"
    ),
    "fr": re.compile(
        r"qu est ce que (?:je viens de voir|j ai vu a l instant)"
    ),
    "ar": re.compile(
        r"(?:(?:شو شفت (?:هلا|هلق|من شوي))|(?:ماذا رايت للتو))"
    ),
}


def _beirut_now(now):
    if now is None:
        return datetime.now(APP_TIMEZONE)
    if now.tzinfo is None:
        return now.replace(tzinfo=APP_TIMEZONE)
    return now.astimezone(APP_TIMEZONE)


def _normalize(value):
    value = value.translate(_ARABIC_DIGITS)
    value = _ARABIC_DIACRITICS.sub("", value).replace("ـ", "")
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(
        character
        for character in value
        if not unicodedata.combining(character)
    )


def _normalized_words(value):
    return " ".join(_WORD_PATTERN.findall(_normalize(value)))


def _retrieval_question(question, language):
    """Remove non-semantic conversational wrappers for intent routing only."""
    normalized = _normalized_words(question)
    prefix = _CONVERSATIONAL_PREFIXES.get(language)
    suffix = _CONVERSATIONAL_SUFFIXES.get(language)
    if prefix is not None:
        normalized = prefix.sub("", f"{normalized} ", count=1).strip()
    if suffix is not None:
        normalized = suffix.sub("", normalized, count=1).strip()
    return normalized


def normalize_conversational_question(question, language):
    """Return routing text with greetings, wake names and fillers removed."""
    return _retrieval_question(question, language)


def _is_generic_immediate_past_question(question, language):
    pattern = _IMMEDIATE_PAST_QUESTIONS.get(language)
    return pattern is not None and pattern.fullmatch(
        _retrieval_question(question, language)
    ) is not None


def _calendar_day(year, month, day):
    try:
        start = datetime(year, month, day, tzinfo=APP_TIMEZONE)
    except ValueError:
        return None
    return start, start + timedelta(days=1)


def _explicit_date(question, local_now):
    normalized = _normalize(question)
    iso_match = re.search(
        r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b",
        normalized,
    )
    if iso_match:
        year, month, day = map(int, iso_match.groups())
        return _calendar_day(year, month, day)

    numeric_match = re.search(
        r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b",
        normalized,
    )
    if numeric_match:
        day, month, year = map(int, numeric_match.groups())
        return _calendar_day(year, month, day)

    month_names = "|".join(
        sorted((re.escape(name) for name in _MONTHS), key=len, reverse=True)
    )
    day_first = re.search(
        rf"\b(\d{{1,2}})\s+({month_names})(?:\s+(20\d{{2}}))?\b",
        normalized,
    )
    month_first = re.search(
        rf"\b({month_names})\s+(\d{{1,2}})(?:\s*,?\s*(20\d{{2}}))?\b",
        normalized,
    )
    if day_first:
        day = int(day_first.group(1))
        month = _MONTHS[day_first.group(2)]
        year = int(day_first.group(3) or local_now.year)
        return _calendar_day(year, month, day)
    if month_first:
        month = _MONTHS[month_first.group(1)]
        day = int(month_first.group(2))
        year = int(month_first.group(3) or local_now.year)
        return _calendar_day(year, month, day)
    return None


def _retrieval_mode(question, language):
    normalized = _retrieval_question(question, language)
    generic_values = _GENERIC_TEMPORAL_WORDS.get(language, set()) | set(_MONTHS)
    generic = {
        token
        for value in generic_values
        for token in _WORD_PATTERN.findall(_normalize(value))
    }
    content_words = [
        token
        for token in _WORD_PATTERN.findall(normalized)
        if not token.isdigit() and token not in generic
    ]
    return "hybrid" if content_words else "chronological"


def _looks_like_unsupported_temporal_expression(question, language):
    normalized = _normalize(question)
    if re.search(r"\b\d{1,2}[/-]\d{1,2}[/-]20\d{2}\b", normalized):
        return True
    normalized_months = tuple(_normalize(month) for month in _MONTHS)
    if any(month in normalized for month in normalized_months) and re.search(
        r"\b\d{1,2}\b",
        normalized,
    ):
        return True
    pattern = _UNSUPPORTED_PATTERNS.get(language)
    return pattern is not None and pattern.search(question) is not None


def _contains_latest_modifier(question, language):
    return any(
        kind == "latest" and pattern.search(question)
        for kind, pattern in _PATTERNS.get(language, ())
    )


def interpret_temporal_question(question, language, *, now=None):
    local_now = _beirut_now(now)
    explicit_date = _explicit_date(question, local_now)
    if explicit_date is not None:
        retrieval_mode = _retrieval_mode(question, language)
        latest_modifier = _contains_latest_modifier(question, language)
        return TemporalIntent(
            "explicit_date",
            retrieval_mode,
            explicit_date[0],
            explicit_date[1],
            prioritize_recency=(
                retrieval_mode == "hybrid"
                and latest_modifier
            ),
            broad_date_summary=(
                retrieval_mode == "chronological" and not latest_modifier
            ),
        )

    if _looks_like_unsupported_temporal_expression(question, language):
        return TemporalIntent("unsupported", "unsupported")

    if _is_generic_immediate_past_question(question, language):
        return TemporalIntent(
            "immediate_past",
            "chronological",
            captured_before=local_now,
        )

    patterns = _PATTERNS.get(language, ())
    kind = next(
        (kind for kind, pattern in patterns if pattern.search(question)),
        None,
    )
    if kind is None:
        return None

    retrieval_mode = _retrieval_mode(question, language)
    latest_modifier = _contains_latest_modifier(question, language)
    if kind == "today":
        start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        return TemporalIntent(
            kind,
            retrieval_mode,
            start,
            local_now,
            prioritize_recency=(
                retrieval_mode == "hybrid"
                and latest_modifier
            ),
            broad_date_summary=(
                retrieval_mode == "chronological" and not latest_modifier
            ),
        )
    if kind == "yesterday":
        today = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        return TemporalIntent(
            kind,
            retrieval_mode,
            today - timedelta(days=1),
            today,
            prioritize_recency=(
                retrieval_mode == "hybrid"
                and latest_modifier
            ),
            broad_date_summary=(
                retrieval_mode == "chronological" and not latest_modifier
            ),
        )
    if kind == "recently":
        return TemporalIntent(
            kind,
            retrieval_mode,
            local_now - timedelta(hours=RECENTLY_HOURS),
            local_now,
        )
    return TemporalIntent(
        kind,
        retrieval_mode,
        captured_before=local_now,
        prioritize_recency=retrieval_mode == "hybrid",
    )
