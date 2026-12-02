import json
import logging
import math
import os
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from uuid import uuid4

from PIL import Image
from sqlalchemy import select, text

from backend.app.core.config import (
    BACKUP_MAX_ARCHIVE_BYTES,
    BACKUP_MAX_FILES,
    CAPTURED_FRAMES,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL_NAME,
)
from backend.app.database.models import (
    Frame,
    FrameEmbedding,
    OCRResult,
    ObjectDetection,
    PrivacySettings,
    QuestionAnswerHistory,
)
from backend.app.database.privacy_repository import (
    count_frames,
    delete_frames,
    get_frames_by_ids,
    list_all_frames,
    list_frames_before,
    get_privacy_preferences,
)
from backend.app.database.qa_history_repository import (
    remove_frame_evidence_references,
)
from backend.app.database.session import SessionLocal
from backend.app.services.visual_memory_lock import visual_memory_lock

BACKUP_FORMAT_VERSION = 1
LATEST_BACKUP_FORMAT_VERSION = 2
SUPPORTED_BACKUP_FORMAT_VERSIONS = {1, 2}
RESTORE_JOURNAL_VERSION = 1
RESTORE_JOURNAL_PHASES = {
    "prepared",
    "files_placed",
    "database_committed",
}
logger = logging.getLogger(__name__)


class DataManagementError(RuntimeError):
    pass


def _safe_image_path(directory, filename):
    if not filename or Path(filename).name != filename:
        raise DataManagementError("A stored image filename is unsafe.")
    candidate = (directory / filename).resolve()
    base = directory.resolve()
    if not candidate.is_relative_to(base) or candidate.suffix.lower() not in {".jpg", ".jpeg"}:
        raise DataManagementError("A stored image filename is unsafe.")
    return candidate


def retention_preview(
    retention_days,
    *,
    now=None,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
):
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    with session_factory() as session:
        frames = list_frames_before(cutoff, session=session)
    missing_images = []
    recoverable_bytes = 0
    for frame in frames:
        image_path = _safe_image_path(image_directory, frame.filename)
        if image_path.is_file():
            recoverable_bytes += image_path.stat().st_size
        else:
            missing_images.append(frame.filename)

    return {
        "retention_days": retention_days,
        "cutoff": cutoff,
        "count": len(frames),
        "frame_ids": [frame.id for frame in frames],
        "missing_images": missing_images,
        "recoverable_bytes": recoverable_bytes,
    }


def all_history_preview(*, session_factory=SessionLocal):
    with session_factory() as session:
        total = count_frames(session=session)
    return {"count": total}


def consistency_report(*, session_factory=SessionLocal, image_directory=CAPTURED_FRAMES):
    with session_factory() as session:
        database_filenames = {
            frame.filename for frame in list_all_frames(session=session)
        }
    disk_filenames = {
        path.name
        for path in image_directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg"}
    }
    recovery_artifacts = sorted(
        path.name
        for path in image_directory.iterdir()
        if path.name.startswith((".deletion-", ".restore-journal-"))
    )
    return {
        "database_records": len(database_filenames),
        "image_files": len(disk_filenames),
        "missing_images": sorted(database_filenames - disk_filenames),
        "orphan_images": sorted(disk_filenames - database_filenames),
        "recovery_artifacts": recovery_artifacts,
    }


def delete_observations(frame_ids, expected_count, *, session_factory=SessionLocal, image_directory=CAPTURED_FRAMES):
    unique_ids = sorted(set(frame_ids))
    if expected_count is not None and len(unique_ids) != expected_count:
        raise DataManagementError("The deletion preview is stale. Preview the data again.")

    with visual_memory_lock:
        with session_factory() as session:
            frames = get_frames_by_ids(unique_ids, session=session)
            if len(frames) != len(unique_ids):
                raise DataManagementError("The deletion preview is stale. Preview the data again.")

            quarantine = image_directory / f".deletion-{uuid4().hex}"
            quarantine.mkdir(parents=False, exist_ok=False)
            moved = []
            missing = []
            try:
                for frame in frames:
                    source = _safe_image_path(image_directory, frame.filename)
                    if not source.is_file():
                        missing.append(frame.filename)
                        continue
                    destination = quarantine / frame.filename
                    os.replace(source, destination)
                    moved.append((source, destination))

                evidence_result = remove_frame_evidence_references(
                    unique_ids,
                    session=session,
                )
                deleted = delete_frames(unique_ids, session=session)
                if deleted != len(unique_ids):
                    raise DataManagementError("Not every selected observation could be deleted.")
                session.commit()
            except Exception:
                session.rollback()
                for source, destination in reversed(moved):
                    if destination.exists() and not source.exists():
                        os.replace(destination, source)
                shutil.rmtree(quarantine, ignore_errors=True)
                raise

            cleanup_errors = []
            try:
                shutil.rmtree(quarantine)
            except OSError as error:
                cleanup_errors.append(str(error))
            return {
                "deleted": deleted,
                "missing_images": missing,
                "cleanup_warnings": cleanup_errors,
                **evidence_result,
            }


def _iso(value):
    return value.isoformat() if value is not None else None


def _frame_record(frame):
    return {
        "id": frame.id,
        "filename": frame.filename,
        "captured_at": _iso(frame.captured_at),
        "processing_status": frame.processing_status,
        "image_width": frame.image_width,
        "image_height": frame.image_height,
        "file_size": frame.file_size,
        "checksum": frame.checksum,
        "created_at": _iso(frame.created_at),
        "object_detections": [
            {
                "id": item.id,
                "label": item.label,
                "confidence": item.confidence,
                "bbox_x_min": item.bbox_x_min,
                "bbox_y_min": item.bbox_y_min,
                "bbox_x_max": item.bbox_x_max,
                "bbox_y_max": item.bbox_y_max,
                "created_at": _iso(item.created_at),
            }
            for item in frame.object_detections
        ],
        "ocr_results": [
            {
                "id": item.id,
                "recognized_text": item.recognized_text,
                "language": item.language,
                "confidence": item.confidence,
                "created_at": _iso(item.created_at),
            }
            for item in frame.ocr_results
        ],
        "embedding": None if frame.semantic_embedding is None else {
            "id": frame.semantic_embedding.id,
            "embedding": list(frame.semantic_embedding.embedding),
            "source_text": frame.semantic_embedding.source_text,
            "model_name": frame.semantic_embedding.model_name,
            "created_at": _iso(frame.semantic_embedding.created_at),
            "updated_at": _iso(frame.semantic_embedding.updated_at),
        },
    }


