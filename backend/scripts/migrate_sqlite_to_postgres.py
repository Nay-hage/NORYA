import json
import sqlite3
from datetime import datetime
from hashlib import sha256

import cv2
from sqlalchemy import func, select, text
from sqlalchemy.orm import selectinload

from backend.app.core.config import APP_TIMEZONE, BACKEND_DIR, CAPTURED_FRAMES
from backend.app.database.models import Frame, OCRResult, ObjectDetection
from backend.app.database.repository import split_object_labels
from backend.app.database.session import session_scope

SQLITE_DATABASE = BACKEND_DIR / "multimedia.db"


def image_metadata(image_path):
    if not image_path.is_file():
        return "missing", None, None, None, None

    image_bytes = image_path.read_bytes()
    image = cv2.imread(str(image_path))

    if image is None:
        return "ready", None, None, len(image_bytes), sha256(image_bytes).hexdigest()

    height, width = image.shape[:2]
    return "ready", width, height, len(image_bytes), sha256(image_bytes).hexdigest()


def captured_at(value):
    parsed = datetime.fromisoformat(value)

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=APP_TIMEZONE)

    return parsed


def read_sqlite_frames():
    connection = sqlite3.connect(f"file:{SQLITE_DATABASE}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row

    try:
        return connection.execute(
            """
            SELECT id, filename, timestamp, objects, recognized_text
            FROM frames
            ORDER BY id
            """
        ).fetchall()
    finally:
        connection.close()


def audit_files(rows):
    referenced = {row["filename"] for row in rows}
    available = {
        path.name for path in CAPTURED_FRAMES.iterdir() if path.is_file()
    }
    duplicates = []
    seen = set()

    for row in rows:
        if row["filename"] in seen:
            duplicates.append(row["filename"])
        seen.add(row["filename"])

    return {
        "missing_image_references": sorted(referenced - available),
        "orphan_image_files": sorted(available - referenced),
        "duplicate_references": sorted(set(duplicates)),
    }


def verify_existing_frame(
    frame,
    row,
    labels,
    recognized_text,
    expected_captured_at,
    status,
    width,
    height,
    file_size,
    checksum,
):
    if frame.filename != row["filename"]:
        raise RuntimeError(
            f"Frame ID {row['id']} already belongs to {frame.filename}"
        )

    existing_labels = [item.label for item in frame.object_detections]
    existing_text = [item.recognized_text for item in frame.ocr_results]
    expected_text = [recognized_text] if recognized_text else []
    existing_captured_at = frame.captured_at.astimezone(APP_TIMEZONE)
    expected_captured_at = expected_captured_at.astimezone(APP_TIMEZONE)

    if (
        existing_labels != labels
        or existing_text != expected_text
        or existing_captured_at != expected_captured_at
        or frame.processing_status != status
        or frame.image_width != width
        or frame.image_height != height
        or frame.file_size != file_size
        or frame.checksum != checksum
    ):
        raise RuntimeError(f"Frame ID {row['id']} has conflicting metadata")


def migrate():
    rows = read_sqlite_frames()
    audit = audit_files(rows)
    warnings = []
    inserted = 0
    already_present = 0

    with session_scope() as session:
        for row in rows:
            labels = split_object_labels(row["objects"])
            recognized_text = row["recognized_text"] or None
            image_path = CAPTURED_FRAMES / row["filename"]
            status, width, height, file_size, checksum = image_metadata(image_path)
            frame_captured_at = captured_at(row["timestamp"])
            existing = session.scalar(
                select(Frame)
                .options(
                    selectinload(Frame.object_detections),
                    selectinload(Frame.ocr_results),
                )
                .where(Frame.id == row["id"])
            )
            filename_owner = session.scalar(
                select(Frame).where(Frame.filename == row["filename"])
            )

            if existing:
                verify_existing_frame(
                    existing,
                    row,
                    labels,
                    recognized_text,
                    frame_captured_at,
                    status,
                    width,
                    height,
                    file_size,
                    checksum,
                )
                already_present += 1
                continue

            if filename_owner:
                raise RuntimeError(
                    f"Filename {row['filename']} already belongs to frame "
                    f"{filename_owner.id}"
                )

            frame = Frame(
                id=row["id"],
                filename=row["filename"],
                captured_at=frame_captured_at,
                processing_status=status,
                image_width=width,
                image_height=height,
                file_size=file_size,
                checksum=checksum,
            )

            for label in labels:
                frame.object_detections.append(ObjectDetection(label=label))

            if recognized_text:
                frame.ocr_results.append(
                    OCRResult(recognized_text=recognized_text)
                )

            session.add(frame)
            inserted += 1

        session.flush()
        session.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('frames', 'id'), "
                "GREATEST((SELECT COALESCE(MAX(id), 1) FROM frames), 1), true)"
            )
        )

    with session_scope() as session:
        frame_count = session.scalar(select(func.count(Frame.id)))
        detection_count = session.scalar(select(func.count(ObjectDetection.id)))
        ocr_count = session.scalar(select(func.count(OCRResult.id)))
        missing_count = session.scalar(
            select(func.count(Frame.id)).where(
                Frame.processing_status == "missing"
            )
        )

    if missing_count != len(audit["missing_image_references"]):
        warnings.append("PostgreSQL missing-image count differs from the file audit")

    return {
        "sqlite_frame_count": len(rows),
        "postgresql_frame_count": frame_count,
        "object_detection_count": detection_count,
        "ocr_result_count": ocr_count,
        "inserted_frames": inserted,
        "already_present_frames": already_present,
        **audit,
        "conversion_warnings": warnings,
    }


if __name__ == "__main__":
    print(json.dumps(migrate(), indent=2))
