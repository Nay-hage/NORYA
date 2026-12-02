"""Read-only operational validation for NORYA's PostgreSQL deployment."""

import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from backend.app.core.config import BACKEND_DIR, CAPTURED_FRAMES
from backend.app.database.models import Frame
from backend.app.database.session import SessionLocal, engine


def expected_alembic_heads():
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return set(ScriptDirectory.from_config(config).get_heads())


def current_alembic_heads(connection):
    return set(
        connection.scalars(text("SELECT version_num FROM alembic_version"))
    )


def validate_database_references(connection):
    tables = (
        ("object_detections", "frame_id"),
        ("ocr_results", "frame_id"),
        ("frame_embeddings", "frame_id"),
    )
    orphan_counts = {}
    for table_name, foreign_key in tables:
        orphan_counts[table_name] = connection.scalar(
            text(
                f"SELECT COUNT(*) FROM {table_name} AS child "
                f"LEFT JOIN frames AS parent ON parent.id = child.{foreign_key} "
                "WHERE parent.id IS NULL"
            )
        )
    duplicate_filenames = connection.scalar(
        text(
            "SELECT COUNT(*) FROM ("
            "SELECT filename FROM frames GROUP BY filename HAVING COUNT(*) > 1"
            ") AS duplicates"
        )
    )
    return {
        "orphan_counts": orphan_counts,
        "duplicate_filenames": duplicate_filenames,
        "errors": [
            {"issue": "orphan_rows", "table": table, "count": count}
            for table, count in orphan_counts.items()
            if count
        ]
        + (
            [{"issue": "duplicate_filenames", "count": duplicate_filenames}]
            if duplicate_filenames
            else []
        ),
    }


def validate_frame_images(frames, image_directory=CAPTURED_FRAMES):
    image_directory = Path(image_directory)
    errors = []
    warnings = []
    status_counts = {}
    ready_files = set()

    for frame in frames:
        status_counts[frame.processing_status] = (
            status_counts.get(frame.processing_status, 0) + 1
        )
        path = image_directory / frame.filename
        exists = path.is_file()

        if frame.processing_status == "ready":
            ready_files.add(frame.filename)
            if not exists:
                errors.append({"frame_id": frame.id, "issue": "ready_image_missing"})
                continue
            size = path.stat().st_size
            if frame.file_size is None or size != frame.file_size:
                errors.append({"frame_id": frame.id, "issue": "file_size_mismatch"})
            if frame.checksum is None:
                errors.append({"frame_id": frame.id, "issue": "checksum_missing"})
            else:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != frame.checksum:
                    errors.append({"frame_id": frame.id, "issue": "checksum_mismatch"})
            if not frame.image_width or not frame.image_height:
                errors.append({"frame_id": frame.id, "issue": "dimensions_missing"})
        elif frame.processing_status == "missing" and exists:
            warnings.append(
                {"frame_id": frame.id, "issue": "missing_record_has_source_file"}
            )
        elif frame.processing_status == "pending":
            warnings.append({"frame_id": frame.id, "issue": "pending_record"})

    orphan_files = (
        sorted(
            path.name
            for path in image_directory.glob("*.jpg")
            if path.is_file() and path.name not in ready_files
        )
        if image_directory.exists()
        else []
    )
    if orphan_files:
        warnings.append(
            {"issue": "unreferenced_jpeg_files", "count": len(orphan_files)}
        )

    return {
        "frame_count": len(frames),
        "status_counts": status_counts,
        "errors": errors,
        "warnings": warnings,
    }


def validate_postgres():
    expected_heads = expected_alembic_heads()
    with engine.connect() as connection:
        connectivity = connection.scalar(text("SELECT 1")) == 1
        current_heads = current_alembic_heads(connection)
        database_integrity = validate_database_references(connection)

    session = SessionLocal()
    try:
        frames = session.scalars(select(Frame).order_by(Frame.id)).all()
        integrity = validate_frame_images(frames)
    finally:
        # Explicit rollback guarantees this operational helper never commits,
        # even if a future ORM configuration starts an implicit transaction.
        session.rollback()
        session.close()

    migration_current = current_heads == expected_heads
    result = {
        "connectivity": connectivity,
        "migration_current": migration_current,
        "expected_alembic_heads": sorted(expected_heads),
        "current_alembic_heads": sorted(current_heads),
        "image_integrity": integrity,
        "database_integrity": database_integrity,
        "read_only": True,
    }
    if (
        not connectivity
        or not migration_current
        or integrity["errors"]
        or database_integrity["errors"]
    ):
        raise RuntimeError(json.dumps(result, sort_keys=True))
    return result


if __name__ == "__main__":
    print(json.dumps(validate_postgres(), indent=2, sort_keys=True))