def create_backup(*, session_factory=SessionLocal, image_directory=CAPTURED_FRAMES):
    output = Path(tempfile.mkstemp(prefix="norya-backup-", suffix=".zip")[1])
    try:
        with visual_memory_lock:
            with session_factory() as session:
                records = [_frame_record(frame) for frame in list_all_frames(session=session)]
            data_bytes = json.dumps(
                {"frames": records}, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            files = {
                "data.json": {"sha256": sha256(data_bytes).hexdigest(), "size": len(data_bytes)}
            }
            missing = []
            image_paths = []
            for record in records:
                path = _safe_image_path(image_directory, record["filename"])
                if not path.is_file():
                    missing.append(record["filename"])
                    continue
                content_hash = sha256(path.read_bytes()).hexdigest()
                archive_name = f"images/{record['filename']}"
                files[archive_name] = {"sha256": content_hash, "size": path.stat().st_size}
                image_paths.append((path, archive_name))

            manifest = {
                "format": "norya-visual-memory",
                "version": BACKUP_FORMAT_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "embedding_dimensions": EMBEDDING_DIMENSIONS,
                "counts": {"frames": len(records), "images": len(image_paths)},
                "missing_images": missing,
                "files": files,
            }
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                archive.writestr("data.json", data_bytes)
                for path, archive_name in image_paths:
                    archive.write(path, archive_name)
        return output, manifest
    except Exception:
        output.unlink(missing_ok=True)
        raise


def _safe_members(archive):
    members = archive.infolist()
    if len(members) > BACKUP_MAX_FILES:
        raise DataManagementError("The backup contains too many files.")
    total = 0
    names = set()
    for member in members:
        if member.filename in names:
            raise DataManagementError("The backup contains duplicate file entries.")
        names.add(member.filename)
        path = PurePosixPath(member.filename)
        if path.is_absolute() or ".." in path.parts or member.is_dir():
            raise DataManagementError("The backup contains an unsafe path.")
        if member.external_attr >> 16 & 0o170000 == 0o120000:
            raise DataManagementError("The backup contains an unsupported symbolic link.")
        total += member.file_size
        if total > BACKUP_MAX_ARCHIVE_BYTES:
            raise DataManagementError("The expanded backup is too large.")
    return members


def _validate_frame_record(record):
    if not isinstance(record, dict):
        raise DataManagementError("A backup frame record is invalid.")
    required = {
        "id",
        "filename",
        "captured_at",
        "processing_status",
        "image_width",
        "image_height",
        "file_size",
        "checksum",
        "created_at",
        "object_detections",
        "ocr_results",
        "embedding",
    }
    if not required.issubset(record):
        raise DataManagementError("A backup frame record is incomplete.")
    filename = record["filename"]
    if (
        not isinstance(record["id"], int)
        or record["id"] <= 0
        or not isinstance(filename, str)
        or PurePosixPath(filename).name != filename
        or Path(filename).suffix.lower() not in {".jpg", ".jpeg"}
    ):
        raise DataManagementError("A backup frame identifier or filename is invalid.")
    if record["processing_status"] not in {"pending", "ready", "missing"}:
        raise DataManagementError("A backup processing status is invalid.")
    if not isinstance(record["object_detections"], list) or not isinstance(record["ocr_results"], list):
        raise DataManagementError("Backup metadata relationships are invalid.")
    embedding = record["embedding"]
    if embedding is not None:
        if not isinstance(embedding, dict) or not isinstance(embedding.get("embedding"), list):
            raise DataManagementError("A backup embedding is invalid.")
        if len(embedding["embedding"]) != EMBEDDING_DIMENSIONS:
            raise DataManagementError("A backup embedding has the wrong dimensions.")


def validate_backup(content):
    report = {"valid": False, "restorable": False, "format_version": None, "frames": 0, "images": 0, "missing_images": [], "errors": []}
    if len(content) > BACKUP_MAX_ARCHIVE_BYTES:
        report["errors"].append("The backup archive is too large.")
        return report
    try:
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "backup.zip"
            archive_path.write_bytes(content)
            with zipfile.ZipFile(archive_path) as archive:
                members = _safe_members(archive)
                names = {member.filename for member in members}
                if "manifest.json" not in names or "data.json" not in names:
                    raise DataManagementError("The backup manifest or data file is missing.")
                manifest = json.loads(archive.read("manifest.json"))
                data = json.loads(archive.read("data.json"))
                if manifest.get("format") != "norya-visual-memory" or manifest.get("version") != BACKUP_FORMAT_VERSION:
                    raise DataManagementError("The backup format is not supported.")
                manifest_files = manifest.get("files")
                if not isinstance(manifest_files, dict):
                    raise DataManagementError("The backup file manifest is invalid.")
                expected_archive_names = {"manifest.json", *manifest_files}
                if "data.json" not in manifest_files:
                    raise DataManagementError("The backup data file is not covered by the manifest.")
                if names != expected_archive_names:
                    raise DataManagementError("The backup contains files not covered by the manifest.")
                for filename, expected in manifest_files.items():
                    if not isinstance(filename, str) or not isinstance(expected, dict):
                        raise DataManagementError("The backup file manifest is invalid.")
                    if filename not in names:
                        raise DataManagementError(f"A required backup file is missing: {filename}")
                    payload = archive.read(filename)
                    if len(payload) != expected.get("size") or sha256(payload).hexdigest() != expected.get("sha256"):
                        raise DataManagementError(f"Integrity validation failed for {filename}")
                frames = data.get("frames")
                if not isinstance(frames, list):
                    raise DataManagementError("The backup frame data is invalid.")
                for record in frames:
                    _validate_frame_record(record)
                frame_ids = [record["id"] for record in frames]
                frame_filenames = [record["filename"] for record in frames]
                if len(frame_ids) != len(set(frame_ids)) or len(frame_filenames) != len(set(frame_filenames)):
                    raise DataManagementError("The backup contains duplicate frame records.")
                image_names = {name.removeprefix("images/") for name in names if name.startswith("images/")}
                missing = [record.get("filename", "") for record in frames if record.get("filename") not in image_names]
                report.update({
                    "valid": True,
                    "restorable": not missing,
                    "format_version": manifest["version"],
                    "frames": len(frames),
                    "images": len(image_names),
                    "missing_images": missing,
                })
    except (
        DataManagementError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RuntimeError,
        UnicodeError,
        zipfile.BadZipFile,
        json.JSONDecodeError,
    ) as error:
        report["errors"].append(str(error))
    return report


def _parse_datetime(value):
    return datetime.fromisoformat(value) if value is not None else None


def restore_backup(content, *, session_factory=SessionLocal, image_directory=CAPTURED_FRAMES):
    report = validate_backup(content)
    if not report["restorable"]:
        raise DataManagementError("The backup is not safe to restore: " + "; ".join(report["errors"] or report["missing_images"]))

    warnings = []
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory)
        archive_path = staging / "backup.zip"
        archive_path.write_bytes(content)
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(staging / "content")
        root = staging / "content"
        data = json.loads((root / "data.json").read_text(encoding="utf-8"))
        records = data["frames"]

        with visual_memory_lock:
            with session_factory() as session:
                ids = [record["id"] for record in records]
                filenames = [record["filename"] for record in records]
                if session.scalars(select(Frame.id).where(Frame.id.in_(ids))).first() is not None:
                    raise DataManagementError("Restore stopped because a frame ID already exists.")
                if session.scalars(select(Frame.filename).where(Frame.filename.in_(filenames))).first() is not None:
                    raise DataManagementError("Restore stopped because a filename already exists.")
                for filename in filenames:
                    if _safe_image_path(image_directory, filename).exists():
                        raise DataManagementError("Restore stopped because an image file already exists.")

                placed = []
                journal = image_directory / f".restore-journal-{uuid4().hex}.json"
                try:
                    for record in records:
                        frame = Frame(
                            id=record["id"], filename=record["filename"],
                            captured_at=_parse_datetime(record["captured_at"]),
                            processing_status=record["processing_status"],
                            image_width=record["image_width"], image_height=record["image_height"],
                            file_size=record["file_size"], checksum=record["checksum"],
                            created_at=_parse_datetime(record["created_at"]),
                        )
                        for item in record["object_detections"]:
                            frame.object_detections.append(ObjectDetection(
                                id=item["id"], label=item["label"], confidence=item["confidence"],
                                bbox_x_min=item["bbox_x_min"], bbox_y_min=item["bbox_y_min"],
                                bbox_x_max=item["bbox_x_max"], bbox_y_max=item["bbox_y_max"],
                                created_at=_parse_datetime(item["created_at"]),
                            ))
                        for item in record["ocr_results"]:
                            frame.ocr_results.append(OCRResult(
                                id=item["id"], recognized_text=item["recognized_text"],
                                language=item["language"], confidence=item["confidence"],
                                created_at=_parse_datetime(item["created_at"]),
                            ))
                        item = record["embedding"]
                        if item is not None:
                            frame.semantic_embedding = FrameEmbedding(
                                id=item["id"], embedding=item["embedding"], source_text=item["source_text"],
                                model_name=item["model_name"], created_at=_parse_datetime(item["created_at"]),
                                updated_at=_parse_datetime(item["updated_at"]),
                            )
                        session.add(frame)

                    session.flush()
                    image_directory.mkdir(parents=True, exist_ok=True)
                    journal.write_text(
                        json.dumps({"frame_ids": ids, "filenames": filenames}),
                        encoding="utf-8",
                    )
                    for filename in filenames:
                        source = root / "images" / filename
                        destination = _safe_image_path(image_directory, filename)
                        temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.restore")
                        shutil.copyfile(source, temporary)
                        os.replace(temporary, destination)
                        placed.append(destination)
                    for table in ("frames", "object_detections", "ocr_results", "frame_embeddings"):
                        session.execute(text(
                            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {table}), 1), true)"
                        ))
                    session.commit()
                    try:
                        journal.unlink(missing_ok=True)
                    except OSError as error:
                        warnings.append(
                            f"Restore completed, but its recovery journal remains: {error}"
                        )
                except Exception:
                    session.rollback()
                    for path in placed:
                        path.unlink(missing_ok=True)
                    journal.unlink(missing_ok=True)
                    raise
        return {
            "restored_frames": len(records),
            "restored_images": len(records),
            "warnings": warnings,
        }


