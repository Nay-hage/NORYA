from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.database.models import (
    PrivacySettings,
    QuestionAnswerHistory,
)
from backend.app.database.session import session_scope


class QuestionAnswerHistoryConflict(Exception):
    pass


def _entry_response(entry):
    return {
        "id": entry.id,
        "question": entry.question,
        "answer": entry.answer,
        "language": entry.language,
        "question_type": entry.question_type,
        "uncertain": entry.uncertain,
        "evidence": entry.evidence,
        "asked_at": entry.asked_at,
    }


def _lock_privacy_settings(session):
    return session.scalar(
        select(PrivacySettings)
        .where(PrivacySettings.id == 1)
        .with_for_update()
    )


def _record(
    session,
    *,
    question,
    answer,
    language,
    question_type,
    uncertain,
    evidence,
    asked_at,
):
    settings = _lock_privacy_settings(session)
    if settings is None or not settings.qa_history_consent:
        return None

    if settings.qa_history_retention_days is not None:
        cutoff = asked_at - timedelta(
            days=settings.qa_history_retention_days
        )
        session.execute(
            delete(QuestionAnswerHistory).where(
                QuestionAnswerHistory.asked_at < cutoff
            )
        )

    entry = QuestionAnswerHistory(
        question=question,
        answer=answer,
        language=language,
        question_type=question_type,
        uncertain=uncertain,
        evidence=list(evidence),
        asked_at=asked_at,
    )
    session.add(entry)
    session.flush()
    return _entry_response(entry)


def record_question_answer(
    *,
    question,
    answer,
    language,
    question_type,
    uncertain,
    evidence,
    asked_at=None,
    session: Session | None = None,
):
    asked_at = asked_at or datetime.now(timezone.utc)
    arguments = {
        "question": question,
        "answer": answer,
        "language": language,
        "question_type": question_type,
        "uncertain": uncertain,
        "evidence": evidence,
        "asked_at": asked_at,
    }
    if session is not None:
        return _record(session, **arguments)
    with session_scope() as managed_session:
        return _record(managed_session, **arguments)


def _list_history(session, limit, offset):
    total = session.scalar(select(func.count(QuestionAnswerHistory.id))) or 0
    entries = list(
        session.scalars(
            select(QuestionAnswerHistory)
            .order_by(
                QuestionAnswerHistory.asked_at.desc(),
                QuestionAnswerHistory.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
    )
    return {
        "items": [_entry_response(entry) for entry in entries],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(entries) < total,
    }


def list_question_answer_history(
    *,
    limit=20,
    offset=0,
    session: Session | None = None,
):
    if session is not None:
        return _list_history(session, limit, offset)
    with session_scope() as managed_session:
        return _list_history(managed_session, limit, offset)


def _history_preview(session):
    count = session.scalar(select(func.count(QuestionAnswerHistory.id))) or 0
    return {"count": count}


def question_answer_history_preview(*, session: Session | None = None):
    if session is not None:
        return _history_preview(session)
    with session_scope() as managed_session:
        return _history_preview(managed_session)


def _retention_preview(session, retention_days, now):
    cutoff = now - timedelta(days=retention_days)
    ids = list(
        session.scalars(
            select(QuestionAnswerHistory.id)
            .where(QuestionAnswerHistory.asked_at < cutoff)
            .order_by(QuestionAnswerHistory.asked_at, QuestionAnswerHistory.id)
        )
    )
    return {
        "retention_days": retention_days,
        "cutoff": cutoff,
        "count": len(ids),
        "entry_ids": ids,
    }


def question_answer_retention_preview(
    retention_days,
    *,
    now=None,
    session: Session | None = None,
):
    now = now or datetime.now(timezone.utc)
    if session is not None:
        return _retention_preview(session, retention_days, now)
    with session_scope() as managed_session:
        return _retention_preview(managed_session, retention_days, now)


def _delete_expected(session, statement, expected_count):
    _lock_privacy_settings(session)
    matching_count = session.scalar(
        select(func.count()).select_from(statement.subquery())
    ) or 0
    if matching_count != expected_count:
        raise QuestionAnswerHistoryConflict(
            "Question history changed after the deletion preview."
        )
    result = session.execute(
        delete(QuestionAnswerHistory).where(
            QuestionAnswerHistory.id.in_(statement)
        )
    )
    return {"deleted": result.rowcount or 0}


def delete_question_answer_history(
    expected_count,
    *,
    session: Session | None = None,
):
    statement = select(QuestionAnswerHistory.id)
    if session is not None:
        return _delete_expected(session, statement, expected_count)
    with session_scope() as managed_session:
        return _delete_expected(managed_session, statement, expected_count)


def apply_question_answer_retention(
    retention_days,
    expected_count,
    *,
    now=None,
    session: Session | None = None,
):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=retention_days)
    statement = select(QuestionAnswerHistory.id).where(
        QuestionAnswerHistory.asked_at < cutoff
    )
    if session is not None:
        return _delete_expected(session, statement, expected_count)
    with session_scope() as managed_session:
        return _delete_expected(managed_session, statement, expected_count)


def _delete_entry(session, entry_id):
    _lock_privacy_settings(session)
    result = session.execute(
        delete(QuestionAnswerHistory).where(
            QuestionAnswerHistory.id == entry_id
        )
    )
    return result.rowcount == 1


def delete_question_answer_entry(
    entry_id,
    *,
    session: Session | None = None,
):
    if session is not None:
        return _delete_entry(session, entry_id)
    with session_scope() as managed_session:
        return _delete_entry(managed_session, entry_id)


def remove_frame_evidence_references(frame_ids, *, session: Session):
    """Remove evidence links to deleted frames without deleting Q&A history."""
    selected_ids = set(frame_ids)
    if not selected_ids:
        return {"updated_entries": 0, "removed_references": 0}

    updated_entries = 0
    removed_references = 0
    entries = session.scalars(select(QuestionAnswerHistory))
    for entry in entries:
        evidence = list(entry.evidence or [])
        retained = [
            item
            for item in evidence
            if not (
                isinstance(item, dict)
                and item.get("frame_id") in selected_ids
            )
        ]
        removed = len(evidence) - len(retained)
        if removed:
            entry.evidence = retained
            updated_entries += 1
            removed_references += removed

    return {
        "updated_entries": updated_entries,
        "removed_references": removed_references,
    }
