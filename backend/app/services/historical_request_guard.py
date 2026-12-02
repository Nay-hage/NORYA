"""Narrow guard for commands accidentally submitted to historical Q&A."""

import re
from dataclasses import dataclass

from backend.app.services.temporal_retrieval import (
    normalize_conversational_question,
)


@dataclass(frozen=True)
class HistoricalRequestClarification:
    reason: str
    message: str


_CAMERA_COMMANDS = {
    "en": re.compile(
        r"(?:(?:can|could|would) you )?(?:please )?"
        r"(?:open|start|launch|turn on) (?:the )?camera"
    ),
    "fr": re.compile(
        r"(?:(?:peux tu|pouvez vous|pourrais tu|pourriez vous) )?"
        r"(?:(?:s il te plait|s il vous plait) )?"
        r"(?:ouvrir|ouvre|ouvrez|demarrer|demarre|demarrez|"
        r"allumer|allume|allumez|lancer|lance|lancez) la camera"
    ),
    "ar": re.compile(
        r"(?:(?:(?:هل )?يمكنك|ممكن|فيك|بتقدر|بتقدري) )?"
        r"(?:تفتح|تفتحي|تشغل|تشغلي|افتح|افتحي|شغل|شغلي|فتح|تشغيل) "
        r"(?:ال)?كاميرا"
    ),
}

_KNOWN_MALFORMED_CAMERA_REQUESTS = {
    "en": {"camera", "the camera", "camera please"},
    "fr": {"camera", "la camera"},
    "ar": {"كاميرا", "الكاميرا", "فيك الكاميرا"},
}

_CLEARLY_INCOMPLETE_REQUESTS = {
    "en": {
        "open", "please", "can you", "could you", "would you",
        "can you please", "could you please", "would you please",
    },
    "fr": {
        "ouvre", "ouvrir", "peux tu", "pouvez vous", "s il te plait",
        "s il vous plait",
    },
    "ar": {
        "افتح", "افتحي", "شغل", "شغلي", "فيك", "ممكن", "لو سمحت",
        "من فضلك",
    },
}

_CLARIFICATIONS = {
    "camera_command": {
        "en": (
            "That sounds like a camera command. Use the Live Camera controls, "
            "or ask a question about stored observations."
        ),
        "fr": (
            "Cela ressemble à une commande de caméra. Utilisez les commandes "
            "de la caméra en direct ou posez une question sur les observations "
            "enregistrées."
        ),
        "ar": (
            "يبدو أن هذا أمر للكاميرا. استخدم عناصر التحكم بالكاميرا المباشرة، "
            "أو اطرح سؤالًا عن المشاهدات المحفوظة."
        ),
    },
    "incomplete": {
        "en": (
            "I did not receive a complete historical question. Please ask what "
            "you want to know about stored observations."
        ),
        "fr": (
            "Je n’ai pas reçu de question historique complète. Précisez ce que "
            "vous souhaitez savoir sur les observations enregistrées."
        ),
        "ar": (
            "لم أتلقَّ سؤالًا تاريخيًا كاملًا. وضّح ما تريد معرفته عن المشاهدات "
            "المحفوظة."
        ),
    },
}


def clarify_historical_request(question, language):
    """Return a clarification only for narrow, recognized non-Q&A inputs."""
    normalized = normalize_conversational_question(question, language)

    if not normalized:
        reason = "incomplete"
    elif normalized in _KNOWN_MALFORMED_CAMERA_REQUESTS.get(language, set()):
        reason = "camera_command"
    else:
        camera_pattern = _CAMERA_COMMANDS.get(language)
        if camera_pattern is not None and camera_pattern.fullmatch(normalized):
            reason = "camera_command"
        elif normalized in _CLEARLY_INCOMPLETE_REQUESTS.get(language, set()):
            reason = "incomplete"
        else:
            return None

    return HistoricalRequestClarification(
        reason=reason,
        message=_CLARIFICATIONS[reason][language],
    )
