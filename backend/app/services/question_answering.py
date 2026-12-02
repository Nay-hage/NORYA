import asyncio
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from time import perf_counter

from backend.app.core.config import (
    APP_TIMEZONE,
    CAPTURED_FRAMES,
    FRAME_OBJECT_MIN_CONFIDENCE,
    VISION_MAX_IMAGE_BYTES,
    VISION_MAX_IMAGES,
    VISION_MAX_QUESTION_LENGTH,
    VISION_RETRIEVAL_CANDIDATES,
    VISION_TEMPORAL_MAX_IMAGES,
    VISION_TEMPORAL_SEMANTIC_CANDIDATES,
)
from backend.app.database.repository import (
    chronological_search,
    semantic_search,
)
from backend.app.services.answer_validation import validate_vision_answer
from backend.app.services.embeddings import embed_query
from backend.app.services.historical_request_guard import (
    clarify_historical_request,
)
from backend.app.services.image_selection import (
    ImageCandidate,
    select_image_candidates,
)
from backend.app.services.performance_telemetry import performance_telemetry
from backend.app.services.qwen_inference import (
    QwenInferenceBusy,
    qwen_inference_manager,
)
from backend.app.services.temporal_retrieval import (
    interpret_temporal_question,
)
from backend.app.services.vision_language import (
    VisionDetection,
    VisionImage,
    VisionLanguageProvider,
    VisionOCRResult,
    VisionProviderTimeout,
)


SUPPORTED_LANGUAGES = frozenset({"en", "fr", "ar"})
_MONTH_NAMES = {
    "en": (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November",
        "December",
    ),
    "fr": (
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre",
        "décembre",
    ),
    "ar": (
        "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
        "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
    ),
}
NO_EVIDENCE_ANSWERS = {
    "en": "I could not find a stored image with enough evidence to answer.",
    "fr": "Je n’ai trouvé aucune image enregistrée permettant de répondre.",
    "ar": "لم أجد صورة محفوظة تحتوي على أدلة كافية للإجابة.",
}
NO_TEMPORAL_EVIDENCE_ANSWERS = {
    "en": "I could not find a stored observation matching the requested time.",
    "fr": (
        "Je n’ai trouvé aucune observation enregistrée correspondant à la "
        "période demandée."
    ),
    "ar": "لم أجد ملاحظة محفوظة تطابق الوقت المطلوب.",
}
UNSUPPORTED_TEMPORAL_ANSWERS = {
    "en": "I could not safely interpret the requested time period. Please rephrase it using today, yesterday, recently, latest, or a specific date.",
    "fr": "Je n’ai pas pu interpréter la période demandée de façon sûre. Reformulez avec aujourd’hui, hier, récemment, la plus récente ou une date précise.",
    "ar": "لم أتمكن من تفسير الفترة الزمنية المطلوبة بشكل آمن. أعد صياغتها باستخدام اليوم أو أمس أو مؤخرًا أو الأحدث أو تاريخ محدد.",
}


def _reference_time(now):
    if now is None:
        return datetime.now(APP_TIMEZONE)
    if now.tzinfo is None:
        return now.replace(tzinfo=APP_TIMEZONE)
    return now.astimezone(APP_TIMEZONE)


def _captured_at(timestamp):
    value = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if value.tzinfo is None:
        return value.replace(tzinfo=APP_TIMEZONE)
    return value.astimezone(APP_TIMEZONE)


def _localized_capture_time(value, language):
    month = _MONTH_NAMES[language][value.month - 1]
    if language == "en":
        hour = value.hour % 12 or 12
        period = "AM" if value.hour < 12 else "PM"
        return (
            f"{month} {value.day}, {value.year} at "
            f"{hour}:{value.minute:02d} {period}"
        )
    if language == "fr":
        return (
            f"{value.day} {month} {value.year} à "
            f"{value.hour:02d}:{value.minute:02d}"
        )
    return (
        f"{value.day} {month} {value.year} الساعة "
        f"{value.hour:02d}:{value.minute:02d}"
    )