# The original version-1 implementation above is intentionally retained as a
# frozen compatibility path. Version-dispatched public functions are defined
# below, with version 2 as the default export format.
_create_backup_v1 = create_backup
_validate_backup_v1 = validate_backup
_restore_backup_v1 = restore_backup


class RestoreRecoveryError(DataManagementError):
    pass


def _backup_schema_is_compatible(source_revision, destination_revision):
    if source_revision == destination_revision:
        return True
    # Revision 20261128_05 adds only an enabled-by-default privacy preference.
    # Backup privacy snapshots are informational and never replace destination
    # policy, so a 20261125_04 v2 archive remains safe to restore after it.
    return (source_revision, destination_revision) in {
        ("20261125_04", "20261128_05"),
        ("20261125_04", "20261130_08"),
        ("20261128_05", "20261130_08"),
        ("20261128_06", "20261130_08"),
        ("20261129_07", "20261130_08"),
    }


def _current_schema_revision(session):
    revision = session.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalar_one_or_none()
    if not isinstance(revision, str) or not revision.strip():
        raise DataManagementError(
            "The database schema revision could not be determined."
        )
    return revision


def _privacy_policy_snapshot(preferences):
    return {
        "visual_memory_consent": bool(
            preferences["visual_memory_consent"]
        ),
        "face_blurring_enabled": bool(
            preferences["face_blurring_enabled"]
        ),
        "visual_retention_days": preferences["retention_days"],
        "qa_history_consent": bool(preferences["qa_history_consent"]),
        "qa_history_retention_days": preferences[
            "qa_history_retention_days"
        ],
        "vision_provider": preferences.get("vision_provider", "ollama"),
        "cloud_vision_consent": bool(
            preferences.get("cloud_vision_consent", False)
        ),
        "cloud_vision_consent_version": preferences.get(
            "cloud_vision_consent_version"
        ),
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def _qa_record(entry, frame_states):
    evidence = [dict(item) for item in (entry.evidence or [])]
    availability = []
    for index, item in enumerate(evidence):
        frame_id = item.get("frame_id") if isinstance(item, dict) else None
        if frame_id is None:
            state = "not_persisted"
        elif frame_states.get(frame_id) == "present":
            state = "available"
        else:
            state = "unavailable"
        availability.append(
            {"index": index, "frame_id": frame_id, "state": state}
        )
    return {
        "id": entry.id,
        "question": entry.question,
        "answer": entry.answer,
        "language": entry.language,
        "question_type": entry.question_type,
        "uncertain": entry.uncertain,
        "evidence": evidence,
        "evidence_availability": availability,
        "asked_at": _iso(entry.asked_at),
    }


def _create_backup_v2(
    *,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
):
    output = Path(tempfile.mkstemp(prefix="norya-backup-", suffix=".zip")[1])
    try:
        with visual_memory_lock:
            with session_factory() as session:
                frames = list_all_frames(session=session)
                question_answers = list(
                    session.scalars(
                        select(QuestionAnswerHistory).order_by(
                            QuestionAnswerHistory.id
                        )
                    )
                )
                preferences = get_privacy_preferences(session=session)
                schema_revision = _current_schema_revision(session)

            image_payloads = {}
            frame_states = {}
            records = []
            missing = []
            for frame in frames:
                path = _safe_image_path(image_directory, frame.filename)
                image_state = "present" if path.is_file() else "missing"
                frame_states[frame.id] = image_state
                record = {**_frame_record(frame), "image_state": image_state}
                records.append(record)
                if image_state == "missing":
                    missing.append(frame.filename)
                    continue
                payload = path.read_bytes()
                image_payloads[frame.filename] = payload

            qa_records = [
                _qa_record(entry, frame_states) for entry in question_answers
            ]
            data = {
                "frames": records,
                "question_answer_history": qa_records,
                "privacy_policy_snapshot": _privacy_policy_snapshot(
                    preferences
                ),
            }
            data_bytes = json.dumps(
                data,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            files = {
                "data.json": {
                    "sha256": sha256(data_bytes).hexdigest(),
                    "size": len(data_bytes),
                }
            }
            for filename, payload in image_payloads.items():
                files[f"images/{filename}"] = {
                    "sha256": sha256(payload).hexdigest(),
                    "size": len(payload),
                }

            manifest = {
                "format": "norya-visual-memory",
                "version": LATEST_BACKUP_FORMAT_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "database_schema_revision": schema_revision,
                "embedding_dimensions": EMBEDDING_DIMENSIONS,
                "embedding_model": EMBEDDING_MODEL_NAME,
                "counts": {
                    "frames": len(records),
                    "images": len(image_payloads),
                    "question_answers": len(qa_records),
                },
                "missing_images": missing,
                "files": files,
            }
            with zipfile.ZipFile(
                output,
                "w",
                compression=zipfile.ZIP_DEFLATED,
            ) as archive:
                archive.writestr(
                    "manifest.json",
                    json.dumps(manifest, ensure_ascii=False, indent=2),
                )
                archive.writestr("data.json", data_bytes)
                for filename, payload in image_payloads.items():
                    archive.writestr(f"images/{filename}", payload)
        return output, manifest
    except Exception:
        output.unlink(missing_ok=True)
        raise


def create_backup(
    *,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
    format_version=LATEST_BACKUP_FORMAT_VERSION,
):
    if format_version == 1:
        return _create_backup_v1(
            session_factory=session_factory,
            image_directory=image_directory,
        )
    if format_version == 2:
        return _create_backup_v2(
            session_factory=session_factory,
            image_directory=image_directory,
        )
    raise DataManagementError("The backup format is not supported.")


def _validation_report():
    return {
        "valid": False,
        "restorable": False,
        "format_version": None,
        "schema_revision": None,
        "frames": 0,
        "images": 0,
        "question_answers": 0,
        "missing_images": [],
        "privacy_snapshot_included": False,
        "errors": [],
    }


def _parse_aware_datetime(value, field_name):
    if not isinstance(value, str):
        raise DataManagementError(f"{field_name} is invalid.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise DataManagementError(f"{field_name} is invalid.") from error
    if parsed.tzinfo is None:
        raise DataManagementError(f"{field_name} must include a timezone.")
    return parsed


def _validate_preserved_evidence_datetime(value, field_name):
    """Validate legacy evidence timestamps without rewriting their value.

    Older Q&A evidence JSON may contain a valid ISO timestamp without a UTC
    offset. The archive must preserve that historical value exactly. New
    top-level frame, Q&A, and manifest timestamps remain timezone-aware.
    """
    if not isinstance(value, str):
        raise DataManagementError(f"{field_name} is invalid.")
    try:
        datetime.fromisoformat(value)
    except ValueError as error:
        raise DataManagementError(f"{field_name} is invalid.") from error


def _positive_identifier(value, field_name):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise DataManagementError(f"{field_name} is invalid.")
    return value


def _optional_number(value, field_name, *, minimum=None, maximum=None):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataManagementError(f"{field_name} is invalid.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise DataManagementError(f"{field_name} is invalid.")
    if minimum is not None and numeric < minimum:
        raise DataManagementError(f"{field_name} is invalid.")
    if maximum is not None and numeric > maximum:
        raise DataManagementError(f"{field_name} is invalid.")
    return numeric


def _validate_detection(item, identifiers):
    required = {
        "id",
        "label",
        "confidence",
        "bbox_x_min",
        "bbox_y_min",
        "bbox_x_max",
        "bbox_y_max",
        "created_at",
    }
    if not isinstance(item, dict) or set(item) != required:
        raise DataManagementError("A backup object detection is invalid.")
    identifier = _positive_identifier(item["id"], "Detection identifier")
    if identifier in identifiers:
        raise DataManagementError("The backup contains duplicate detection IDs.")
    identifiers.add(identifier)
    if not isinstance(item["label"], str) or not item["label"].strip():
        raise DataManagementError("A backup object label is invalid.")
    _optional_number(
        item["confidence"],
        "Detection confidence",
        minimum=0,
        maximum=1,
    )
    bounds = [
        _optional_number(item[name], "Detection bounding box")
        for name in (
            "bbox_x_min",
            "bbox_y_min",
            "bbox_x_max",
            "bbox_y_max",
        )
    ]
    if any(value is None for value in bounds) and not all(
        value is None for value in bounds
    ):
        raise DataManagementError("A backup detection bounding box is incomplete.")
    if bounds[0] is not None and (
        bounds[0] > bounds[2] or bounds[1] > bounds[3]
    ):
        raise DataManagementError("A backup detection bounding box is invalid.")
    _parse_aware_datetime(item["created_at"], "Detection timestamp")


def _validate_ocr(item, identifiers):
    required = {
        "id",
        "recognized_text",
        "language",
        "confidence",
        "created_at",
    }
    if not isinstance(item, dict) or set(item) != required:
        raise DataManagementError("A backup OCR record is invalid.")
    identifier = _positive_identifier(item["id"], "OCR identifier")
    if identifier in identifiers:
        raise DataManagementError("The backup contains duplicate OCR IDs.")
    identifiers.add(identifier)
    if (
        not isinstance(item["recognized_text"], str)
        or not item["recognized_text"].strip()
    ):
        raise DataManagementError("A backup OCR value is invalid.")
    if item["language"] is not None and not isinstance(item["language"], str):
        raise DataManagementError("A backup OCR language is invalid.")
    _optional_number(
        item["confidence"],
        "OCR confidence",
        minimum=0,
        maximum=1,
    )
    _parse_aware_datetime(item["created_at"], "OCR timestamp")


def _validate_embedding(item, identifiers):
    required = {
        "id",
        "embedding",
        "source_text",
        "model_name",
        "created_at",
        "updated_at",
    }
    if not isinstance(item, dict) or set(item) != required:
        raise DataManagementError("A backup embedding is invalid.")
    identifier = _positive_identifier(item["id"], "Embedding identifier")
    if identifier in identifiers:
        raise DataManagementError("The backup contains duplicate embedding IDs.")
    identifiers.add(identifier)
    vector = item["embedding"]
    if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSIONS:
        raise DataManagementError("A backup embedding has the wrong dimensions.")
    for value in vector:
        _optional_number(value, "Embedding value")
    if item["model_name"] != EMBEDDING_MODEL_NAME:
        raise DataManagementError("A backup embedding model is not supported.")
    if not isinstance(item["source_text"], str) or not item["source_text"].strip():
        raise DataManagementError("A backup embedding source is invalid.")
    _parse_aware_datetime(item["created_at"], "Embedding timestamp")
    _parse_aware_datetime(item["updated_at"], "Embedding timestamp")


def _decode_jpeg(payload, filename):
    try:
        with Image.open(BytesIO(payload)) as image:
            if image.format != "JPEG":
                raise DataManagementError(
                    f"A backup image is not a JPEG: {filename}"
                )
            image.verify()
        with Image.open(BytesIO(payload)) as image:
            image.load()
    except DataManagementError:
        raise
    except Exception as error:
        raise DataManagementError(
            f"A backup JPEG could not be decoded: {filename}"
        ) from error


def _validate_v2_frame(
    record,
    *,
    image_payloads,
    frame_ids,
    frame_filenames,
    detection_ids,
    ocr_ids,
    embedding_ids,
):
    required = {
        "id",
        "filename",
        "captured_at",
        "processing_status",
        "image_width",
        "image_height",
        "file_size",
        "checksum",
        "created_at",
        "object_detections",
        "ocr_results",
        "embedding",
        "image_state",
    }
    if not isinstance(record, dict) or set(record) != required:
        raise DataManagementError("A version 2 backup frame is invalid.")
    identifier = _positive_identifier(record["id"], "Frame identifier")
    if identifier in frame_ids:
        raise DataManagementError("The backup contains duplicate frame IDs.")
    frame_ids.add(identifier)
    filename = record["filename"]
    if (
        not isinstance(filename, str)
        or PurePosixPath(filename).name != filename
        or Path(filename).suffix.lower() not in {".jpg", ".jpeg"}
        or filename in frame_filenames
    ):
        raise DataManagementError("A backup frame filename is invalid.")
    frame_filenames.add(filename)
    _parse_aware_datetime(record["captured_at"], "Frame capture timestamp")
    _parse_aware_datetime(record["created_at"], "Frame creation timestamp")
    if record["processing_status"] not in {"pending", "ready", "missing"}:
        raise DataManagementError("A backup processing status is invalid.")
    for field_name in ("image_width", "image_height"):
        value = record[field_name]
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
        ):
            raise DataManagementError("Backup image dimensions are invalid.")
    file_size = record["file_size"]
    if file_size is not None and (
        isinstance(file_size, bool)
        or not isinstance(file_size, int)
        or file_size < 0
    ):
        raise DataManagementError("A backup frame file size is invalid.")
    checksum = record["checksum"]
    if checksum is not None and (
        not isinstance(checksum, str)
        or len(checksum) != 64
        or any(character not in "0123456789abcdef" for character in checksum)
    ):
        raise DataManagementError("A backup frame checksum is invalid.")
    image_state = record["image_state"]
    archive_name = f"images/{filename}"
    if image_state == "missing":
        if record["processing_status"] != "missing":
            raise DataManagementError(
                "A missing backup image must use missing processing status."
            )
        if archive_name in image_payloads:
            raise DataManagementError(
                "A missing backup image unexpectedly has a JPEG."
            )
    elif image_state == "present":
        payload = image_payloads.get(archive_name)
        if payload is None:
            raise DataManagementError("A required backup image is missing.")
        if record["processing_status"] == "missing":
            raise DataManagementError(
                "A present backup image cannot use missing processing status."
            )
        if record["file_size"] != len(payload):
            raise DataManagementError("A backup frame file size does not match its JPEG.")
        if record["checksum"] != sha256(payload).hexdigest():
            raise DataManagementError("A backup frame checksum does not match its JPEG.")
        _decode_jpeg(payload, filename)
    else:
        raise DataManagementError("A backup image state is invalid.")

    if not isinstance(record["object_detections"], list):
        raise DataManagementError("Backup detections are invalid.")
    for item in record["object_detections"]:
        _validate_detection(item, detection_ids)
    if not isinstance(record["ocr_results"], list):
        raise DataManagementError("Backup OCR records are invalid.")
    for item in record["ocr_results"]:
        _validate_ocr(item, ocr_ids)
    if record["embedding"] is not None:
        _validate_embedding(record["embedding"], embedding_ids)


def _validate_evidence(item):
    allowed = {"frame_id", "timestamp", "captured_at", "similarity"}
    if not isinstance(item, dict) or not set(item).issubset(allowed):
        raise DataManagementError("A backup Q&A evidence item is invalid.")
    if "frame_id" not in item:
        raise DataManagementError("A backup Q&A evidence frame reference is missing.")
    frame_id = item["frame_id"]
    if frame_id is not None:
        _positive_identifier(frame_id, "Q&A evidence frame identifier")
    if "timestamp" in item:
        _validate_preserved_evidence_datetime(
            item["timestamp"],
            "Q&A evidence timestamp",
        )
    if "captured_at" in item:
        _validate_preserved_evidence_datetime(
            item["captured_at"],
            "Q&A evidence timestamp",
        )
    if "similarity" in item:
        _optional_number(
            item["similarity"],
            "Q&A evidence similarity",
            minimum=-1,
            maximum=1,
        )
    return frame_id


def _validate_qa_record(record, identifiers, frame_states):
    required = {
        "id",
        "question",
        "answer",
        "language",
        "question_type",
        "uncertain",
        "evidence",
        "evidence_availability",
        "asked_at",
    }
    if not isinstance(record, dict) or set(record) != required:
        raise DataManagementError("A version 2 Q&A record is invalid.")
    identifier = _positive_identifier(record["id"], "Q&A identifier")
    if identifier in identifiers:
        raise DataManagementError("The backup contains duplicate Q&A IDs.")
    identifiers.add(identifier)
    if not isinstance(record["question"], str) or not record["question"].strip():
        raise DataManagementError("A backup question is invalid.")
    if not isinstance(record["answer"], str) or not record["answer"].strip():
        raise DataManagementError("A backup answer is invalid.")
    if record["language"] not in {"en", "fr", "ar"}:
        raise DataManagementError("A backup Q&A language is invalid.")
    if record["question_type"] not in {"historical", "live"}:
        raise DataManagementError("A backup question type is invalid.")
    if not isinstance(record["uncertain"], bool):
        raise DataManagementError("A backup uncertainty value is invalid.")
    _parse_aware_datetime(record["asked_at"], "Q&A timestamp")
    evidence = record["evidence"]
    availability = record["evidence_availability"]
    if not isinstance(evidence, list) or not isinstance(availability, list):
        raise DataManagementError("Backup Q&A evidence is invalid.")
    if len(evidence) != len(availability):
        raise DataManagementError("Backup Q&A evidence availability is incomplete.")
    for index, (item, state_item) in enumerate(zip(evidence, availability)):
        frame_id = _validate_evidence(item)
        if frame_id is None:
            expected_state = "not_persisted"
        elif frame_states.get(frame_id) == "present":
            expected_state = "available"
        else:
            expected_state = "unavailable"
        if state_item != {
            "index": index,
            "frame_id": frame_id,
            "state": expected_state,
        }:
            raise DataManagementError(
                "Backup Q&A evidence availability is inconsistent."
            )


def _validate_privacy_snapshot(snapshot):
    required = {
        "visual_memory_consent",
        "visual_retention_days",
        "qa_history_consent",
        "qa_history_retention_days",
        "captured_at",
    }
    optional = {
        "face_blurring_enabled",
        "vision_provider",
        "cloud_vision_consent",
        "cloud_vision_consent_version",
    }
    if (
        not isinstance(snapshot, dict)
        or not required.issubset(snapshot)
        or not set(snapshot).issubset(required | optional)
    ):
        raise DataManagementError("The backup privacy policy snapshot is invalid.")
    if not isinstance(snapshot["visual_memory_consent"], bool) or not isinstance(
        snapshot["qa_history_consent"], bool
    ):
        raise DataManagementError("The backup consent snapshot is invalid.")
    if "face_blurring_enabled" in snapshot and not isinstance(
        snapshot["face_blurring_enabled"], bool
    ):
        raise DataManagementError(
            "The backup face-blurring snapshot is invalid."
        )
    if snapshot.get("vision_provider", "ollama") not in {"ollama", "openai"}:
        raise DataManagementError(
            "The backup vision-provider snapshot is invalid."
        )
    if "cloud_vision_consent" in snapshot and not isinstance(
        snapshot["cloud_vision_consent"], bool
    ):
        raise DataManagementError(
            "The backup cloud-vision consent snapshot is invalid."
        )
    if (
        "cloud_vision_consent_version" in snapshot
        and snapshot["cloud_vision_consent_version"] is not None
        and not isinstance(snapshot["cloud_vision_consent_version"], str)
    ):
        raise DataManagementError(
            "The backup cloud-vision consent version is invalid."
        )
    for key in ("visual_retention_days", "qa_history_retention_days"):
        if snapshot[key] not in {None, 7, 30, 90}:
            raise DataManagementError("The backup retention snapshot is invalid.")
    _parse_aware_datetime(snapshot["captured_at"], "Privacy snapshot timestamp")


def _validate_backup_v2(content):
    report = _validation_report()
    if len(content) > BACKUP_MAX_ARCHIVE_BYTES:
        report["errors"].append("The backup archive is too large.")
        return report
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            members = _safe_members(archive)
            names = {member.filename for member in members}
            if "manifest.json" not in names or "data.json" not in names:
                raise DataManagementError(
                    "The backup manifest or data file is missing."
                )
            manifest = json.loads(archive.read("manifest.json"))
            data = json.loads(archive.read("data.json"))
            if (
                manifest.get("format") != "norya-visual-memory"
                or manifest.get("version") != 2
            ):
                raise DataManagementError("The backup format is not supported.")
            schema_revision = manifest.get("database_schema_revision")
            if not isinstance(schema_revision, str) or not schema_revision.strip():
                raise DataManagementError("The backup schema revision is invalid.")
            if manifest.get("embedding_dimensions") != EMBEDDING_DIMENSIONS:
                raise DataManagementError("The backup embedding dimensions are incompatible.")
            if manifest.get("embedding_model") != EMBEDDING_MODEL_NAME:
                raise DataManagementError("The backup embedding model is incompatible.")
            _parse_aware_datetime(manifest.get("created_at"), "Backup timestamp")
            manifest_files = manifest.get("files")
            if not isinstance(manifest_files, dict) or "data.json" not in manifest_files:
                raise DataManagementError("The backup file manifest is invalid.")
            if names != {"manifest.json", *manifest_files}:
                raise DataManagementError(
                    "The backup contains files not covered by the manifest."
                )
            image_payloads = {}
            for filename, expected in manifest_files.items():
                if not isinstance(expected, dict) or set(expected) != {"sha256", "size"}:
                    raise DataManagementError("The backup file manifest is invalid.")
                payload = archive.read(filename)
                if (
                    len(payload) != expected["size"]
                    or sha256(payload).hexdigest() != expected["sha256"]
                ):
                    raise DataManagementError(
                        f"Integrity validation failed for {filename}"
                    )
                if filename.startswith("images/"):
                    image_payloads[filename] = payload

            if not isinstance(data, dict):
                raise DataManagementError("The backup data is invalid.")
            required_data = {
                "frames",
                "question_answer_history",
                "privacy_policy_snapshot",
            }
            if set(data) != required_data:
                raise DataManagementError("The version 2 backup data is incomplete.")
            frames = data["frames"]
            question_answers = data["question_answer_history"]
            if not isinstance(frames, list) or not isinstance(question_answers, list):
                raise DataManagementError("The backup record collections are invalid.")

            frame_ids = set()
            frame_filenames = set()
            detection_ids = set()
            ocr_ids = set()
            embedding_ids = set()
            for record in frames:
                _validate_v2_frame(
                    record,
                    image_payloads=image_payloads,
                    frame_ids=frame_ids,
                    frame_filenames=frame_filenames,
                    detection_ids=detection_ids,
                    ocr_ids=ocr_ids,
                    embedding_ids=embedding_ids,
                )
            present_names = {
                f"images/{record['filename']}"
                for record in frames
                if record["image_state"] == "present"
            }
            if set(image_payloads) != present_names:
                raise DataManagementError("The backup contains an unreferenced JPEG.")
            frame_states = {
                record["id"]: record["image_state"] for record in frames
            }
            qa_ids = set()
            for record in question_answers:
                _validate_qa_record(record, qa_ids, frame_states)
            _validate_privacy_snapshot(data["privacy_policy_snapshot"])

            counts = manifest.get("counts")
            expected_counts = {
                "frames": len(frames),
                "images": len(image_payloads),
                "question_answers": len(question_answers),
            }
            if counts != expected_counts:
                raise DataManagementError("The backup manifest counts are inconsistent.")
            missing = [
                record["filename"]
                for record in frames
                if record["image_state"] == "missing"
            ]
            if manifest.get("missing_images") != missing:
                raise DataManagementError("The backup missing-image manifest is inconsistent.")
            report.update(
                {
                    "valid": True,
                    "restorable": True,
                    "format_version": 2,
                    "schema_revision": schema_revision,
                    "frames": len(frames),
                    "images": len(image_payloads),
                    "question_answers": len(question_answers),
                    "missing_images": missing,
                    "privacy_snapshot_included": True,
                }
            )
    except (
        DataManagementError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RuntimeError,
        UnicodeError,
        zipfile.BadZipFile,
        json.JSONDecodeError,
    ) as error:
        report["errors"].append(str(error))
    return report


def _peek_backup_version(content):
    if len(content) > BACKUP_MAX_ARCHIVE_BYTES:
        raise DataManagementError("The backup archive is too large.")
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            _safe_members(archive)
            manifest = json.loads(archive.read("manifest.json"))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        zipfile.BadZipFile,
        json.JSONDecodeError,
    ) as error:
        raise DataManagementError("The backup manifest is invalid.") from error
    version = manifest.get("version")
    if version not in SUPPORTED_BACKUP_FORMAT_VERSIONS:
        raise DataManagementError("The backup format is not supported.")
    return version


def validate_backup(content):
    try:
        version = _peek_backup_version(content)
    except DataManagementError as error:
        report = _validation_report()
        report["errors"].append(str(error))
        return report
    if version == 1:
        legacy = _validate_backup_v1(content)
        return {
            **_validation_report(),
            **legacy,
            "question_answers": 0,
            "schema_revision": None,
            "privacy_snapshot_included": False,
        }
    return _validate_backup_v2(content)


def _journal_payload_hash(payload):
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _write_restore_journal(path, payload):
    envelope = {
        "journal_version": RESTORE_JOURNAL_VERSION,
        "payload": payload,
        "payload_sha256": _journal_payload_hash(payload),
    }
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(envelope, stream, separators=(",", ":"))
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _read_restore_journal(path):
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RestoreRecoveryError("A restore journal is unreadable.") from error
    if (
        not isinstance(envelope, dict)
        or envelope.get("journal_version") != RESTORE_JOURNAL_VERSION
        or not isinstance(envelope.get("payload"), dict)
        or envelope.get("payload_sha256")
        != _journal_payload_hash(envelope["payload"])
    ):
        raise RestoreRecoveryError("A restore journal failed integrity validation.")
    payload = envelope["payload"]
    if payload.get("phase") not in RESTORE_JOURNAL_PHASES:
        raise RestoreRecoveryError("A restore journal phase is invalid.")
    return payload


def _safe_recovery_path(directory, filename):
    if not filename or Path(filename).name != filename:
        raise RestoreRecoveryError("A restore journal path is unsafe.")
    base = directory.resolve()
    candidate = (directory / filename).resolve()
    if not candidate.is_relative_to(base):
        raise RestoreRecoveryError("A restore journal path is unsafe.")
    return candidate


def _frame_from_record(record):
    frame = Frame(
        id=record["id"],
        filename=record["filename"],
        captured_at=_parse_datetime(record["captured_at"]),
        processing_status=record["processing_status"],
        image_width=record["image_width"],
        image_height=record["image_height"],
        file_size=record["file_size"],
        checksum=record["checksum"],
        created_at=_parse_datetime(record["created_at"]),
    )
    for item in record["object_detections"]:
        frame.object_detections.append(
            ObjectDetection(
                id=item["id"],
                label=item["label"],
                confidence=item["confidence"],
                bbox_x_min=item["bbox_x_min"],
                bbox_y_min=item["bbox_y_min"],
                bbox_x_max=item["bbox_x_max"],
                bbox_y_max=item["bbox_y_max"],
                created_at=_parse_datetime(item["created_at"]),
            )
        )
    for item in record["ocr_results"]:
        frame.ocr_results.append(
            OCRResult(
                id=item["id"],
                recognized_text=item["recognized_text"],
                language=item["language"],
                confidence=item["confidence"],
                created_at=_parse_datetime(item["created_at"]),
            )
        )
    item = record["embedding"]
    if item is not None:
        frame.semantic_embedding = FrameEmbedding(
            id=item["id"],
            embedding=item["embedding"],
            source_text=item["source_text"],
            model_name=item["model_name"],
            created_at=_parse_datetime(item["created_at"]),
            updated_at=_parse_datetime(item["updated_at"]),
        )
    return frame


def _set_identifier_sequences(session, tables):
    for table in tables:
        session.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 1), "
                f"(SELECT MAX(id) IS NOT NULL FROM {table}))"
            )
        )


