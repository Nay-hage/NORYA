import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError

from backend.app.database.qa_history_repository import record_question_answer
from backend.app.services.visual_memory_lock import visual_memory_lock

logger = logging.getLogger(__name__)


async def persist_historical_answer(question, answer, asked_at):
    evidence = [
        {
            "frame_id": item.frame_id,
            "timestamp": item.timestamp,
            "similarity": item.similarity,
        }
        for item in answer.evidence
    ]
    return await _persist(
        question=question,
        answer=answer.answer,
        language=answer.language,
        question_type="historical",
        uncertain=answer.uncertain,
        evidence=evidence,
        asked_at=asked_at,
    )


async def persist_live_answer(question, answer, asked_at):
    evidence = [
        {
            "frame_id": answer.evidence.frame_id,
            "captured_at": answer.evidence.captured_at,
        }
    ]
    return await _persist(
        question=question,
        answer=answer.answer,
        language=answer.language,
        question_type="live",
        uncertain=answer.uncertain,
        evidence=evidence,
        asked_at=asked_at,
    )


async def _persist(**arguments):
    try:
        return await asyncio.to_thread(_persist_locked, arguments)
    except SQLAlchemyError:
        logger.exception(
            "Question and answer history could not be stored; the answer "
            "response is preserved."
        )
        return None


def _persist_locked(arguments):
    with visual_memory_lock:
        return record_question_answer(**arguments)
