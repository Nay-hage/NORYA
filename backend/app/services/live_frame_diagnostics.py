"""Bounded, privacy-safe per-frame diagnostics for live camera sessions."""

import asyncio
import json
import logging
import os
from collections import OrderedDict
from pathlib import Path


logger = logging.getLogger(__name__)
_WRITE_COALESCE_SECONDS = 5.0

_SCHEMA = {
    "event": None,
    "session_id": None,
    "sample_sequence": None,
    "relative_timestamp_ms": None,
    "sampling": {
        "configured_interval_ms": None,
        "actual_interval_ms": None,
        "schedule_delay_ms": None,
        "event_loop_delay_ms": None,
        "decoder_delivery_gap_ms": None,
        "max_decoder_delivery_gap_ms": None,
    },
    "queues": {
        "historical": {
            "depth_before_enqueue": None,
            "capacity": None,
            "was_full": None,
            "drops_total": None,
            "replacement_policy": None,
            "signature_available": None,
        },
        "snapshot": {
            "depth_before_enqueue": None,
            "capacity": None,
            "was_full": None,
            "drops_total": None,
        },
    },
    "focus": {
        "normalized_laplacian": None,
        "structural_gradient": None,
        "structure_fraction": None,
        "focus_ratio": None,
        "classification": None,
        "accepted": None,
        "rejection_sub_reason": None,
    },
    "adaptive_enhancement": {
        "attempted": None,
        "technique": None,
        "decision": None,
        "quality_recovered": None,
        "duration_ms": None,
        "original_quality": {
            "luminance": None,
            "contrast": None,
            "sharpness": None,
            "gradient_magnitude": None,
            "noise_residual": None,
            "underexposed_fraction": None,
            "overexposed_fraction": None,
        },
        "enhanced_quality": {
            "luminance": None,
            "contrast": None,
            "sharpness": None,
            "gradient_magnitude": None,
            "noise_residual": None,
            "underexposed_fraction": None,
            "overexposed_fraction": None,
        },
    },
    "selection": {
        "perceptual_hash_distance": None,
        "perceptual_hash_threshold": None,
        "temporal_similarity_boundary": None,
        "borderline": None,
        "borderline_boundary": None,
        "outcome": None,
        "reason": None,
        "persistence_outcome": None,
    },
    "snapshot": {
        "usable": None,
        "outcome": None,
        "focus_reason": None,
        "preparation_ms": None,
    },
    "processing": {
        "duration_ms": None,
        "total_duration_ms": None,
        "status": None,
    },
}


def _sanitize_scalar(value):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value or value in {float("inf"), float("-inf")}:
            return None
        return round(value, 3)
    if isinstance(value, str):
        return value[:96]
    return None


def _sanitize_mapping(value, schema):
    if not isinstance(value, dict):
        return {}
    cleaned = {}
    for key, nested_schema in schema.items():
        if key not in value:
            continue
        if isinstance(nested_schema, dict):
            cleaned[key] = (
                None
                if value[key] is None
                else _sanitize_mapping(value[key], nested_schema)
            )
        else:
            cleaned[key] = _sanitize_scalar(value[key])
    return cleaned


def sanitize_frame_diagnostic(record):
    """Whitelist numeric/state data and discard content-bearing fields."""

    return _sanitize_mapping(record, _SCHEMA)


def _merge_nested(existing, update):
    merged = dict(existing)
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_nested(merged[key], value)
        else:
            merged[key] = value
    return merged


class LiveFrameDiagnosticStore:
    """Coalesces writes off the media path and retains only bounded records."""

    def __init__(self, path=None, max_records=2048):
        if max_records <= 0:
            raise ValueError("Frame diagnostic retention must be positive")
        self._path = Path(path) if path is not None else None
        self._max_records = int(max_records)
        self._records = OrderedDict()
        self._generation = 0
        self._persisted_generation = 0
        self._writer_task = None
        self._flush_requested = asyncio.Event()
        self._load()

    def recent(self):
        return tuple(self._records.values())

    def record(self, record):
        try:
            cleaned = sanitize_frame_diagnostic(record)
            session_id = cleaned.get("session_id")
            sequence = cleaned.get("sample_sequence")
            if not session_id or not isinstance(sequence, int):
                return False
            key = f"{session_id}:{sequence}"
            existing = self._records.pop(key, {})
            self._records[key] = _merge_nested(existing, cleaned)
            while len(self._records) > self._max_records:
                self._records.popitem(last=False)
            self._generation += 1
            self._ensure_writer()
            return True
        except Exception:
            logger.exception("Live frame diagnostic recording failed")
            return False

    def _ensure_writer(self):
        if self._path is None:
            self._persisted_generation = self._generation
            return
        if self._writer_task is not None and not self._writer_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._writer_task = loop.create_task(self._drain_writes())

    async def _drain_writes(self):
        while self._persisted_generation < self._generation:
            # Snapshot and historical workers usually complete close together.
            # Periodic batching keeps the durable file current without
            # rewriting the bounded JSON ring for every partial update.
            try:
                await asyncio.wait_for(
                    self._flush_requested.wait(),
                    timeout=_WRITE_COALESCE_SECONDS,
                )
            except TimeoutError:
                pass
            self._flush_requested.clear()
            target_generation = self._generation
            snapshot = list(self._records.values())
            try:
                await asyncio.to_thread(self._write_snapshot, snapshot)
            except Exception:
                logger.exception("Live frame diagnostics could not be persisted")
            finally:
                # A failed diagnostic write must never create a hot retry loop
                # or interrupt live processing. A later record will retry.
                self._persisted_generation = target_generation

    async def flush(self):
        self._ensure_writer()
        task = self._writer_task
        if task is not None:
            self._flush_requested.set()
            await asyncio.gather(task, return_exceptions=True)

    def _load(self):
        if self._path is None or not self._path.exists():
            return
        try:
            records = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                return
            for record in records[-self._max_records :]:
                cleaned = sanitize_frame_diagnostic(record)
                session_id = cleaned.get("session_id")
                sequence = cleaned.get("sample_sequence")
                if session_id and isinstance(sequence, int):
                    self._records[f"{session_id}:{sequence}"] = cleaned
        except (OSError, ValueError):
            logger.exception("Live frame diagnostics could not be loaded")

    def _write_snapshot(self, records):
        path = self._path
        if path is None:
            return
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(
                json.dumps(records, separators=(",", ":"), sort_keys=True),
                encoding="utf-8",
            )
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