def _localized_observation_age(captured_at, reference_time, language):
    seconds = max(0, int((reference_time - captured_at).total_seconds()))
    if seconds < 60:
        return {
            "en": "less than one minute before this question",
            "fr": "moins d’une minute avant cette question",
            "ar": "قبل هذا السؤال بأقل من دقيقة",
        }[language]

    if seconds < 3600:
        value = max(1, round(seconds / 60))
        units = {
            "en": "minute" if value == 1 else "minutes",
            "fr": "minute" if value == 1 else "minutes",
            "ar": "دقيقة" if value == 1 else "دقائق",
        }
    elif seconds < 86400:
        value = max(1, round(seconds / 3600))
        units = {
            "en": "hour" if value == 1 else "hours",
            "fr": "heure" if value == 1 else "heures",
            "ar": "ساعة" if value == 1 else "ساعات",
        }
    else:
        value = max(1, round(seconds / 86400))
        units = {
            "en": "day" if value == 1 else "days",
            "fr": "jour" if value == 1 else "jours",
            "ar": "يوم" if value == 1 else "أيام",
        }

    if language == "ar":
        return f"قبل هذا السؤال بحوالي {value} {units[language]}"
    if language == "fr":
        return (
            f"environ {value} {units[language]} avant cette question"
        )
    return f"about {value} {units[language]} before this question"


def _add_latest_observation_context(
    answer,
    language,
    timestamp,
    reference_time,
):
    captured_at = _captured_at(timestamp)
    capture_time = _localized_capture_time(captured_at, language)
    age = _localized_observation_age(
        captured_at,
        reference_time,
        language,
    )
    templates = {
        "en": (
            "The latest stored observation was captured on "
            "{capture_time}, {age}. {answer}"
        ),
        "fr": (
            "La dernière observation enregistrée a été capturée le "
            "{capture_time}, {age}. {answer}"
        ),
        "ar": (
            "تم التقاط أحدث ملاحظة محفوظة في {capture_time}، {age}. "
            "{answer}"
        ),
    }
    return templates[language].format(
        capture_time=capture_time,
        age=age,
        answer=answer,
    )


def _needs_latest_observation_context(temporal_intent):
    return (
        temporal_intent is not None
        and temporal_intent.retrieval_mode == "chronological"
        and temporal_intent.kind in {"immediate_past", "latest"}
    )


@dataclass(frozen=True)
class Evidence:
    frame_id: int
    timestamp: str
    similarity: float


@dataclass(frozen=True)
class GroundedAnswer:
    answer: str
    language: str
    evidence: list[Evidence]
    uncertain: bool


@dataclass(frozen=True)
class LiveQuestionEvidence:
    captured_at: str
    frame_id: int | None


@dataclass(frozen=True)
class LiveGroundedAnswer:
    answer: str
    language: str
    uncertain: bool
    evidence: LiveQuestionEvidence
    performance: object | None = None


def validate_question(question):
    clean_question = " ".join(question.split())

    if not clean_question:
        raise ValueError("Question cannot be empty")

    if len(clean_question) > VISION_MAX_QUESTION_LENGTH:
        raise ValueError("Question is too long")

    return clean_question


def _load_retrieved_images(results):
    candidates = []

    for result in results:
        image_path = CAPTURED_FRAMES / result["filename"]

        try:
            file_size = image_path.stat().st_size
        except OSError:
            continue

        if file_size <= 0 or file_size > VISION_MAX_IMAGE_BYTES:
            continue

        try:
            content = image_path.read_bytes()
        except OSError:
            continue

        if len(content) != file_size:
            continue

        candidates.append(
            ImageCandidate(
                image=VisionImage(
                    frame_id=result["id"],
                    timestamp=result["timestamp"],
                    content=content,
                    detections=tuple(
                        VisionDetection(
                            label=detection["label"],
                            confidence=detection.get("confidence"),
                        )
                        for detection in result.get("object_detections", [])
                        if (
                            detection.get("confidence") is None
                            or detection["confidence"]
                            >= FRAME_OBJECT_MIN_CONFIDENCE
                        )
                    ),
                    ocr_results=tuple(
                        VisionOCRResult(
                            recognized_text=ocr_result["recognized_text"],
                            language=ocr_result.get("language"),
                            confidence=ocr_result.get("confidence"),
                        )
                        for ocr_result in result.get("ocr_results", [])
                    ),
                ),
                similarity=result["similarity"],
            )
        )

    return candidates


