"""Presentation-only localization for canonical YOLO11n COCO labels.

Database records and semantic descriptions continue to use canonical English
labels.  These translations are used only in prompts and public answers.
"""

import re


COCO_OBJECT_LABELS = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train",
    "truck", "boat", "traffic light", "fire hydrant", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep",
    "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard",
    "sports ball", "kite", "baseball bat", "baseball glove", "skateboard",
    "surfboard", "tennis racket", "bottle", "wine glass", "cup", "fork",
    "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv",
    "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave",
    "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush",
)

_FRENCH_LABELS = (
    "personne", "vélo", "voiture", "moto", "avion", "bus", "train",
    "camion", "bateau", "feu de circulation", "bouche d’incendie",
    "panneau stop", "parcmètre", "banc", "oiseau", "chat", "chien",
    "cheval", "mouton", "vache", "éléphant", "ours", "zèbre", "girafe",
    "sac à dos", "parapluie", "sac à main", "cravate", "valise",
    "frisbee", "skis", "snowboard", "ballon", "cerf-volant",
    "batte de baseball", "gant de baseball", "skateboard",
    "planche de surf", "raquette de tennis", "bouteille", "verre à vin",
    "tasse", "fourchette", "couteau", "cuillère", "bol", "banane",
    "pomme", "sandwich", "orange", "brocoli", "carotte", "hot-dog",
    "pizza", "beignet", "gâteau", "chaise", "canapé", "plante en pot",
    "lit", "table à manger", "toilettes", "téléviseur",
    "ordinateur portable", "souris", "télécommande", "clavier",
    "téléphone portable", "micro-ondes", "four", "grille-pain", "évier",
    "réfrigérateur", "livre", "horloge", "vase", "ciseaux",
    "ours en peluche", "sèche-cheveux", "brosse à dents",
)

_ARABIC_LABELS = (
    "شخص", "دراجة هوائية", "سيارة", "دراجة نارية", "طائرة", "حافلة",
    "قطار", "شاحنة", "قارب", "إشارة مرور", "صنبور إطفاء", "إشارة توقف",
    "عداد موقف سيارات", "مقعد", "طائر", "قطة", "كلب", "حصان", "خروف",
    "بقرة", "فيل", "دب", "حمار وحشي", "زرافة", "حقيبة ظهر", "مظلة",
    "حقيبة يد", "ربطة عنق", "حقيبة سفر", "قرص طائر", "زلاجات",
    "لوح تزلج على الثلج", "كرة رياضية", "طائرة ورقية", "مضرب بيسبول",
    "قفاز بيسبول", "لوح تزلج", "لوح ركوب أمواج", "مضرب تنس", "زجاجة",
    "كأس نبيذ", "كوب", "شوكة", "سكين", "ملعقة", "وعاء", "موزة",
    "تفاحة", "شطيرة", "برتقالة", "بروكلي", "جزرة", "نقانق", "بيتزا",
    "دونات", "كعكة", "كرسي", "أريكة", "نبتة في أصيص", "سرير",
    "طاولة طعام", "مرحاض", "تلفاز", "حاسوب محمول", "فأرة",
    "جهاز تحكم عن بعد", "لوحة مفاتيح", "هاتف محمول", "ميكروويف", "فرن",
    "محمصة خبز", "مغسلة", "ثلاجة", "كتاب", "ساعة", "مزهرية", "مقص",
    "دمية دب", "مجفف شعر", "فرشاة أسنان",
)

OBJECT_LABEL_TRANSLATIONS = {
    "en": dict(zip(COCO_OBJECT_LABELS, COCO_OBJECT_LABELS, strict=True)),
    "fr": dict(zip(COCO_OBJECT_LABELS, _FRENCH_LABELS, strict=True)),
    "ar": dict(zip(COCO_OBJECT_LABELS, _ARABIC_LABELS, strict=True)),
}

_REVERSE_TRANSLATIONS = {
    language: {
        " ".join(localized.casefold().split()): canonical
        for canonical, localized in translations.items()
    }
    for language, translations in OBJECT_LABEL_TRANSLATIONS.items()
}
_AMBIGUOUS_LITERAL_BRAND_LABELS = frozenset({"apple", "orange"})


def localize_object_label(label, language):
    normalized = " ".join((label or "").casefold().split())
    return OBJECT_LABEL_TRANSLATIONS.get(language, {}).get(normalized, label)


def canonical_object_label(label, language):
    normalized = " ".join((label or "").casefold().split())
    if normalized in COCO_OBJECT_LABELS:
        return normalized
    return _REVERSE_TRANSLATIONS.get(language, {}).get(normalized)


def _protect_ocr_text(answer, images):
    protected = {}
    result = answer
    values = sorted(
        {
            item.recognized_text
            for image in images
            for item in image.ocr_results
            if item.recognized_text and item.recognized_text in answer
        },
        key=len,
        reverse=True,
    )
    for index, value in enumerate(values):
        placeholder = f"\ue000{index}\ue001"
        result = result.replace(value, placeholder)
        protected[placeholder] = value
    return result, protected


def localize_answer_object_labels(answer, language, images, visible_objects=()):
    """Localize only COCO labels supported by answer evidence.

    Exact OCR substrings are protected first. Capitalized proper names are not
    generically rewritten; prompt localization handles normal sentence-level
    generation while this deterministic layer removes canonical lowercase
    label leakage.
    """

    if language == "en":
        return answer

    candidates = {
        detection.label.casefold()
        for image in images
        for detection in image.detections
        if detection.label.casefold() in COCO_OBJECT_LABELS
    }
    candidates.update(
        canonical
        for item in visible_objects
        if (canonical := canonical_object_label(item, language)) is not None
    )

    result, protected = _protect_ocr_text(answer, images)
    if language == "ar":
        # Fail closed against literal canonical English COCO words in Arabic
        # output even when provider metadata omitted the corresponding label.
        # OCR substrings are already protected and matching remains lowercase
        # and case-sensitive so proper names are not rewritten.
        candidates.update(
            canonical
            for canonical in COCO_OBJECT_LABELS
            if canonical not in _AMBIGUOUS_LITERAL_BRAND_LABELS
            if re.search(
                rf"(?<![A-Za-z]){re.escape(canonical)}(?![A-Za-z])",
                result,
            )
        )
        if re.search(r"(?<![A-Za-z])لaptop(?![A-Za-z])", result):
            candidates.add("laptop")
    for canonical in sorted(candidates, key=len, reverse=True):
        localized = localize_object_label(canonical, language)
        pattern = re.compile(
            rf"(?<![A-Za-z]){re.escape(canonical)}(?![A-Za-z])"
        )
        result = pattern.sub(localized, result)

    # Regression guard for the observed Arabic mixed-script rendering where
    # Arabic lam visually replaced the first Latin letter of "laptop".
    if language == "ar" and "laptop" in candidates:
        result = re.sub(
            r"(?<![A-Za-z])لaptop(?![A-Za-z])",
            localize_object_label("laptop", language),
            result,
        )

    for placeholder, value in protected.items():
        result = result.replace(placeholder, value)
    return result