def _restore_backup_v2(
    content,
    *,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
):
    report = _validate_backup_v2(content)
    if not report["restorable"]:
        raise DataManagementError(
            "The backup is not safe to restore: "
            + "; ".join(report["errors"] or report["missing_images"])
        )
    warnings = []
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory)
        archive_path = staging / "backup.zip"
        archive_path.write_bytes(content)
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(staging / "content")
        root = staging / "content"
        data = json.loads((root / "data.json").read_text(encoding="utf-8"))
        records = data["frames"]
        question_answers = data["question_answer_history"]
        present_records = [
            record for record in records if record["image_state"] == "present"
        ]

        with visual_memory_lock:
            image_directory.mkdir(parents=True, exist_ok=True)
            operation_id = uuid4().hex
            journal = image_directory / f".restore-journal-{operation_id}.json"
            file_items = [
                {
                    "filename": record["filename"],
                    "temporary_filename": f".{record['filename']}.{operation_id}.restore",
                    "sha256": record["checksum"],
                    "size": record["file_size"],
                }
                for record in present_records
            ]
            journal_payload = {
                "operation_id": operation_id,
                "phase": "prepared",
                "format_version": 2,
                "schema_revision": report["schema_revision"],
                "frame_ids": [record["id"] for record in records],
                "question_answer_ids": [
                    record["id"] for record in question_answers
                ],
                "files": file_items,
            }
            with session_factory() as session:
                destination_revision = _current_schema_revision(session)
                if not _backup_schema_is_compatible(
                    report["schema_revision"],
                    destination_revision,
                ):
                    raise DataManagementError(
                        "The backup schema revision is not compatible with the destination."
                    )
                frame_ids = journal_payload["frame_ids"]
                filenames = [record["filename"] for record in records]
                qa_ids = journal_payload["question_answer_ids"]
                if frame_ids and session.scalars(
                    select(Frame.id).where(Frame.id.in_(frame_ids))
                ).first() is not None:
                    raise DataManagementError(
                        "Restore stopped because a frame ID already exists."
                    )
                if filenames and session.scalars(
                    select(Frame.filename).where(Frame.filename.in_(filenames))
                ).first() is not None:
                    raise DataManagementError(
                        "Restore stopped because a filename already exists."
                    )
                if qa_ids and session.scalars(
                    select(QuestionAnswerHistory.id).where(
                        QuestionAnswerHistory.id.in_(qa_ids)
                    )
                ).first() is not None:
                    raise DataManagementError(
                        "Restore stopped because a Q&A history ID already exists."
                    )
                for item in file_items:
                    if _safe_image_path(
                        image_directory,
                        item["filename"],
                    ).exists():
                        raise DataManagementError(
                            "Restore stopped because an image file already exists."
                        )

                committed = False
                placed = []
                temporary_paths = []
                _write_restore_journal(journal, journal_payload)
                try:
                    for record in records:
                        session.add(_frame_from_record(record))
                    for record in question_answers:
                        session.add(
                            QuestionAnswerHistory(
                                id=record["id"],
                                question=record["question"],
                                answer=record["answer"],
                                language=record["language"],
                                question_type=record["question_type"],
                                uncertain=record["uncertain"],
                                evidence=record["evidence"],
                                asked_at=_parse_datetime(record["asked_at"]),
                            )
                        )
                    session.flush()
                    for item in file_items:
                        source = root / "images" / item["filename"]
                        destination = _safe_image_path(
                            image_directory,
                            item["filename"],
                        )
                        temporary = _safe_recovery_path(
                            image_directory,
                            item["temporary_filename"],
                        )
                        shutil.copyfile(source, temporary)
                        temporary_paths.append(temporary)
                        os.replace(temporary, destination)
                        placed.append(destination)
                    journal_payload["phase"] = "files_placed"
                    _write_restore_journal(journal, journal_payload)
                    _set_identifier_sequences(
                        session,
                        (
                            "frames",
                            "object_detections",
                            "ocr_results",
                            "frame_embeddings",
                            "question_answer_history",
                        ),
                    )
                    session.commit()
                    committed = True
                except Exception:
                    if not committed:
                        session.rollback()
                        cleanup_failed = False
                        for path in [*temporary_paths, *placed]:
                            try:
                                path.unlink(missing_ok=True)
                            except OSError:
                                cleanup_failed = True
                        if not cleanup_failed:
                            journal.unlink(missing_ok=True)
                    raise

                try:
                    journal_payload["phase"] = "database_committed"
                    _write_restore_journal(journal, journal_payload)
                    journal.unlink()
                except OSError as error:
                    warnings.append(
                        "Restore committed, but its recovery journal remains "
                        "for startup reconciliation."
                    )
                    logger.warning(
                        "A committed restore journal could not be finalized: %s",
                        type(error).__name__,
                    )
        return {
            "restored_frames": len(records),
            "restored_images": len(present_records),
            "restored_question_answers": len(question_answers),
            "warnings": warnings,
        }