def _filter_temporal_results(results, temporal_intent):
    if temporal_intent is None:
        return results

    filtered = []
    for result in results:
        try:
            captured_at = datetime.fromisoformat(
                result["timestamp"].replace("Z", "+00:00")
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if captured_at.tzinfo is None:
            captured_at = captured_at.replace(tzinfo=APP_TIMEZONE)
        else:
            captured_at = captured_at.astimezone(APP_TIMEZONE)
        if (
            temporal_intent.captured_from is not None
            and captured_at < temporal_intent.captured_from
        ):
            continue
        if (
            temporal_intent.captured_before is not None
            and captured_at >= temporal_intent.captured_before
        ):
            continue
        filtered.append(result)
    return filtered


async def answer_question(
    question,
    language,
    provider: VisionLanguageProvider,
    *,
    max_images=VISION_MAX_IMAGES,
    now=None,
):
    clean_question = validate_question(question)

    if language not in SUPPORTED_LANGUAGES:
        raise ValueError("Unsupported language")
    clarification = clarify_historical_request(clean_question, language)
    if clarification is not None:
        return GroundedAnswer(
            answer=clarification.message,
            language=language,
            evidence=[],
            uncertain=True,
        )
    trace = performance_telemetry.start("historical")
    retrieval_started = perf_counter()
    try:
        reference_time = _reference_time(now)
        image_limit = max(1, min(int(max_images), VISION_MAX_IMAGES))
        temporal_intent = interpret_temporal_question(
            clean_question,
            language,
            now=reference_time,
        )
        if temporal_intent is not None and temporal_intent.kind == "unsupported":
            trace.record_stage(
                "historical_retrieval",
                (perf_counter() - retrieval_started) * 1000.0,
            )
            trace.finish("success")
            return GroundedAnswer(
                answer=UNSUPPORTED_TEMPORAL_ANSWERS[language],
                language=language,
                evidence=[],
                uncertain=True,
            )
        retrieval_limit = max(image_limit, VISION_RETRIEVAL_CANDIDATES)
        if (
            temporal_intent is not None
            and temporal_intent.retrieval_mode == "chronological"
        ):
            with trace.stage("database_retrieval"):
                results = await asyncio.to_thread(
                    chronological_search,
                    retrieval_limit,
                    captured_from=temporal_intent.captured_from,
                    captured_before=temporal_intent.captured_before,
                )
        else:
            with trace.stage("e5_embedding"):
                query_embedding = await asyncio.to_thread(
                    embed_query,
                    clean_question,
                )
            search_options = {}
            if temporal_intent is not None:
                search_options = {
                    "captured_from": temporal_intent.captured_from,
                    "captured_before": temporal_intent.captured_before,
                    "prioritize_recency": temporal_intent.prioritize_recency,
                }
                if temporal_intent.prioritize_recency:
                    search_options["candidate_limit"] = max(
                        retrieval_limit, VISION_TEMPORAL_SEMANTIC_CANDIDATES
                    )
            with trace.stage("database_retrieval"):
                results = await asyncio.to_thread(
                    semantic_search,
                    query_embedding,
                    retrieval_limit,
                    **search_options,
                )
        results = _filter_temporal_results(results, temporal_intent)
        with trace.stage("image_preparation"):
            candidates = await asyncio.to_thread(
                _load_retrieved_images,
                results,
            )
        selection_limit = (
            min(image_limit, VISION_TEMPORAL_MAX_IMAGES)
            if temporal_intent is not None
            else image_limit
        )
        with trace.stage("image_selection"):
            selected = await asyncio.to_thread(
                select_image_candidates,
                clean_question,
                language,
                candidates,
                max_images=selection_limit,
            )
        images = [candidate.image for candidate in selected]
        evidence = [
            Evidence(
                frame_id=candidate.image.frame_id,
                timestamp=candidate.image.timestamp,
                similarity=candidate.similarity,
            )
            for candidate in selected
        ]
        trace.evidence_image_count = len(images)
        trace.record_stage(
            "historical_retrieval",
            (perf_counter() - retrieval_started) * 1000.0,
        )

        if not images:
            trace.finish("success")
            return GroundedAnswer(
                answer=(
                    NO_TEMPORAL_EVIDENCE_ANSWERS[language]
                    if temporal_intent is not None
                    else NO_EVIDENCE_ANSWERS[language]
                ),
                language=language,
                evidence=[],
                uncertain=True,
            )

        inference = await qwen_inference_manager.run(
            partial(
                provider.answer,
                clean_question,
                language,
                images,
            )
        )
        trace.queue_wait_ms = inference.queue_wait_ms
        generated = inference.value
        trace.apply_provider_metrics(generated.provider_metrics)
        with trace.stage("answer_validation"):
            validated = validate_vision_answer(
                generated,
                language,
                images,
                question=clean_question,
            )
        supported_evidence = [
            evidence[index - 1]
            for index in validated.supported_image_indices
        ]
        answer = validated.answer
        if _needs_latest_observation_context(temporal_intent):
            answer = _add_latest_observation_context(
                answer,
                language,
                evidence[0].timestamp,
                reference_time,
            )
        response = GroundedAnswer(
            answer=answer,
            language=language,
            evidence=supported_evidence,
            uncertain=validated.uncertain,
        )
        trace.finish("success")
        return response
    except asyncio.CancelledError:
        trace.finish("cancellation")
        raise
    except QwenInferenceBusy as error:
        trace.queue_wait_ms = error.queue_wait_ms
        trace.finish(error.reason)
        raise
    except VisionProviderTimeout:
        trace.finish("timeout")
        raise
    except BaseException:
        trace.finish("failure")
        raise


async def answer_live_question(
    question,
    language,
    provider: VisionLanguageProvider,
    snapshot,
):
    clean_question = validate_question(question)

    if language not in SUPPORTED_LANGUAGES:
        raise ValueError("Unsupported language")

    trace = performance_telemetry.start("live")
    try:
        with trace.stage("image_preparation"):
            image = VisionImage(
                frame_id=snapshot.frame_id or 0,
                timestamp=snapshot.captured_at.isoformat(),
                content=snapshot.content,
                detections=tuple(
                    VisionDetection(
                        item["label"],
                        item.get("confidence"),
                    )
                    for item in snapshot.object_detections
                ),
                ocr_results=tuple(
                    VisionOCRResult(
                        item["recognized_text"],
                        item.get("language"),
                        item.get("confidence"),
                    )
                    for item in snapshot.ocr_results
                ),
            )
        trace.evidence_image_count = 1
        inference = await qwen_inference_manager.run(
            partial(
                provider.answer,
                clean_question,
                language,
                [image],
                evidence_context="live",
            )
        )
        trace.queue_wait_ms = inference.queue_wait_ms
        generated = inference.value
        trace.apply_provider_metrics(generated.provider_metrics)
        with trace.stage("answer_validation"):
            validated = validate_vision_answer(
                generated,
                language,
                [image],
                evidence_context="live",
                question=clean_question,
            )
        performance = trace.finish("success")
        response = LiveGroundedAnswer(
            answer=validated.answer,
            language=language,
            uncertain=validated.uncertain,
            evidence=LiveQuestionEvidence(
                captured_at=snapshot.captured_at.isoformat(),
                frame_id=snapshot.frame_id,
            ),
            performance=performance,
        )
        return response
    except asyncio.CancelledError:
        trace.finish("cancellation")
        raise
    except QwenInferenceBusy as error:
        trace.queue_wait_ms = error.queue_wait_ms
        trace.finish(error.reason)
        raise
    except VisionProviderTimeout:
        trace.finish("timeout")
        raise
    except BaseException:
        trace.finish("failure")
        raise