def restore_backup(
    content,
    *,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
):
    version = _peek_backup_version(content)
    if version == 1:
        result = _restore_backup_v1(
            content,
            session_factory=session_factory,
            image_directory=image_directory,
        )
        return {**result, "restored_question_answers": 0}
    return _restore_backup_v2(
        content,
        session_factory=session_factory,
        image_directory=image_directory,
    )


def _matching_file(path, expected_size, expected_hash):
    if not path.is_file() or path.stat().st_size != expected_size:
        return False
    return sha256(path.read_bytes()).hexdigest() == expected_hash


def recover_interrupted_restores(
    *,
    session_factory=SessionLocal,
    image_directory=CAPTURED_FRAMES,
):
    image_directory.mkdir(parents=True, exist_ok=True)
    journals = sorted(image_directory.glob(".restore-journal-*.json"))
    report = {"finalized": 0, "rolled_back": 0, "ambiguous": 0}
    with visual_memory_lock:
        for journal in journals:
            try:
                payload = _read_restore_journal(journal)
                operation_id = payload.get("operation_id")
                if (
                    not isinstance(operation_id, str)
                    or len(operation_id) != 32
                    or any(
                        character not in "0123456789abcdef"
                        for character in operation_id
                    )
                    or journal.name
                    != f".restore-journal-{operation_id}.json"
                ):
                    raise RestoreRecoveryError(
                        "A restore journal operation identifier is invalid."
                    )
                frame_ids = payload.get("frame_ids")
                qa_ids = payload.get("question_answer_ids")
                files = payload.get("files")
                if (
                    not isinstance(frame_ids, list)
                    or not isinstance(qa_ids, list)
                    or not isinstance(files, list)
                ):
                    raise RestoreRecoveryError(
                        "A restore journal record list is invalid."
                    )
                frame_ids = {
                    _positive_identifier(value, "Journal frame identifier")
                    for value in frame_ids
                }
                qa_ids = {
                    _positive_identifier(value, "Journal Q&A identifier")
                    for value in qa_ids
                }
                with session_factory() as session:
                    existing_frames = set(
                        session.scalars(
                            select(Frame.id).where(Frame.id.in_(frame_ids))
                        )
                    ) if frame_ids else set()
                    existing_qa = set(
                        session.scalars(
                            select(QuestionAnswerHistory.id).where(
                                QuestionAnswerHistory.id.in_(qa_ids)
                            )
                        )
                    ) if qa_ids else set()
                database_complete = (
                    existing_frames == frame_ids and existing_qa == qa_ids
                )
                database_empty = not existing_frames and not existing_qa
                if not database_complete and not database_empty:
                    raise RestoreRecoveryError(
                        "A restore journal has a partial database state."
                    )

                file_paths = []
                temporary_paths = []
                mismatched = False
                missing = False
                for item in files:
                    if not isinstance(item, dict) or set(item) != {
                        "filename",
                        "temporary_filename",
                        "sha256",
                        "size",
                    }:
                        raise RestoreRecoveryError(
                            "A restore journal file entry is invalid."
                        )
                    if item["temporary_filename"] != (
                        f".{item['filename']}.{operation_id}.restore"
                    ):
                        raise RestoreRecoveryError(
                            "A restore journal temporary filename is invalid."
                        )
                    if (
                        isinstance(item["size"], bool)
                        or not isinstance(item["size"], int)
                        or item["size"] < 0
                        or not isinstance(item["sha256"], str)
                        or len(item["sha256"]) != 64
                        or any(
                            character not in "0123456789abcdef"
                            for character in item["sha256"]
                        )
                    ):
                        raise RestoreRecoveryError(
                            "A restore journal checksum is invalid."
                        )
                    final_path = _safe_image_path(
                        image_directory,
                        item["filename"],
                    )
                    temporary_path = _safe_recovery_path(
                        image_directory,
                        item["temporary_filename"],
                    )
                    file_paths.append((final_path, item))
                    temporary_paths.append(temporary_path)
                    if final_path.exists():
                        if not _matching_file(
                            final_path,
                            item["size"],
                            item["sha256"],
                        ):
                            mismatched = True
                    else:
                        missing = True

                if database_complete:
                    if mismatched or missing:
                        raise RestoreRecoveryError(
                            "Committed restore data has missing or mismatched files."
                        )
                    for temporary_path in temporary_paths:
                        temporary_path.unlink(missing_ok=True)
                    journal.unlink()
                    report["finalized"] += 1
                    continue

                if payload["phase"] == "database_committed" or mismatched:
                    raise RestoreRecoveryError(
                        "A restore journal state is ambiguous."
                    )
                for final_path, item in file_paths:
                    if final_path.exists() and _matching_file(
                        final_path,
                        item["size"],
                        item["sha256"],
                    ):
                        final_path.unlink()
                for temporary_path in temporary_paths:
                    temporary_path.unlink(missing_ok=True)
                journal.unlink()
                report["rolled_back"] += 1
            except (DataManagementError, OSError, ValueError, TypeError):
                report["ambiguous"] += 1
                logger.exception(
                    "Interrupted restore requires administrator review"
                )
        if report["ambiguous"]:
            raise RestoreRecoveryError(
                "Ambiguous interrupted restore state requires administrator review."
            )
    return report
