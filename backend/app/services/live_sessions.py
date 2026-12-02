"""In-memory WebRTC producer sessions for one FastAPI process.

Sessions are intentionally local to this Python process. Running multiple
workers would create independent session registries and break signaling unless
the service is replaced by shared state and coordinated peer ownership.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import math
import os
import resource
import secrets
import sys
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Callable
from uuid import uuid4

from aiortc import (
    RTCConfiguration,
    RTCPeerConnection,
    RTCRtpSender,
    RTCSessionDescription,
)
from aiortc.codecs import h264 as aiortc_h264
from aiortc.codecs import vpx as aiortc_vpx
from aiortc.contrib.media import MediaRelay
from aiortc.mediastreams import MediaStreamError, MediaStreamTrack

from backend.app.core.config import (
    LIVE_CONNECTION_RECOVERY_SECONDS,
    LIVE_DIAGNOSTIC_HISTORY_SIZE,
    LIVE_FRAME_DIAGNOSTIC_HISTORY_SIZE,
    LIVE_FRAME_DIAGNOSTICS_PATH,
    LIVE_FRAME_QUEUE_SIZE,
    LIVE_HISTORICAL_PENDING_QUEUE_SIZE,
    LIVE_FRAME_SAMPLE_INTERVAL_SECONDS,
    LIVE_QUESTION_BURST_MAX_CANDIDATES,
    LIVE_QUESTION_BURST_SAMPLE_INTERVAL_SECONDS,
    LIVE_MAX_SDP_BYTES,
    LIVE_QUESTION_SNAPSHOT_MAX_AGE_SECONDS,
    LIVE_QUESTION_WAIT_SECONDS,
    LIVE_SESSION_CLEANUP_INTERVAL_SECONDS,
    LIVE_SESSION_DIAGNOSTICS_PATH,
    LIVE_SESSION_TOMBSTONE_LIMIT,
    LIVE_SESSION_TOMBSTONE_SECONDS,
    LIVE_SESSION_TTL_SECONDS,
    LIVE_RUNTIME_DIAGNOSTIC_INTERVAL_SECONDS,
    LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES,
    LIVE_ACCESSIBILITY_CONSECUTIVE_WINDOW_SECONDS,
    LIVE_TRANSPORT_DIAGNOSTICS_PATH,
    PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS,
    FRAME_PHASH_DISTANCE_THRESHOLD,
    FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE,
)
from backend.app.services.automatic_embeddings import (
    automatic_embedding_service,
)
from backend.app.services.frame_selection import frame_selector
from backend.app.services.image_quality import (
    perceptual_hash,
    perceptual_hash_distance,
)
from backend.app.services.live_frame_processing import (
    prepare_live_question_snapshot,
    process_live_video_frame,
)
from backend.app.services.live_frame_diagnostics import (
    LiveFrameDiagnosticStore,
)
from backend.app.services.proactive_observations import (
    ProactiveObservationEngine,
)
from backend.app.services.qwen_inference import qwen_inference_manager
from backend.app.services.workload_executors import (
    executor_diagnostics,
    historical_executor,
    snapshot_executor,
)


def _nonnegative_finite_metric(value):
    if value is None:
        return None
    try:
        measured = float(value)
    except (TypeError, ValueError):
        return None
    return measured if math.isfinite(measured) and measured >= 0 else None


_STOP_PROCESSING = object()
_STOP_SNAPSHOT_PREPARATION = object()
logger = logging.getLogger(__name__)
diagnostic_logger = logging.getLogger("norya.live_diagnostics")
diagnostic_logger.setLevel(logging.INFO)
VIEWER_START_BITRATE_BPS = 3_500_000
VIEWER_MAX_BITRATE_BPS = 6_000_000
PRODUCER_H264_PROFILE_LEVEL_ID = "42e028"

# H.264 level 4.0 supports 8,192 macroblocks per frame and 245,760
# macroblocks per second. A 1920x1080 frame uses 8,160 macroblocks and at
# 20 FPS uses 163,200 macroblocks per second. aiortc's default level 3.1
# declaration is limited to 3,600 macroblocks per frame, which is sufficient
# for 720p but causes Darwin WebRTC to keep a 1080p sender at zero bitrate.
PRODUCER_H264_MAX_FRAME_MACROBLOCKS = 8_192
PRODUCER_H264_MAX_MACROBLOCKS_PER_SECOND = 245_760


def _configure_viewer_encoder_defaults():
    # aiortc otherwise starts VP8 at 500 kbps and H.264 at 1 Mbps. Those
    # defaults are visibly destructive for 720p, especially during the first
    # seconds of a LAN session. REMB remains active and can reduce these
    # targets when the receiver reports congestion.
    aiortc_h264.DEFAULT_BITRATE = VIEWER_START_BITRATE_BPS
    aiortc_h264.MAX_BITRATE = VIEWER_MAX_BITRATE_BPS
    aiortc_vpx.DEFAULT_BITRATE = VIEWER_START_BITRATE_BPS
    aiortc_vpx.MAX_BITRATE = VIEWER_MAX_BITRATE_BPS


class LiveSessionError(Exception):
    pass


class LiveSessionNotFound(LiveSessionError):
    pass


class LiveSessionUnauthorized(LiveSessionError):
    pass


class LiveSessionExpired(LiveSessionError):
    pass


class LiveSessionTerminated(LiveSessionError):
    def __init__(self, reason):
        super().__init__("Live session has terminated")
        self.reason = reason


class LiveSessionProducerExists(LiveSessionError):
    pass


class InvalidLiveOffer(LiveSessionError):
    pass


class LiveQuestionInProgress(LiveSessionError):
    pass


class LiveSnapshotNotReady(LiveSessionError):
    pass


class LiveViewerNotReady(LiveSessionError):
    pass


@dataclass(frozen=True)
class LiveSessionSnapshot:
    session_id: str
    status: str
    connection_state: str
    video_track_received: bool
    frames_received: int
    frames_sampled: int
    frames_analyzed: int
    frames_accepted: int
    frames_rejected: int
    frames_dropped: int
    processing_errors: int
    accepted_frame_ids: tuple[int, ...]
    created_at: datetime
    expires_at: datetime
    last_frame_at: datetime | None
    video_width: int | None = None
    video_height: int | None = None
    received_fps: float | None = None
    inbound_bitrate_bps: int | None = None
    video_codec: str | None = None
    latest_jpeg_bytes: int | None = None
    latest_jpeg_quality: int | None = None
    latest_jpeg_encode_ms: float | None = None
    latest_processing_ms: float | None = None
    producer_media_bitrate_bps: int | None = None
    producer_available_outgoing_bitrate_bps: int | None = None
    producer_target_encoder_bitrate_bps: int | None = None
    producer_encoder_fps: float | None = None
    producer_capture_width: int | None = None
    producer_capture_height: int | None = None
    producer_capture_fps: float | None = None
    producer_frame_width: int | None = None
    producer_frame_height: int | None = None
    producer_camera_focus_mode: str | None = None
    producer_camera_exposure_mode: str | None = None
    producer_encoder_average_qp: float | None = None
    producer_encoder_average_encode_time_ms: float | None = None
    producer_nack_count: int | None = None
    producer_pli_count: int | None = None
    producer_packets_sent: int | None = None
    producer_packets_lost: int | None = None
    producer_packet_loss_percent: float | None = None
    producer_rtt_ms: float | None = None
    producer_quality_limitation_reason: str | None = None
    producer_codec: str | None = None
    producer_connection_state: str | None = None
    producer_ice_connection_state: str | None = None
    producer_local_candidate_type: str | None = None
    producer_remote_candidate_type: str | None = None
    producer_transport_protocol: str | None = None
    inbound_packets_lost: int | None = None
    inbound_jitter_ms: float | None = None
    latest_decoded_frame_bytes: int | None = None
    latest_decoded_sharpness: float | None = None
    latest_decoded_blockiness: float | None = None
    latest_decoded_luminance: float | None = None
    latest_decoded_contrast: float | None = None
    latest_decoded_noise_residual: float | None = None
    latest_jpeg_blockiness: float | None = None


@dataclass(frozen=True)
class LiveSessionCredentials:
    access_token: str
    session: LiveSessionSnapshot


@dataclass(frozen=True)
class LiveSessionAnswer:
    sdp: str
    type: str
    session: LiveSessionSnapshot


@dataclass(frozen=True)
class LiveViewerSource:
    available: bool
    session_id: str | None
    last_frame_at: datetime | None
    transport_connected: bool = False
    video_track_received: bool = False
    media_flowing: bool = False
    video_width: int | None = None
    video_height: int | None = None
    received_fps: float | None = None
    inbound_bitrate_bps: int | None = None
    video_codec: str | None = None
    latest_jpeg_bytes: int | None = None
    latest_jpeg_quality: int | None = None
    latest_jpeg_encode_ms: float | None = None
    latest_processing_ms: float | None = None
    producer_media_bitrate_bps: int | None = None
    producer_available_outgoing_bitrate_bps: int | None = None
    producer_target_encoder_bitrate_bps: int | None = None
    producer_encoder_fps: float | None = None
    producer_capture_width: int | None = None
    producer_capture_height: int | None = None
    producer_capture_fps: float | None = None
    producer_frame_width: int | None = None
    producer_frame_height: int | None = None
    producer_camera_focus_mode: str | None = None
    producer_camera_exposure_mode: str | None = None
    producer_encoder_average_qp: float | None = None
    producer_encoder_average_encode_time_ms: float | None = None
    producer_nack_count: int | None = None
    producer_pli_count: int | None = None
    producer_packets_sent: int | None = None
    producer_packets_lost: int | None = None
    producer_packet_loss_percent: float | None = None
    producer_rtt_ms: float | None = None
    producer_quality_limitation_reason: str | None = None
    producer_codec: str | None = None
    producer_connection_state: str | None = None
    producer_ice_connection_state: str | None = None
    producer_local_candidate_type: str | None = None
    producer_remote_candidate_type: str | None = None
    producer_transport_protocol: str | None = None
    inbound_packets_lost: int | None = None
    inbound_jitter_ms: float | None = None
    latest_decoded_frame_bytes: int | None = None
    latest_decoded_sharpness: float | None = None
    latest_decoded_blockiness: float | None = None
    latest_decoded_luminance: float | None = None
    latest_decoded_contrast: float | None = None
    latest_decoded_noise_residual: float | None = None
    latest_jpeg_blockiness: float | None = None
    viewer_media_bitrate_bps: int | None = None
    viewer_packet_loss_percent: float | None = None
    viewer_rtt_ms: float | None = None
    viewer_codec: str | None = None
    frames_received: int = 0
    frames_sampled: int = 0
    frames_analyzed: int = 0
    frames_accepted: int = 0
    frames_rejected: int = 0
    frames_dropped: int = 0
    processing_errors: int = 0
    latest_selection_reason: str | None = None
    latest_saved_frame_id: int | None = None
    latest_saved_at: datetime | None = None
    latest_persistence_latency_ms: float | None = None


@dataclass(frozen=True)
class LiveViewerAnswer:
    viewer_id: str
    session_id: str
    sdp: str
    type: str


@dataclass(frozen=True)
class LiveQuestionSnapshot:
    content: bytes
    captured_at: datetime
    frame_id: int | None
    sequence: int
    object_detections: tuple[dict, ...] = ()
    ocr_results: tuple[dict, ...] = ()
    quality_mode: str = "strict"


@dataclass(frozen=True)
class _QueuedFrame:
    frame: object
    captured_at: datetime
    sample_sequence: int
    diagnostic_base: dict
    perceptual_hash: object | None = None


@dataclass(frozen=True)
class _LiveSessionTombstone:
    session_id: str
    token_digest: bytes
    ended_at: datetime
    expires_at: datetime
    reason: str
    observed_by: str
    causal_initiator: str | None = None


@dataclass
class _LiveViewerState:
    viewer_id: str
    peer_connection: RTCPeerConnection
    video_track: MediaStreamTrack | None = None
    closing: bool = False
    codec: str | None = None
    media_bitrate_bps: int | None = None
    packet_loss_percent: float | None = None
    rtt_ms: float | None = None
    stats_bytes_sent: int | None = None
    stats_sampled_at: float | None = None
    recovery_task: asyncio.Task | None = None


@dataclass
class _RunningMetric:
    count: int = 0
    total: float = 0.0
    minimum: float | None = None
    maximum: float | None = None

    def observe(self, value):
        if value is None:
            return
        measured = float(value)
        self.count += 1
        self.total += measured
        self.minimum = (
            measured if self.minimum is None else min(self.minimum, measured)
        )
        self.maximum = (
            measured if self.maximum is None else max(self.maximum, measured)
        )

    def snapshot(self):
        if not self.count:
            return None
        return {
            "count": self.count,
            "minimum": round(self.minimum, 3),
            "mean": round(self.total / self.count, 3),
            "maximum": round(self.maximum, 3),
        }


@dataclass
class _LiveSessionState:
    session_id: str
    token_digest: bytes
    created_at: datetime
    expires_at: datetime
    previous_session_id: str | None = None
    status: str = "waiting"
    connection_state: str = "new"
    ice_connection_state: str = "new"
    producer_claimed: bool = False
    peer_connection: RTCPeerConnection | None = None
    video_track: MediaStreamTrack | None = None
    processing_video_track: MediaStreamTrack | None = None
    media_relay: MediaRelay | None = None
    viewers: dict[str, _LiveViewerState] = field(default_factory=dict)
    video_track_received: bool = False
    frames_received: int = 0
    frames_sampled: int = 0
    frames_accepted: int = 0
    frames_rejected: int = 0
    frames_dropped: int = 0
    frames_analyzed: int = 0
    processing_errors: int = 0
    accepted_frame_ids: list[int] = field(default_factory=list)
    last_frame_at: datetime | None = None
    last_sampled_at: float | None = None
    last_snapshot_sampled_at: float | None = None
    sample_sequence: int = 0
    last_decoded_monotonic: float | None = None
    max_decoder_delivery_gap_ms: float | None = None
    sampling_probe_max_delay_ms: float | None = None
    recent_frame_times: deque = field(default_factory=lambda: deque(maxlen=120))
    video_width: int | None = None
    video_height: int | None = None
    received_fps: float | None = None
    inbound_bitrate_bps: int | None = None
    video_codec: str | None = None
    transport_bytes_received: int | None = None
    transport_sampled_at: float | None = None
    latest_jpeg_bytes: int | None = None
    latest_jpeg_quality: int | None = None
    latest_jpeg_encode_ms: float | None = None
    latest_processing_ms: float | None = None
    producer_media_bitrate_bps: int | None = None
    producer_available_outgoing_bitrate_bps: int | None = None
    producer_target_encoder_bitrate_bps: int | None = None
    producer_encoder_fps: float | None = None
    producer_capture_width: int | None = None
    producer_capture_height: int | None = None
    producer_capture_fps: float | None = None
    producer_frame_width: int | None = None
    producer_frame_height: int | None = None
    producer_camera_focus_mode: str | None = None
    producer_camera_exposure_mode: str | None = None
    producer_encoder_average_qp: float | None = None
    producer_encoder_average_encode_time_ms: float | None = None
    producer_nack_count: int | None = None
    producer_pli_count: int | None = None
    producer_packets_sent: int | None = None
    producer_packets_lost: int | None = None
    producer_packet_loss_percent: float | None = None
    producer_rtt_ms: float | None = None
    producer_quality_limitation_reason: str | None = None
    producer_codec: str | None = None
    producer_connection_state: str | None = None
    producer_ice_connection_state: str | None = None
    producer_local_candidate_type: str | None = None
    producer_remote_candidate_type: str | None = None
    producer_transport_protocol: str | None = None
    inbound_packets_lost: int | None = None
    inbound_jitter_ms: float | None = None
    latest_decoded_frame_bytes: int | None = None
    latest_decoded_sharpness: float | None = None
    latest_decoded_blockiness: float | None = None
    latest_decoded_luminance: float | None = None
    latest_decoded_contrast: float | None = None
    latest_decoded_noise_residual: float | None = None
    latest_jpeg_blockiness: float | None = None
    latest_selection_reason: str | None = None
    latest_saved_frame_id: int | None = None
    latest_saved_at: datetime | None = None
    latest_persistence_latency_ms: float | None = None
    diagnostic_rejection_reasons: dict[str, int] = field(default_factory=dict)
    diagnostic_focus_decisions: dict[str, int] = field(default_factory=dict)
    diagnostic_adaptive_decisions: dict[str, int] = field(default_factory=dict)
    diagnostic_persistence_outcomes: dict[str, int] = field(default_factory=dict)
    diagnostic_laplacian: _RunningMetric = field(default_factory=_RunningMetric)
    diagnostic_structural_gradient: _RunningMetric = field(
        default_factory=_RunningMetric
    )
    diagnostic_processing_ms: _RunningMetric = field(
        default_factory=_RunningMetric
    )
    diagnostic_total_ms: _RunningMetric = field(default_factory=_RunningMetric)
    diagnostic_snapshot_preparation_ms: _RunningMetric = field(
        default_factory=_RunningMetric
    )
    diagnostic_question_snapshot_age_ms: _RunningMetric = field(
        default_factory=_RunningMetric
    )
    diagnostic_yolo_evidence_frames: int = 0
    diagnostic_ocr_evidence_frames: int = 0
    diagnostic_emitted: bool = False
    transport_events: deque = field(default_factory=lambda: deque(maxlen=64))
    recovery_task: asyncio.Task | None = None
    recovery_generation: int = 0
    recovery_started_at: datetime | None = None
    recovery_attempts: int = 0
    recovery_successes: int = 0
    recovery_timeouts: int = 0
    candidate_pair_sequence: int | None = None
    termination_reason: str | None = None
    termination_initiator: str | None = None
    termination_observed_by: str | None = None
    processed_sequence: int = 0
    snapshot_processed_sequence: int = 0
    snapshot_sequence: int = 0
    snapshots_sampled: int = 0
    snapshots_prepared: int = 0
    snapshots_accepted: int = 0
    snapshots_strict_accepted: int = 0
    snapshots_accessibility_accepted: int = 0
    snapshots_rejected: int = 0
    snapshots_dropped: int = 0
    snapshot_errors: int = 0
    question_acquisition_active: bool = False
    question_acquisition_candidates: int = 0
    accessibility_candidate_sequence: int | None = None
    accessibility_candidate_captured_at: datetime | None = None
    accessibility_candidate_progress: int = 0
    latest_snapshot: LiveQuestionSnapshot | None = None
    processing_condition: asyncio.Condition = field(
        default_factory=asyncio.Condition
    )
    snapshot_condition: asyncio.Condition = field(
        default_factory=asyncio.Condition
    )
    observation_condition: asyncio.Condition = field(
        default_factory=asyncio.Condition
    )
    proactive_observations: ProactiveObservationEngine | None = None
    question_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    frame_task: asyncio.Task | None = None
    processing_task: asyncio.Task | None = None
    frame_queue: asyncio.Queue | None = None
    snapshot_task: asyncio.Task | None = None
    snapshot_queue: asyncio.Queue | None = None
    sampling_probe_task: asyncio.Task | None = None
    runtime_diagnostic_task: asyncio.Task | None = None
    closing: bool = False


def _default_peer_connection():
    return RTCPeerConnection(RTCConfiguration(iceServers=[]))


class LiveSessionManager:
    def __init__(
        self,
        ttl_seconds=LIVE_SESSION_TTL_SECONDS,
        cleanup_interval_seconds=LIVE_SESSION_CLEANUP_INTERVAL_SECONDS,
        sample_interval_seconds=LIVE_FRAME_SAMPLE_INTERVAL_SECONDS,
        frame_queue_size=LIVE_FRAME_QUEUE_SIZE,
        historical_queue_size=LIVE_HISTORICAL_PENDING_QUEUE_SIZE,
        question_wait_seconds=LIVE_QUESTION_WAIT_SECONDS,
        snapshot_max_age_seconds=LIVE_QUESTION_SNAPSHOT_MAX_AGE_SECONDS,
        question_burst_interval_seconds=(
            LIVE_QUESTION_BURST_SAMPLE_INTERVAL_SECONDS
        ),
        question_burst_max_candidates=LIVE_QUESTION_BURST_MAX_CANDIDATES,
        recovery_seconds=LIVE_CONNECTION_RECOVERY_SECONDS,
        tombstone_seconds=LIVE_SESSION_TOMBSTONE_SECONDS,
        tombstone_limit=LIVE_SESSION_TOMBSTONE_LIMIT,
        runtime_diagnostic_interval_seconds=(
            LIVE_RUNTIME_DIAGNOSTIC_INTERVAL_SECONDS
        ),
        clock: Callable[[], datetime] | None = None,
        peer_connection_factory=None,
        viewer_peer_connection_factory=None,
        relay_factory=None,
        frame_processor=None,
        snapshot_preparer=None,
        embedding_service=None,
        diagnostic_path=None,
        transport_diagnostic_path=None,
        frame_diagnostic_path=None,
        frame_diagnostic_store=None,
        snapshot_work_executor=None,
        historical_work_executor=None,
    ):
        if ttl_seconds <= 0 or cleanup_interval_seconds <= 0:
            raise ValueError("Live session timing values must be positive")
        if sample_interval_seconds < 0:
            raise ValueError("Live frame sample interval cannot be negative")
        if frame_queue_size <= 0:
            raise ValueError("Live frame queue size must be positive")
        if historical_queue_size < 2:
            raise ValueError("Historical pending queue size must be at least two")
        if question_wait_seconds <= 0 or snapshot_max_age_seconds <= 0:
            raise ValueError("Live question timing values must be positive")
        if (
            question_burst_interval_seconds <= 0
            or question_burst_max_candidates <= 0
        ):
            raise ValueError("Live question acquisition limits must be positive")
        if recovery_seconds <= 0:
            raise ValueError("Live connection recovery window must be positive")
        if tombstone_seconds <= 0 or tombstone_limit <= 0:
            raise ValueError("Live session tombstone limits must be positive")
        if runtime_diagnostic_interval_seconds <= 0:
            raise ValueError("Runtime diagnostic interval must be positive")

        self._ttl = timedelta(seconds=ttl_seconds)
        self._cleanup_interval = cleanup_interval_seconds
        self._sample_interval = sample_interval_seconds
        self._frame_queue_size = frame_queue_size
        self._historical_queue_size = historical_queue_size
        self._question_wait_seconds = question_wait_seconds
        self._snapshot_max_age_seconds = snapshot_max_age_seconds
        self._question_burst_interval = float(
            question_burst_interval_seconds
        )
        self._question_burst_max_candidates = int(
            question_burst_max_candidates
        )
        self._recovery_seconds = float(recovery_seconds)
        self._tombstone_ttl = timedelta(seconds=float(tombstone_seconds))
        self._tombstone_limit = int(tombstone_limit)
        self._runtime_diagnostic_interval = float(
            runtime_diagnostic_interval_seconds
        )
        self._clock = clock or (lambda: datetime.now(UTC))
        self._peer_connection_factory = (
            peer_connection_factory or _default_peer_connection
        )
        self._viewer_peer_connection_factory = (
            viewer_peer_connection_factory or _default_peer_connection
        )
        self._relay_factory = relay_factory or MediaRelay
        self._frame_processor = frame_processor or process_live_video_frame
        self._frame_processor_uses_session = frame_processor is None
        self._snapshot_preparer = (
            snapshot_preparer
            if snapshot_preparer is not None
            else (
                prepare_live_question_snapshot
                if frame_processor is None
                else None
            )
        )
        self._embedding_service = (
            embedding_service or automatic_embedding_service
        )
        self._snapshot_executor = snapshot_work_executor or snapshot_executor
        self._historical_executor = (
            historical_work_executor or historical_executor
        )
        self._processing_lock = asyncio.Lock()
        self._sessions: dict[str, _LiveSessionState] = {}
        self._tombstones: OrderedDict[str, _LiveSessionTombstone] = OrderedDict()
        self._recent_diagnostics = deque(
            maxlen=LIVE_DIAGNOSTIC_HISTORY_SIZE
        )
        self._diagnostic_path = (
            Path(diagnostic_path) if diagnostic_path is not None else None
        )
        self._transport_diagnostic_path = (
            Path(transport_diagnostic_path)
            if transport_diagnostic_path is not None
            else None
        )
        self._transport_diagnostics = deque(
            maxlen=LIVE_DIAGNOSTIC_HISTORY_SIZE * 8
        )
        self._frame_diagnostics = frame_diagnostic_store or (
            LiveFrameDiagnosticStore(
                path=frame_diagnostic_path,
                max_records=LIVE_FRAME_DIAGNOSTIC_HISTORY_SIZE,
            )
        )
        self._load_recent_diagnostics()
        self._load_transport_diagnostics()
        self._lock = asyncio.Lock()

    def recent_diagnostics(self):
        """Return bounded, content-free summaries for terminated sessions."""

        return tuple(self._recent_diagnostics)

    def recent_transport_diagnostics(self):
        """Return bounded transport events without SDP, credentials, or IPs."""

        return tuple(self._transport_diagnostics)

    def recent_frame_diagnostics(self):
        """Return bounded, content-free per-frame diagnostic records."""

        return self._frame_diagnostics.recent()

    def _load_recent_diagnostics(self):
        path = self._diagnostic_path
        if path is None or not path.exists():
            return
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(records, list):
                for record in records[-LIVE_DIAGNOSTIC_HISTORY_SIZE:]:
                    if isinstance(record, dict):
                        self._recent_diagnostics.append(record)
        except (OSError, ValueError):
            logger.exception("Live session diagnostics could not be loaded")

    def _persist_recent_diagnostics(self):
        path = self._diagnostic_path
        if path is None:
            return
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(
                json.dumps(
                    list(self._recent_diagnostics),
                    separators=(",", ":"),
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            logger.exception("Live session diagnostics could not be persisted")

    def _load_transport_diagnostics(self):
        path = self._transport_diagnostic_path
        if path is None or not path.exists():
            return
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(records, list):
                for record in records[-self._transport_diagnostics.maxlen :]:
                    if isinstance(record, dict):
                        self._transport_diagnostics.append(record)
        except (OSError, ValueError):
            logger.exception("Live transport diagnostics could not be loaded")

    def _persist_transport_diagnostics(self):
        path = self._transport_diagnostic_path
        if path is None:
            return
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(
                json.dumps(
                    list(self._transport_diagnostics),
                    separators=(",", ":"),
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            logger.exception("Live transport diagnostics could not be persisted")

    def _record_transport_event(self, state, event, **details):
        record = {
            "event": event,
            "session_id": state.session_id,
            "timestamp": self._clock().isoformat(),
            "connection_state": state.connection_state,
            "ice_connection_state": state.ice_connection_state,
            "received_fps": (
                round(state.received_fps, 3)
                if state.received_fps is not None
                else None
            ),
            "producer_packet_loss_percent": (
                round(state.producer_packet_loss_percent, 4)
                if state.producer_packet_loss_percent is not None
                else None
            ),
            "producer_rtt_ms": (
                round(state.producer_rtt_ms, 3)
                if state.producer_rtt_ms is not None
                else None
            ),
            **{
                key: value
                for key, value in details.items()
                if value is not None
            },
        }
        state.transport_events.append(record)
        self._transport_diagnostics.append(record)
        self._persist_transport_diagnostics()
        diagnostic_logger.info(
            "%s",
            json.dumps(record, separators=(",", ":"), sort_keys=True),
        )

    def _record_standalone_transport_event(self, session_id, event, **details):
        record = {
            "event": event,
            "session_id": session_id,
            "timestamp": self._clock().isoformat(),
            **{
                key: value
                for key, value in details.items()
                if value is not None
            },
        }
        self._transport_diagnostics.append(record)
        self._persist_transport_diagnostics()
        diagnostic_logger.info(
            "%s",
            json.dumps(record, separators=(",", ":"), sort_keys=True),
        )

    def _prune_tombstones_locked(self, now):
        expired = [
            session_id
            for session_id, tombstone in self._tombstones.items()
            if now >= tombstone.expires_at
        ]
        for session_id in expired:
            self._tombstones.pop(session_id, None)
        while len(self._tombstones) > self._tombstone_limit:
            self._tombstones.popitem(last=False)

    def _remember_tombstone_locked(self, state, *, observed_by):
        now = self._clock()
        self._prune_tombstones_locked(now)
        tombstone = _LiveSessionTombstone(
            session_id=state.session_id,
            token_digest=state.token_digest,
            ended_at=now,
            expires_at=now + self._tombstone_ttl,
            reason=state.termination_reason or "terminated",
            observed_by=observed_by,
            causal_initiator=state.termination_initiator,
        )
        self._tombstones[state.session_id] = tombstone
        self._tombstones.move_to_end(state.session_id)
        self._prune_tombstones_locked(now)
        return tombstone

    async def record_question_receipt(self, session_id):
        async with self._lock:
            state = self._sessions.get(session_id)
            tombstone = self._tombstones.get(session_id)
        if state is not None:
            self._record_transport_event(
                state,
                "question_received",
                observed_by="backend",
                session_lifecycle="active",
            )
        else:
            self._record_standalone_transport_event(
                session_id,
                "question_received",
                observed_by="backend",
                session_lifecycle=(
                    "terminated" if tombstone is not None else "unknown"
                ),
                termination_reason=(
                    tombstone.reason if tombstone is not None else None
                ),
            )

    async def record_question_event(
        self,
        session_id,
        access_token,
        event,
        **details,
    ):
        try:
            state = await self._authorize(session_id, access_token)
        except LiveSessionTerminated as error:
            self._record_standalone_transport_event(
                session_id,
                event,
                observed_by="backend",
                session_lifecycle="terminated",
                termination_reason=error.reason,
                **details,
            )
            return False
        self._record_transport_event(
            state,
            event,
            observed_by="backend",
            session_lifecycle="active",
            **details,
        )
        return True

    def _resource_snapshot(self):
        usage = resource.getrusage(resource.RUSAGE_SELF)
        max_rss = float(usage.ru_maxrss)
        # macOS reports bytes; Linux reports KiB.
        if sys.platform != "darwin":
            max_rss *= 1024.0
        return {
            "process_user_cpu_seconds": round(float(usage.ru_utime), 3),
            "process_system_cpu_seconds": round(float(usage.ru_stime), 3),
            "process_max_rss_bytes": int(max_rss),
        }

    async def create_session(self, *, previous_session_id=None):
        access_token = secrets.token_urlsafe(32)
        now = self._clock()

        async with self._lock:
            self._prune_tombstones_locked(now)
            previous = (
                self._tombstones.get(str(previous_session_id))
                if previous_session_id is not None
                else None
            )
            session_id = str(uuid4())
            while session_id in self._sessions:
                session_id = str(uuid4())

            state = _LiveSessionState(
                session_id=session_id,
                token_digest=self._digest_token(access_token),
                created_at=now,
                expires_at=now + self._ttl,
                previous_session_id=(
                    previous.session_id if previous is not None else None
                ),
                proactive_observations=ProactiveObservationEngine(
                    clock=self._clock
                ),
            )
            self._sessions[session_id] = state

        if previous is not None:
            self._record_standalone_transport_event(
                previous.session_id,
                "terminal_reconnection_correlated",
                observed_by="backend",
                old_session_id=previous.session_id,
                new_session_id=session_id,
                prior_termination_reason=previous.reason,
            )
            self._record_transport_event(
                state,
                "terminal_reconnection_session_created",
                observed_by="backend",
                old_session_id=previous.session_id,
                new_session_id=session_id,
            )

        return LiveSessionCredentials(
            access_token=access_token,
            session=self._snapshot(state),
        )

    async def get_status(self, session_id, access_token):
        state = await self._authorize(session_id, access_token)
        await self._refresh_transport_metrics(state)
        return self._snapshot(state)

    async def record_producer_telemetry(
        self,
        session_id,
        access_token,
        telemetry,
    ):
        try:
            state = await self._authorize(session_id, access_token)
        except LiveSessionTerminated as error:
            self._record_standalone_transport_event(
                session_id,
                "late_producer_telemetry",
                observed_by="backend",
                reported_by="mobile",
                termination_reason=error.reason,
                producer_connection_state=telemetry.get("connection_state"),
                producer_ice_connection_state=telemetry.get(
                    "ice_connection_state"
                ),
                recovery_event=telemetry.get("recovery_event"),
                correlated_session_id=telemetry.get(
                    "correlated_session_id"
                ),
            )
            raise
        state.producer_media_bitrate_bps = telemetry.get(
            "media_bitrate_bps"
        )
        state.producer_available_outgoing_bitrate_bps = telemetry.get(
            "available_outgoing_bitrate_bps"
        )
        state.producer_target_encoder_bitrate_bps = telemetry.get(
            "target_encoder_bitrate_bps"
        )
        state.producer_encoder_fps = telemetry.get("encoder_fps")
        state.producer_capture_width = telemetry.get("capture_width")
        state.producer_capture_height = telemetry.get("capture_height")
        state.producer_capture_fps = telemetry.get("capture_fps")
        state.producer_frame_width = telemetry.get("frame_width")
        state.producer_frame_height = telemetry.get("frame_height")
        state.producer_camera_focus_mode = telemetry.get(
            "camera_focus_mode"
        )
        state.producer_camera_exposure_mode = telemetry.get(
            "camera_exposure_mode"
        )
        state.producer_encoder_average_qp = telemetry.get(
            "encoder_average_qp"
        )
        state.producer_encoder_average_encode_time_ms = telemetry.get(
            "encoder_average_encode_time_ms"
        )
        state.producer_nack_count = telemetry.get("nack_count")
        state.producer_pli_count = telemetry.get("pli_count")
        state.producer_packets_sent = telemetry.get("packets_sent")
        state.producer_packets_lost = telemetry.get("packets_lost")
        fraction_lost = telemetry.get("fraction_lost")
        state.producer_packet_loss_percent = (
            float(fraction_lost) * 100.0
            if fraction_lost is not None
            else None
        )
        state.producer_rtt_ms = telemetry.get("round_trip_time_ms")
        state.producer_quality_limitation_reason = telemetry.get(
            "quality_limitation_reason"
        )
        state.producer_codec = telemetry.get("codec")
        recovery_event = telemetry.get("recovery_event")
        if recovery_event:
            self._record_transport_event(
                state,
                recovery_event,
                observed_by="backend",
                reported_by="mobile",
                correlated_session_id=telemetry.get(
                    "correlated_session_id"
                ),
            )
        producer_connection_state = telemetry.get("connection_state")
        if (
            producer_connection_state
            and producer_connection_state != state.producer_connection_state
        ):
            state.producer_connection_state = producer_connection_state
            self._record_transport_event(
                state,
                "producer_connection_state",
                producer_connection_state=producer_connection_state,
                observed_by="backend",
                reported_by="mobile",
            )
        producer_ice_state = telemetry.get("ice_connection_state")
        if (
            producer_ice_state
            and producer_ice_state != state.producer_ice_connection_state
        ):
            state.producer_ice_connection_state = producer_ice_state
            self._record_transport_event(
                state,
                "producer_ice_connection_state",
                producer_ice_connection_state=producer_ice_state,
                observed_by="backend",
                reported_by="mobile",
            )
        candidate_pair_sequence = telemetry.get("candidate_pair_sequence")
        if (
            candidate_pair_sequence is not None
            and candidate_pair_sequence != state.candidate_pair_sequence
        ):
            state.candidate_pair_sequence = candidate_pair_sequence
            state.producer_local_candidate_type = telemetry.get(
                "local_candidate_type"
            )
            state.producer_remote_candidate_type = telemetry.get(
                "remote_candidate_type"
            )
            state.producer_transport_protocol = telemetry.get(
                "transport_protocol"
            )
            self._record_transport_event(
                state,
                "candidate_pair_changed",
                candidate_pair_sequence=candidate_pair_sequence,
                local_candidate_type=state.producer_local_candidate_type,
                remote_candidate_type=state.producer_remote_candidate_type,
                transport_protocol=state.producer_transport_protocol,
                observed_by="backend",
                reported_by="mobile",
            )
        logger.info(
            "%s",
            json.dumps(
                {
                    "event": "live_producer_quality",
                    "session_id": state.session_id,
                    **{
                        key: value
                        for key, value in telemetry.items()
                        if value is not None
                    },
                },
                separators=(",", ":"),
                sort_keys=True,
            ),
        )
        return self._snapshot(state)

    async def configure_proactive_observations(
        self,
        session_id,
        access_token,
        enabled,
    ):
        state = await self._authorize(session_id, access_token)
        observation_state = state.proactive_observations.configure(enabled)
        async with state.observation_condition:
            state.observation_condition.notify_all()
        return observation_state

    async def wait_for_proactive_observation(
        self,
        session_id,
        access_token,
        *,
        after_sequence=0,
        wait_seconds=0.0,
    ):
        state = await self._authorize(session_id, access_token)
        wait_seconds = min(
            max(float(wait_seconds), 0.0),
            PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS,
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait_seconds

        async with state.observation_condition:
            while True:
                if state.closing:
                    raise LiveSessionNotFound("Live session was terminated")
                event = state.proactive_observations.latest_event(
                    after_sequence
                )
                if event is not None:
                    return state.proactive_observations.state(), event
                observation_state = state.proactive_observations.state()
                if not observation_state.enabled:
                    return observation_state, None
                remaining = deadline - loop.time()
                if remaining <= 0:
                    return observation_state, None
                try:
                    await asyncio.wait_for(
                        state.observation_condition.wait(),
                        timeout=remaining,
                    )
                except TimeoutError:
                    return state.proactive_observations.state(), None

    async def get_viewer_source(self):
        now = self._clock()
        async with self._lock:
            candidates = [
                state
                for state in self._sessions.values()
                if not state.closing
                and now < state.expires_at
                and state.connection_state == "connected"
                and state.video_track_received
                and state.media_relay is not None
            ]

        if not candidates:
            return LiveViewerSource(
                available=False,
                session_id=None,
                last_frame_at=None,
            )

        state = max(
            candidates,
            key=lambda candidate: (
                candidate.last_frame_at or candidate.created_at,
                candidate.created_at,
            ),
        )
        await self._refresh_transport_metrics(state)
        available = self._is_recent(state.last_frame_at, now)
        active_viewer = next(
            (
                viewer
                for viewer in state.viewers.values()
                if not viewer.closing
            ),
            None,
        )
        if active_viewer is not None:
            await self._refresh_viewer_metrics(active_viewer)
        return LiveViewerSource(
            available=available,
            session_id=state.session_id,
            last_frame_at=state.last_frame_at,
            transport_connected=state.connection_state == "connected",
            video_track_received=state.video_track_received,
            media_flowing=(
                available
                or (state.inbound_bitrate_bps or 0) > 0
                or (state.producer_media_bitrate_bps or 0) > 0
            ),
            video_width=state.video_width,
            video_height=state.video_height,
            received_fps=state.received_fps,
            inbound_bitrate_bps=state.inbound_bitrate_bps,
            video_codec=state.video_codec,
            latest_jpeg_bytes=state.latest_jpeg_bytes,
            latest_jpeg_quality=state.latest_jpeg_quality,
            latest_jpeg_encode_ms=state.latest_jpeg_encode_ms,
            latest_processing_ms=state.latest_processing_ms,
            producer_media_bitrate_bps=state.producer_media_bitrate_bps,
            producer_available_outgoing_bitrate_bps=(
                state.producer_available_outgoing_bitrate_bps
            ),
            producer_target_encoder_bitrate_bps=(
                state.producer_target_encoder_bitrate_bps
            ),
            producer_encoder_fps=state.producer_encoder_fps,
            producer_capture_width=state.producer_capture_width,
            producer_capture_height=state.producer_capture_height,
            producer_capture_fps=state.producer_capture_fps,
            producer_frame_width=state.producer_frame_width,
            producer_frame_height=state.producer_frame_height,
            producer_camera_focus_mode=state.producer_camera_focus_mode,
            producer_camera_exposure_mode=(
                state.producer_camera_exposure_mode
            ),
            producer_encoder_average_qp=(
                state.producer_encoder_average_qp
            ),
            producer_encoder_average_encode_time_ms=(
                state.producer_encoder_average_encode_time_ms
            ),
            producer_nack_count=state.producer_nack_count,
            producer_pli_count=state.producer_pli_count,
            producer_packets_sent=state.producer_packets_sent,
            producer_packets_lost=state.producer_packets_lost,
            producer_packet_loss_percent=(
                state.producer_packet_loss_percent
            ),
            producer_rtt_ms=state.producer_rtt_ms,
            producer_quality_limitation_reason=(
                state.producer_quality_limitation_reason
            ),
            producer_codec=state.producer_codec,
            inbound_packets_lost=state.inbound_packets_lost,
            inbound_jitter_ms=state.inbound_jitter_ms,
            latest_decoded_frame_bytes=state.latest_decoded_frame_bytes,
            latest_decoded_sharpness=state.latest_decoded_sharpness,
            latest_decoded_blockiness=state.latest_decoded_blockiness,
            latest_decoded_luminance=state.latest_decoded_luminance,
            latest_decoded_contrast=state.latest_decoded_contrast,
            latest_decoded_noise_residual=(
                state.latest_decoded_noise_residual
            ),
            latest_jpeg_blockiness=state.latest_jpeg_blockiness,
            viewer_media_bitrate_bps=(
                active_viewer.media_bitrate_bps
                if active_viewer is not None
                else None
            ),
            viewer_packet_loss_percent=(
                active_viewer.packet_loss_percent
                if active_viewer is not None
                else None
            ),
            viewer_rtt_ms=(
                _nonnegative_finite_metric(active_viewer.rtt_ms)
                if active_viewer is not None
                else None
            ),
            viewer_codec=(
                active_viewer.codec if active_viewer is not None else None
            ),
            frames_received=state.frames_received,
            frames_sampled=state.frames_sampled,
            frames_analyzed=state.frames_analyzed,
            frames_accepted=state.frames_accepted,
            frames_rejected=state.frames_rejected,
            frames_dropped=state.frames_dropped,
            processing_errors=state.processing_errors,
            latest_selection_reason=state.latest_selection_reason,
            latest_saved_frame_id=state.latest_saved_frame_id,
            latest_saved_at=state.latest_saved_at,
            latest_persistence_latency_ms=(
                state.latest_persistence_latency_ms
            ),
        )

    async def create_viewer(self, session_id, sdp):
        self._validate_offer(sdp)

        async with self._lock:
            state = self._sessions.get(session_id)
            if state is None:
                raise LiveSessionNotFound("Live session was not found")
            if (
                state.closing
                or self._clock() >= state.expires_at
                or state.connection_state != "connected"
                or state.video_track is None
                or state.media_relay is None
                or not self._is_recent(state.last_frame_at, self._clock())
            ):
                raise LiveViewerNotReady("The live camera is not ready")

            viewer_id = str(uuid4())
            peer_connection = self._viewer_peer_connection_factory()
            viewer = _LiveViewerState(
                viewer_id=viewer_id,
                peer_connection=peer_connection,
            )
            state.viewers[viewer_id] = viewer

        self._register_viewer_handlers(state, viewer)

        try:
            if state.closing or state.media_relay is None:
                raise LiveViewerNotReady("The live camera disconnected")

            # Create and configure the sending transceiver before applying the
            # remote offer. aiortc fixes the common-codec order while setting
            # the remote description; changing preferences afterwards leaves
            # a browser's VP8-first offer unchanged.
            viewer.video_track = state.media_relay.subscribe(
                state.video_track,
                buffered=False,
            )
            _configure_viewer_encoder_defaults()
            sender = peer_connection.addTrack(viewer.video_track)
            self._prefer_h264_for_sender(peer_connection, sender)
            await peer_connection.setRemoteDescription(
                RTCSessionDescription(sdp=sdp, type="offer")
            )
            if state.closing or state.media_relay is None:
                raise LiveViewerNotReady("The live camera disconnected")
            answer = await peer_connection.createAnswer()
            await peer_connection.setLocalDescription(answer)

            if peer_connection.iceGatheringState != "complete":
                raise InvalidLiveOffer("ICE gathering did not complete")

            viewer.codec = self._video_codec_from_sdp(
                peer_connection.localDescription.sdp
            )

            return LiveViewerAnswer(
                viewer_id=viewer_id,
                session_id=session_id,
                sdp=peer_connection.localDescription.sdp,
                type=peer_connection.localDescription.type,
            )
        except (InvalidLiveOffer, LiveViewerNotReady):
            await self.remove_viewer(session_id, viewer_id)
            raise
        except Exception as error:
            await self.remove_viewer(session_id, viewer_id)
            raise InvalidLiveOffer("The SDP offer is invalid") from error

    async def remove_viewer(self, session_id, viewer_id):
        async with self._lock:
            state = self._sessions.get(session_id)
            viewer = (
                state.viewers.pop(viewer_id, None)
                if state is not None
                else None
            )

        if viewer is None:
            return False

        await self._close_viewer(viewer)
        return True

    @asynccontextmanager
    async def question_snapshot(self, session_id, access_token):
        state = await self._authorize(session_id, access_token)

        if state.question_lock.locked():
            raise LiveQuestionInProgress(
                "A live question is already running for this session"
            )

        await state.question_lock.acquire()
        try:
            snapshot = await self._wait_for_question_snapshot(state)
            yield snapshot
        finally:
            state.question_lock.release()

    async def confirm_active(self, session_id, access_token):
        state = await self._authorize(session_id, access_token)
        if state.closing or state.connection_state != "connected":
            raise LiveSnapshotNotReady("The live camera is not connected")

    async def _wait_for_question_snapshot(self, state):
        asked_at = self._clock()
        loop = asyncio.get_running_loop()
        wait_started = loop.time()
        self._record_transport_event(
            state,
            "question_snapshot_wait_started",
            observed_by="backend",
            wait_window_ms=round(self._question_wait_seconds * 1000.0),
            maximum_snapshot_age_ms=round(
                self._snapshot_max_age_seconds * 1000.0
            ),
        )
        if (
            state.closing
            or state.connection_state != "connected"
            or not self._is_recent(state.last_frame_at, asked_at)
        ):
            self._record_transport_event(
                state,
                "question_snapshot_wait_exhausted",
                observed_by="backend",
                wait_duration_ms=round(
                    (loop.time() - wait_started) * 1000.0,
                    3,
                ),
                reason="no_recent_transport_frame",
                candidates_inspected=0,
            )
            raise LiveSnapshotNotReady(
                "A recent live camera frame is not available"
            )

        uses_snapshot_worker = self._snapshot_preparer is not None
        baseline_sequence = (
            state.snapshot_processed_sequence
            if uses_snapshot_worker
            else state.processed_sequence
        )
        snapshot_condition = (
            state.snapshot_condition
            if uses_snapshot_worker
            else state.processing_condition
        )
        fallback = state.latest_snapshot
        if fallback is not None and not self._is_recent(
            fallback.captured_at, asked_at
        ):
            fallback = None

        deadline = loop.time() + self._question_wait_seconds
        acquisition_started = self._start_question_acquisition(state)
        stop_reason = "cancelled"

        try:
            while True:
                if state.closing or state.connection_state != "connected":
                    stop_reason = "session_ended"
                    raise LiveSnapshotNotReady(
                        "The live camera disconnected"
                    )

                processed_sequence = (
                    state.snapshot_processed_sequence
                    if uses_snapshot_worker
                    else state.processed_sequence
                )
                if processed_sequence > baseline_sequence:
                    baseline_sequence = processed_sequence
                    snapshot = state.latest_snapshot
                    if (
                        snapshot is not None
                        and snapshot.captured_at >= asked_at
                        and self._is_recent(
                            snapshot.captured_at,
                            self._clock(),
                        )
                    ):
                        stop_reason = "snapshot_selected"
                        return self._select_question_snapshot(
                            state,
                            snapshot,
                            asked_at=asked_at,
                            selected_at=self._clock(),
                            selection_source="post_question",
                        )

                remaining = deadline - loop.time()
                if remaining <= 0:
                    break

                async with snapshot_condition:
                    processed_sequence = (
                        state.snapshot_processed_sequence
                        if uses_snapshot_worker
                        else state.processed_sequence
                    )
                    if processed_sequence <= baseline_sequence:
                        try:
                            await asyncio.wait_for(
                                snapshot_condition.wait(),
                                timeout=remaining,
                            )
                        except TimeoutError:
                            break

            now = self._clock()
            for candidate in (state.latest_snapshot, fallback):
                if candidate is not None and self._is_recent(
                    candidate.captured_at,
                    now,
                ):
                    stop_reason = "fallback_selected"
                    return self._select_question_snapshot(
                        state,
                        candidate,
                        asked_at=asked_at,
                        selected_at=now,
                        selection_source="recent_fallback",
                    )

            stop_reason = "wait_exhausted"
            self._record_transport_event(
                state,
                "question_snapshot_wait_exhausted",
                observed_by="backend",
                wait_duration_ms=round(
                    (loop.time() - wait_started) * 1000.0,
                    3,
                ),
                reason="no_qualified_snapshot",
                candidates_inspected=(
                    state.question_acquisition_candidates
                    if acquisition_started
                    else 0
                ),
            )
            raise LiveSnapshotNotReady(
                "A recent clear camera frame is not ready"
            )
        finally:
            if acquisition_started:
                self._stop_question_acquisition(state, reason=stop_reason)

    def _start_question_acquisition(self, state):
        if (
            state.closing
            or state.snapshot_queue is None
            or state.question_acquisition_active
        ):
            return False
        state.question_acquisition_active = True
        state.question_acquisition_candidates = 0
        self._record_transport_event(
            state,
            "question_triggered_acquisition_started",
            observed_by="backend",
            maximum_candidates=self._question_burst_max_candidates,
            sampling_interval_ms=round(
                self._question_burst_interval * 1000.0,
                3,
            ),
        )
        return True

    def _stop_question_acquisition(self, state, *, reason):
        if not state.question_acquisition_active:
            return False
        state.question_acquisition_active = False
        self._record_transport_event(
            state,
            "question_triggered_acquisition_stopped",
            observed_by="backend",
            reason=reason,
            candidates_inspected=state.question_acquisition_candidates,
        )
        return True

    def _select_question_snapshot(
        self,
        state,
        snapshot,
        *,
        asked_at,
        selected_at,
        selection_source,
    ):
        age_at_question_ms = max(
            0.0,
            (asked_at - snapshot.captured_at).total_seconds() * 1000.0,
        )
        age_at_selection_ms = max(
            0.0,
            (selected_at - snapshot.captured_at).total_seconds() * 1000.0,
        )
        state.diagnostic_question_snapshot_age_ms.observe(
            age_at_question_ms
        )
        self._record_transport_event(
            state,
            "question_snapshot_selected",
            observed_by="backend",
            snapshot_sequence=snapshot.sequence,
            snapshot_age_ms=round(age_at_selection_ms, 3),
            snapshot_age_at_question_ms=round(age_at_question_ms, 3),
            acceptance_mode=snapshot.quality_mode,
            selection_source=selection_source,
        )
        return snapshot

    def _is_recent(self, timestamp, now):
        if timestamp is None:
            return False
        age = (now - timestamp).total_seconds()
        return 0 <= age <= self._snapshot_max_age_seconds

    async def _refresh_transport_metrics(self, state):
        peer_connection = state.peer_connection
        get_stats = getattr(peer_connection, "getStats", None)
        if not callable(get_stats):
            return

        try:
            report = await get_stats()
        except Exception:
            logger.debug(
                "WebRTC transport statistics were unavailable for session %s",
                state.session_id,
                exc_info=True,
            )
            return

        inbound = next(
            (
                item
                for item in report.values()
                if getattr(item, "type", None) == "inbound-rtp"
                and getattr(item, "kind", None) == "video"
            ),
            None,
        )
        if inbound is not None:
            state.inbound_packets_lost = int(
                getattr(inbound, "packetsLost", 0)
            )
            # aiortc exposes RTP jitter in 90 kHz video timestamp units.
            state.inbound_jitter_ms = (
                float(getattr(inbound, "jitter", 0)) / 90.0
            )

        byte_counts = [
            int(getattr(item, "bytesReceived", 0))
            for item in report.values()
            if getattr(item, "type", None) == "transport"
        ]
        if not byte_counts:
            return

        byte_count = max(byte_counts)
        sampled_at = asyncio.get_running_loop().time()
        if (
            state.transport_bytes_received is not None
            and state.transport_sampled_at is not None
            and sampled_at > state.transport_sampled_at
            and byte_count >= state.transport_bytes_received
        ):
            state.inbound_bitrate_bps = int(
                (byte_count - state.transport_bytes_received)
                * 8
                / (sampled_at - state.transport_sampled_at)
            )
        state.transport_bytes_received = byte_count
        state.transport_sampled_at = sampled_at

    async def _refresh_viewer_metrics(self, viewer):
        get_stats = getattr(viewer.peer_connection, "getStats", None)
        if not callable(get_stats):
            return
        try:
            report = await get_stats()
        except Exception:
            logger.debug(
                "WebRTC viewer statistics were unavailable for %s",
                viewer.viewer_id,
                exc_info=True,
            )
            return

        outbound = next(
            (
                item
                for item in report.values()
                if getattr(item, "type", None) == "outbound-rtp"
                and getattr(item, "kind", None) == "video"
            ),
            None,
        )
        sampled_at = asyncio.get_running_loop().time()
        if outbound is not None:
            bytes_sent = int(getattr(outbound, "bytesSent", 0))
            if (
                viewer.stats_bytes_sent is not None
                and viewer.stats_sampled_at is not None
                and sampled_at > viewer.stats_sampled_at
                and bytes_sent >= viewer.stats_bytes_sent
            ):
                viewer.media_bitrate_bps = int(
                    (bytes_sent - viewer.stats_bytes_sent)
                    * 8
                    / (sampled_at - viewer.stats_sampled_at)
                )
            viewer.stats_bytes_sent = bytes_sent
            viewer.stats_sampled_at = sampled_at

        remote = next(
            (
                item
                for item in report.values()
                if getattr(item, "type", None) == "remote-inbound-rtp"
                and getattr(item, "kind", None) == "video"
            ),
            None,
        )
        if remote is not None:
            fraction_lost = getattr(remote, "fractionLost", None)
            if fraction_lost is not None:
                # RTCP fraction lost is an unsigned 8-bit fixed fraction.
                viewer.packet_loss_percent = (
                    float(fraction_lost) / 256.0 * 100.0
                )
            round_trip_time = getattr(remote, "roundTripTime", None)
            viewer.rtt_ms = _nonnegative_finite_metric(
                float(round_trip_time) * 1000.0
                if round_trip_time is not None
                else None
            )

    async def accept_offer(self, session_id, access_token, sdp):
        state = await self._authorize(session_id, access_token)
        self._validate_offer(sdp)

        async with self._lock:
            if state.producer_claimed:
                raise LiveSessionProducerExists(
                    "A video producer is already assigned to this session"
                )

            state.producer_claimed = True
            state.status = "connecting"
            peer_connection = self._peer_connection_factory()
            state.peer_connection = peer_connection

        self._register_peer_handlers(state, peer_connection)

        try:
            await peer_connection.setRemoteDescription(
                RTCSessionDescription(sdp=sdp, type="offer")
            )
            if not state.video_track_received:
                raise InvalidLiveOffer(
                    "The offer must provide one incoming video track"
                )

            answer = await peer_connection.createAnswer()
            await peer_connection.setLocalDescription(answer)

            if peer_connection.iceGatheringState != "complete":
                raise InvalidLiveOffer("ICE gathering did not complete")

            producer_answer_sdp = self._tune_producer_h264_answer_sdp(
                peer_connection.localDescription.sdp,
                offer_sdp=sdp,
            )
            state.connection_state = peer_connection.connectionState
            state.video_codec = self._video_codec_from_sdp(
                producer_answer_sdp
            )
            return LiveSessionAnswer(
                sdp=producer_answer_sdp,
                type=peer_connection.localDescription.type,
                session=self._snapshot(state),
            )
        except InvalidLiveOffer:
            state.status = "failed"
            self._record_transport_event(
                state,
                "signaling_exception",
                observed_by="backend",
                exception_type="InvalidLiveOffer",
            )
            self._set_termination(
                state,
                "invalid_offer",
                None,
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_invalid_offer",
            )
            raise
        except Exception as error:
            state.status = "failed"
            self._record_transport_event(
                state,
                "signaling_exception",
                observed_by="backend",
                exception_type=type(error).__name__,
            )
            self._set_termination(
                state,
                "signaling_failure",
                None,
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_signaling_exception",
            )
            raise InvalidLiveOffer("The SDP offer is invalid") from error

    async def terminate(
        self,
        session_id,
        access_token,
        *,
        reason="client_stop",
        initiating_side="mobile",
    ):
        try:
            state = await self._authorize(session_id, access_token)
        except LiveSessionTerminated as error:
            self._record_standalone_transport_event(
                session_id,
                "late_session_termination",
                observed_by="backend",
                reported_by=initiating_side,
                requested_reason=reason,
                termination_reason=error.reason,
            )
            return False

        async with self._lock:
            self._sessions.pop(session_id, None)

        if state.status != "failed":
            state.status = "disconnected"
        self._set_termination(
            state,
            reason,
            initiating_side,
            observed_by="backend",
        )
        self._record_transport_event(
            state,
            "session_termination",
            reason=state.termination_reason,
            initiating_side=state.termination_initiator,
            observed_by="backend",
        )
        await self._close_peer(state, cleanup_initiator=initiating_side)
        return True

    async def cleanup_expired(self):
        now = self._clock()
        async with self._lock:
            expired = [
                state
                for state in self._sessions.values()
                if now >= state.expires_at
            ]
            for state in expired:
                self._sessions.pop(state.session_id, None)

        for state in expired:
            state.status = "disconnected"
            self._set_termination(
                state,
                "session_expired",
                "backend",
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_expiration",
            )

        return len(expired)

    async def cleanup_periodically(self):
        try:
            while True:
                await asyncio.sleep(self._cleanup_interval)
                await self.cleanup_expired()
        except asyncio.CancelledError:
            raise

    async def shutdown(self):
        async with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()

        for state in sessions:
            state.status = "disconnected"
            self._set_termination(
                state,
                "backend_shutdown",
                "backend",
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_shutdown",
            )
        await self._frame_diagnostics.flush()

    async def _authorize(self, session_id, access_token):
        async with self._lock:
            self._prune_tombstones_locked(self._clock())
            state = self._sessions.get(session_id)
            tombstone = self._tombstones.get(session_id)

        if state is None:
            if tombstone is not None:
                supplied_digest = self._digest_token(access_token)
                if not hmac.compare_digest(
                    tombstone.token_digest,
                    supplied_digest,
                ):
                    raise LiveSessionUnauthorized(
                        "Invalid live session token"
                    )
                raise LiveSessionTerminated(tombstone.reason)
            raise LiveSessionNotFound("Live session was not found")

        if self._clock() >= state.expires_at:
            async with self._lock:
                self._sessions.pop(session_id, None)
            state.status = "disconnected"
            self._set_termination(
                state,
                "session_expired",
                "backend",
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_expiration",
            )
            raise LiveSessionExpired("Live session has expired")

        supplied_digest = self._digest_token(access_token)
        if not hmac.compare_digest(state.token_digest, supplied_digest):
            raise LiveSessionUnauthorized("Invalid live session token")

        return state

    def _register_peer_handlers(self, state, peer_connection):
        @peer_connection.on("track")
        def on_track(track):
            if track.kind != "video" or state.video_track_received:
                track.stop()
                return

            state.video_track = track
            state.video_track_received = True
            state.media_relay = self._relay_factory()
            state.processing_video_track = state.media_relay.subscribe(
                track,
                buffered=False,
            )
            self._start_frame_processing(state)
            state.frame_task = asyncio.create_task(
                self._consume_video(state, state.processing_video_track)
            )

        @peer_connection.on("connectionstatechange")
        async def on_connection_state_change():
            await self._handle_connection_state(state, peer_connection)

        @peer_connection.on("iceconnectionstatechange")
        async def on_ice_connection_state_change():
            await self._handle_ice_connection_state(state, peer_connection)

    def _register_viewer_handlers(self, state, viewer):
        @viewer.peer_connection.on("connectionstatechange")
        async def on_connection_state_change():
            if viewer.closing:
                return
            connection_state = viewer.peer_connection.connectionState
            if connection_state == "connected":
                recovery_task = viewer.recovery_task
                viewer.recovery_task = None
                if recovery_task is not None:
                    recovery_task.cancel()
                    self._record_transport_event(
                        state,
                        "viewer_recovery_success",
                        viewer_id=viewer.viewer_id,
                        observed_by="backend",
                    )
                return
            if connection_state == "disconnected":
                if viewer.recovery_task is None:
                    self._record_transport_event(
                        state,
                        "viewer_recovery_start",
                        viewer_id=viewer.viewer_id,
                        recovery_window_ms=round(
                            self._recovery_seconds * 1000
                        ),
                        observed_by="backend",
                    )
                    viewer.recovery_task = asyncio.create_task(
                        self._wait_for_viewer_recovery(state, viewer)
                    )
                return
            if connection_state in {"failed", "closed"}:
                await self.remove_viewer(
                    state.session_id,
                    viewer.viewer_id,
                )

    async def _wait_for_viewer_recovery(self, state, viewer):
        try:
            await asyncio.sleep(self._recovery_seconds)
        except asyncio.CancelledError:
            return
        viewer.recovery_task = None
        if (
            viewer.closing
            or viewer.peer_connection.connectionState == "connected"
        ):
            return
        self._record_transport_event(
            state,
            "viewer_recovery_timeout",
            viewer_id=viewer.viewer_id,
            recovery_window_ms=round(self._recovery_seconds * 1000),
            observed_by="backend",
        )
        await self.remove_viewer(state.session_id, viewer.viewer_id)

    async def _consume_video(self, state, track):
        try:
            while True:
                frame = await track.recv()
                captured_at = self._clock()
                state.frames_received += 1
                state.last_frame_at = captured_at
                if state.connection_state == "connected":
                    state.status = "receiving"
                now = asyncio.get_running_loop().time()
                decoder_delivery_gap_ms = None
                if state.last_decoded_monotonic is not None:
                    decoder_delivery_gap_ms = max(
                        0.0,
                        (now - state.last_decoded_monotonic) * 1000.0,
                    )
                    state.max_decoder_delivery_gap_ms = max(
                        state.max_decoder_delivery_gap_ms or 0.0,
                        decoder_delivery_gap_ms,
                    )
                state.last_decoded_monotonic = now
                state.video_width = int(frame.width)
                state.video_height = int(frame.height)
                state.recent_frame_times.append(now)
                cutoff = now - 3.0
                while (
                    state.recent_frame_times
                    and state.recent_frame_times[0] < cutoff
                ):
                    state.recent_frame_times.popleft()
                if len(state.recent_frame_times) >= 2:
                    duration = (
                        state.recent_frame_times[-1]
                        - state.recent_frame_times[0]
                    )
                    if duration > 0:
                        state.received_fps = (
                            len(state.recent_frame_times) - 1
                        ) / duration
                historical_due = state.last_sampled_at is None or (
                    now - state.last_sampled_at >= self._sample_interval
                )
                snapshot_interval = (
                    self._question_burst_interval
                    if state.question_acquisition_active
                    else self._sample_interval
                )
                snapshot_due = self._snapshot_preparer is not None and (
                    state.last_snapshot_sampled_at is None
                    or now - state.last_snapshot_sampled_at
                    >= snapshot_interval
                )
                if (
                    state.question_acquisition_active
                    and state.question_acquisition_candidates
                    >= self._question_burst_max_candidates
                ):
                    snapshot_due = False

                if historical_due or snapshot_due:
                    reference_sampled_at = (
                        state.last_sampled_at
                        if historical_due
                        else state.last_snapshot_sampled_at
                    )
                    configured_interval = (
                        self._sample_interval
                        if historical_due
                        else snapshot_interval
                    )
                    actual_interval_ms = (
                        None
                        if reference_sampled_at is None
                        else max(
                            0.0,
                            (now - reference_sampled_at) * 1000.0,
                        )
                    )
                    configured_interval_ms = configured_interval * 1000.0
                    schedule_delay_ms = (
                        None
                        if actual_interval_ms is None
                        else max(
                            0.0,
                            actual_interval_ms - configured_interval_ms,
                        )
                    )
                    if historical_due:
                        state.last_sampled_at = now
                    if snapshot_due:
                        state.last_snapshot_sampled_at = now
                        if state.question_acquisition_active:
                            state.question_acquisition_candidates += 1
                    self._enqueue_frame(
                        state,
                        frame,
                        captured_at,
                        enqueue_historical=historical_due,
                        enqueue_snapshot=snapshot_due,
                        acquisition_mode=(
                            "question_triggered"
                            if state.question_acquisition_active
                            and snapshot_due
                            else "normal"
                        ),
                        sampling={
                            "configured_interval_ms": configured_interval_ms,
                            "actual_interval_ms": actual_interval_ms,
                            "schedule_delay_ms": schedule_delay_ms,
                            "event_loop_delay_ms": (
                                state.sampling_probe_max_delay_ms
                            ),
                            "decoder_delivery_gap_ms": (
                                decoder_delivery_gap_ms
                            ),
                            "max_decoder_delivery_gap_ms": (
                                state.max_decoder_delivery_gap_ms
                            ),
                        },
                    )
                    state.max_decoder_delivery_gap_ms = None
                    state.sampling_probe_max_delay_ms = None
        except asyncio.CancelledError:
            raise
        except MediaStreamError:
            if not state.closing:
                self._record_transport_event(
                    state,
                    "media_track_ended",
                    observed_by="backend",
                )
                state.status = "disconnected"
                self._set_termination(
                    state,
                    "media_track_ended",
                    None,
                    observed_by="backend",
                )
                await self._close_peer(
                    state,
                    cleanup_initiator="backend_track_ended",
                )
        except Exception as error:
            if not state.closing:
                self._record_transport_event(
                    state,
                    "media_receive_exception",
                    observed_by="backend",
                    exception_type=type(error).__name__,
                )
                state.status = "failed"
                self._set_termination(
                    state,
                    "media_receive_error",
                    None,
                    observed_by="backend",
                )
                await self._close_peer(
                    state,
                    cleanup_initiator="backend_media_exception",
                )

    def _start_frame_processing(self, state):
        state.frame_queue = asyncio.Queue(
            maxsize=self._historical_queue_size
        )
        state.processing_task = asyncio.create_task(
            self._process_frames(state)
        )
        if self._snapshot_preparer is not None:
            state.snapshot_queue = asyncio.Queue(
                maxsize=self._frame_queue_size
            )
            state.snapshot_task = asyncio.create_task(
                self._prepare_live_snapshots(state)
            )
        if self._sample_interval > 0:
            state.sampling_probe_task = asyncio.create_task(
                self._probe_event_loop_delay(state)
            )
        state.runtime_diagnostic_task = asyncio.create_task(
            self._record_runtime_diagnostics_periodically(state)
        )

    async def _probe_event_loop_delay(self, state):
        interval = max(self._sample_interval, 0.05)
        loop = asyncio.get_running_loop()
        expected = loop.time() + interval
        try:
            while not state.closing:
                await asyncio.sleep(interval)
                now = loop.time()
                delay_ms = max(0.0, (now - expected) * 1000.0)
                state.sampling_probe_max_delay_ms = max(
                    state.sampling_probe_max_delay_ms or 0.0,
                    delay_ms,
                )
                expected = now + interval
        except asyncio.CancelledError:
            raise

    async def _record_runtime_diagnostics_periodically(self, state):
        loop = asyncio.get_running_loop()
        interval = self._runtime_diagnostic_interval
        expected = loop.time() + interval
        try:
            while not state.closing:
                await asyncio.sleep(interval)
                now = loop.time()
                event_loop_delay_ms = max(0.0, (now - expected) * 1000.0)
                expected = now + interval
                await self._refresh_transport_metrics(state)
                ai_state = await qwen_inference_manager.state()
                self._record_transport_event(
                    state,
                    "runtime_metrics",
                    observed_by="backend",
                    event_loop_delay_ms=round(event_loop_delay_ms, 3),
                    inbound_bitrate_bps=state.inbound_bitrate_bps,
                    inbound_packets_lost=state.inbound_packets_lost,
                    inbound_jitter_ms=(
                        round(state.inbound_jitter_ms, 3)
                        if state.inbound_jitter_ms is not None
                        else None
                    ),
                    executors=executor_diagnostics(),
                    ai_orchestration={
                        "active": ai_state.active,
                        "waiting": ai_state.waiting,
                        "draining_cancelled": ai_state.draining_cancelled,
                        "maximum_concurrent": ai_state.maximum_concurrent,
                        "maximum_waiters": ai_state.maximum_waiters,
                    },
                    **self._resource_snapshot(),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            # Runtime diagnostics are deliberately failure-isolated.
            logger.exception(
                "Live runtime diagnostics failed for session %s",
                state.session_id,
            )

    def _enqueue_frame(
        self,
        state,
        frame,
        captured_at=None,
        sampling=None,
        *,
        enqueue_historical=True,
        enqueue_snapshot=True,
        acquisition_mode="normal",
    ):
        frame_queue = state.frame_queue
        snapshot_queue = state.snapshot_queue
        if state.closing or not (enqueue_historical or enqueue_snapshot):
            return
        if enqueue_historical and frame_queue is None:
            enqueue_historical = False
        if enqueue_snapshot and snapshot_queue is None:
            enqueue_snapshot = False
        if not (enqueue_historical or enqueue_snapshot):
            return

        captured_at = captured_at or self._clock()
        state.sample_sequence += 1
        sample_sequence = state.sample_sequence
        historical_depth = (
            frame_queue.qsize() if enqueue_historical else None
        )
        historical_was_full = (
            frame_queue.full() if enqueue_historical else None
        )
        candidate_hash = (
            self._pending_frame_hash(frame) if enqueue_historical else None
        )
        if enqueue_historical:
            state.frames_sampled += 1
        if historical_was_full:
            pending_frames = []
            while True:
                try:
                    pending_frames.append(frame_queue.get_nowait())
                except asyncio.QueueEmpty:
                    break
                else:
                    frame_queue.task_done()
            retained_frames = self._select_distinct_pending_frames(
                pending_frames,
                candidate_hash,
                max_count=max(0, frame_queue.maxsize - 1),
            )
            retained_ids = {id(item) for item in retained_frames}
            for retained_frame in retained_frames:
                frame_queue.put_nowait(retained_frame)
            for dropped_frame in pending_frames:
                if id(dropped_frame) in retained_ids:
                    continue
                state.frames_dropped += 1
                if isinstance(dropped_frame, _QueuedFrame):
                    self._record_frame_diagnostic_update(
                        state,
                        dropped_frame.sample_sequence,
                        selection={
                            "outcome": "queue_dropped",
                            "reason": "historical_queue_diversity_replaced",
                            "persistence_outcome": "not_attempted",
                        },
                        processing={
                            "duration_ms": None,
                            "total_duration_ms": None,
                            "status": "queue_dropped",
                        },
                    )
        snapshot_depth = (
            snapshot_queue.qsize() if enqueue_snapshot else None
        )
        snapshot_was_full = (
            snapshot_queue.full() if enqueue_snapshot else None
        )
        if enqueue_snapshot:
            state.snapshots_sampled += 1
        if enqueue_snapshot and snapshot_was_full:
            try:
                dropped_snapshot = snapshot_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            else:
                snapshot_queue.task_done()
                state.snapshots_dropped += 1
                if isinstance(dropped_snapshot, _QueuedFrame):
                    self._record_frame_diagnostic_update(
                        state,
                        dropped_snapshot.sample_sequence,
                        snapshot={
                            "usable": None,
                            "outcome": "queue_dropped",
                            "focus_reason": None,
                            "preparation_ms": None,
                        },
                    )

        diagnostic_base = {
            "event": "live_frame_diagnostic",
            "session_id": state.session_id,
            "sample_sequence": sample_sequence,
            "acquisition_mode": acquisition_mode,
            "relative_timestamp_ms": max(
                0.0,
                (captured_at - state.created_at).total_seconds() * 1000.0,
            ),
            "sampling": sampling or {
                "configured_interval_ms": self._sample_interval * 1000.0,
                "actual_interval_ms": None,
                "schedule_delay_ms": None,
                "event_loop_delay_ms": None,
                "decoder_delivery_gap_ms": None,
                "max_decoder_delivery_gap_ms": None,
            },
            "queues": {
                "historical": {
                    "depth_before_enqueue": historical_depth,
                    "capacity": (
                        frame_queue.maxsize
                        if enqueue_historical
                        else None
                    ),
                    "was_full": historical_was_full,
                    "drops_total": state.frames_dropped,
                    "replacement_policy": (
                        "latest_plus_visually_distinct"
                        if historical_was_full
                        else None
                    ),
                    "signature_available": (
                        candidate_hash is not None
                        if enqueue_historical
                        else None
                    ),
                },
                "snapshot": {
                    "depth_before_enqueue": snapshot_depth,
                    "capacity": (
                        self._frame_queue_size
                        if enqueue_snapshot
                        else None
                    ),
                    "was_full": snapshot_was_full,
                    "drops_total": state.snapshots_dropped,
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
                "original_quality": None,
                "enhanced_quality": None,
            },
            "selection": {
                "perceptual_hash_distance": None,
                "perceptual_hash_threshold": FRAME_PHASH_DISTANCE_THRESHOLD,
                "temporal_similarity_boundary": (
                    FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE
                ),
                "borderline": None,
                "borderline_boundary": None,
                "outcome": (
                    "pending" if enqueue_historical else "not_applicable"
                ),
                "reason": (
                    None
                    if enqueue_historical
                    else "question_triggered_snapshot_only"
                ),
                "persistence_outcome": None,
            },
            "snapshot": {
                "usable": None,
                "outcome": "pending" if enqueue_snapshot else "unavailable",
                "focus_reason": None,
                "quality_classification": None,
                "acceptance_mode": None,
                "consecutive_progress": 0,
                "rejection_reason": None,
                "preparation_ms": None,
            },
            "processing": {
                "duration_ms": None,
                "total_duration_ms": None,
                "status": "queued" if enqueue_historical else "not_applicable",
            },
        }
        try:
            self._frame_diagnostics.record(diagnostic_base)
        except Exception:
            logger.exception("Live frame diagnostic enqueue failed")
        queued_frame = _QueuedFrame(
            frame=frame,
            captured_at=captured_at,
            sample_sequence=sample_sequence,
            diagnostic_base=diagnostic_base,
            perceptual_hash=candidate_hash,
        )
        if enqueue_historical:
            frame_queue.put_nowait(queued_frame)
        if enqueue_snapshot:
            snapshot_queue.put_nowait(queued_frame)

    @staticmethod
    def _pending_frame_hash(frame):
        try:
            grayscale = frame.reformat(
                width=32,
                height=32,
                format="gray",
            ).to_ndarray()
            return perceptual_hash(grayscale)
        except Exception:
            # Diversity is a best-effort admission hint. Failure must never
            # interrupt video delivery or historical processing.
            return None

    @staticmethod
    def _select_distinct_pending_frames(pending, candidate_hash, max_count):
        queued = [item for item in pending if isinstance(item, _QueuedFrame)]
        if max_count <= 0:
            return []
        if candidate_hash is None:
            return sorted(
                queued,
                key=lambda item: item.sample_sequence,
            )[-max_count:]

        def rank(item):
            if item.perceptual_hash is None:
                return (-1, item.sample_sequence)
            return (
                perceptual_hash_distance(
                    item.perceptual_hash,
                    candidate_hash,
                ),
                item.sample_sequence,
            )

        retained = sorted(queued, key=rank, reverse=True)[:max_count]
        return sorted(retained, key=lambda item: item.sample_sequence)

    async def _prepare_live_snapshots(self, state):
        snapshot_queue = state.snapshot_queue

        while True:
            queued_frame = await snapshot_queue.get()
            try:
                if queued_frame is _STOP_SNAPSHOT_PREPARATION:
                    return
                if state.closing:
                    if isinstance(queued_frame, _QueuedFrame):
                        self._record_frame_diagnostic_update(
                            state,
                            queued_frame.sample_sequence,
                            snapshot={
                                "usable": None,
                                "outcome": "session_ended",
                                "focus_reason": None,
                                "preparation_ms": None,
                            },
                        )
                    continue

                result = await self._snapshot_executor.run(
                    self._snapshot_preparer,
                    queued_frame.frame,
                )
                await self._record_prepared_snapshot(
                    state,
                    result,
                    queued_frame.captured_at,
                    sample_sequence=queued_frame.sample_sequence,
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                state.snapshot_errors += 1
                if isinstance(queued_frame, _QueuedFrame):
                    self._record_frame_diagnostic_update(
                        state,
                        queued_frame.sample_sequence,
                        snapshot={
                            "usable": None,
                            "outcome": "error",
                            "focus_reason": None,
                            "preparation_ms": None,
                        },
                    )
                async with state.snapshot_condition:
                    state.snapshot_processed_sequence += 1
                    state.snapshot_condition.notify_all()
                logger.exception(
                    "Live snapshot preparation failed for session %s",
                    state.session_id,
                )
            finally:
                snapshot_queue.task_done()

    async def _record_prepared_snapshot(
        self,
        state,
        result,
        captured_at,
        *,
        sample_sequence=None,
    ):
        content = result.get("content")
        strict_usable = bool(
            result.get("strict_usable", result.get("usable") is True)
        )
        accessibility_candidate = bool(
            result.get("accessibility_candidate", False)
        )
        acceptance_mode = None
        consecutive_progress = 0

        if strict_usable:
            usable = True
            acceptance_mode = "strict"
            state.accessibility_candidate_sequence = None
            state.accessibility_candidate_captured_at = None
            state.accessibility_candidate_progress = 0
        elif accessibility_candidate:
            previous_at = state.accessibility_candidate_captured_at
            previous_sequence = state.accessibility_candidate_sequence
            chronologically_consecutive = bool(
                previous_at is not None
                and previous_sequence is not None
                and sample_sequence is not None
                and sample_sequence != previous_sequence
                and captured_at > previous_at
                and (captured_at - previous_at).total_seconds()
                <= LIVE_ACCESSIBILITY_CONSECUTIVE_WINDOW_SECONDS
            )
            consecutive_progress = (
                min(
                    LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES,
                    state.accessibility_candidate_progress + 1,
                )
                if chronologically_consecutive
                else 1
            )
            state.accessibility_candidate_sequence = sample_sequence
            state.accessibility_candidate_captured_at = captured_at
            state.accessibility_candidate_progress = consecutive_progress
            usable = (
                consecutive_progress
                >= LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES
            )
            if usable:
                acceptance_mode = "accessibility_temporal"
        else:
            usable = False
            state.accessibility_candidate_sequence = None
            state.accessibility_candidate_captured_at = None
            state.accessibility_candidate_progress = 0

        usable = bool(
            usable and isinstance(content, bytes) and bool(content)
        )
        rejection_reason = (
            None
            if usable
            else (
                "awaiting_consecutive_candidate"
                if accessibility_candidate
                else result.get("focus_reason")
            )
        )
        quality = result.get("quality") or {}
        state.snapshots_prepared += 1
        state.diagnostic_snapshot_preparation_ms.observe(
            result.get("preparation_ms")
        )
        if sample_sequence is not None:
            self._record_frame_diagnostic_update(
                state,
                sample_sequence,
                snapshot={
                    "usable": usable,
                    "outcome": "usable" if usable else "rejected",
                    "focus_reason": result.get("focus_reason"),
                    "quality_classification": result.get(
                        "quality_classification"
                    ),
                    "acceptance_mode": acceptance_mode,
                    "consecutive_progress": consecutive_progress,
                    "rejection_reason": rejection_reason,
                    "preparation_ms": result.get("preparation_ms"),
                    "normalized_laplacian": quality.get(
                        "normalized_laplacian"
                    ),
                    "structural_gradient": quality.get(
                        "structural_gradient"
                    ),
                    "structure_fraction": quality.get(
                        "structure_fraction"
                    ),
                    "focus_ratio": quality.get("focus_ratio"),
                },
            )

        self._record_transport_event(
            state,
            "live_snapshot_candidate_evaluated",
            observed_by="backend",
            candidate_sequence=sample_sequence,
            quality_classification=result.get("quality_classification"),
            strict_focus_accepted=strict_usable,
            accessibility_candidate=accessibility_candidate,
            consecutive_progress=consecutive_progress,
            required_consecutive_candidates=(
                LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES
            ),
            acceptance_mode=acceptance_mode,
            candidate_accepted=usable,
            rejection_reason=rejection_reason,
            normalized_laplacian=quality.get("normalized_laplacian"),
            structural_gradient=quality.get("structural_gradient"),
            structure_fraction=quality.get("structure_fraction"),
            focus_ratio=quality.get("focus_ratio"),
        )

        async with state.snapshot_condition:
            state.snapshot_processed_sequence += 1
            if (
                not state.closing
                and usable
                and isinstance(content, bytes)
                and content
            ):
                state.snapshots_accepted += 1
                if acceptance_mode == "accessibility_temporal":
                    state.snapshots_accessibility_accepted += 1
                else:
                    state.snapshots_strict_accepted += 1
                state.snapshot_sequence += 1
                state.latest_snapshot = LiveQuestionSnapshot(
                    content=content,
                    captured_at=captured_at,
                    frame_id=None,
                    sequence=state.snapshot_sequence,
                    object_detections=(),
                    ocr_results=(),
                    quality_mode=acceptance_mode or "strict",
                )
            else:
                state.snapshots_rejected += 1
                if (
                    state.latest_snapshot is not None
                    and not self._is_recent(
                        state.latest_snapshot.captured_at,
                        self._clock(),
                    )
                ):
                    state.latest_snapshot = None
            state.snapshot_condition.notify_all()

    async def _process_frames(self, state):
        frame_queue = state.frame_queue

        while True:
            queued_frame = await frame_queue.get()
            try:
                if queued_frame is _STOP_PROCESSING:
                    return
                if state.closing:
                    if isinstance(queued_frame, _QueuedFrame):
                        self._record_frame_diagnostic_update(
                            state,
                            queued_frame.sample_sequence,
                            selection={
                                "outcome": "session_ended",
                                "reason": "session_ended_before_processing",
                                "persistence_outcome": "not_attempted",
                            },
                            processing={
                                "duration_ms": None,
                                "total_duration_ms": None,
                                "status": "session_ended",
                            },
                        )
                    continue

                async with self._processing_lock:
                    if state.closing:
                        if isinstance(queued_frame, _QueuedFrame):
                            self._record_frame_diagnostic_update(
                                state,
                                queued_frame.sample_sequence,
                                selection={
                                    "outcome": "session_ended",
                                    "reason": "session_ended_before_processing",
                                    "persistence_outcome": "not_attempted",
                                },
                                processing={
                                    "duration_ms": None,
                                    "total_duration_ms": None,
                                    "status": "session_ended",
                                },
                            )
                        continue
                    if self._frame_processor_uses_session:

                        def observe_live_frame(**analysis):
                            state.proactive_observations.observe(
                                captured_at=queued_frame.captured_at,
                                **analysis,
                            )

                        try:
                            result = await self._historical_executor.run(
                                self._frame_processor,
                                queued_frame.frame,
                                selection_key=state.session_id,
                                observation_callback=observe_live_frame,
                            )
                        finally:
                            async with state.observation_condition:
                                state.observation_condition.notify_all()
                    else:
                        result = await self._historical_executor.run(
                            self._frame_processor,
                            queued_frame.frame,
                        )

                await self._record_processed_result(
                    state,
                    result,
                    queued_frame.captured_at,
                    sample_sequence=queued_frame.sample_sequence,
                )

                if result.get("saved"):
                    state.frames_accepted += 1
                    frame_id = result.get("frame_id")
                    if frame_id is not None:
                        state.accepted_frame_ids.append(frame_id)
                        try:
                            await self._embedding_service.enqueue(
                                frame_id,
                                result.get("embedding_description"),
                            )
                        except Exception:
                            logger.exception(
                                "Automatic embedding could not be queued for frame %s",
                                frame_id,
                            )
                elif result.get("quality_accepted"):
                    state.frames_accepted += 1
                elif result.get("processing_error"):
                    state.processing_errors += 1
                else:
                    state.frames_rejected += 1
            except asyncio.CancelledError:
                raise
            except Exception:
                await self._record_processing_failure(
                    state,
                    queued_frame.captured_at,
                    sample_sequence=(
                        queued_frame.sample_sequence
                        if isinstance(queued_frame, _QueuedFrame)
                        else None
                    ),
                )
                state.processing_errors += 1
                logger.exception(
                    "Live frame processing failed for session %s",
                    state.session_id,
                )
            finally:
                frame_queue.task_done()

    async def _record_processed_result(
        self,
        state,
        result,
        captured_at,
        *,
        sample_sequence=None,
    ):
        state.frames_analyzed += 1
        self._accumulate_session_diagnostics(state, result)
        metrics = result.get("pipeline_metrics") or {}
        diagnostics = result.get("diagnostics") or {}
        quality = diagnostics.get("quality") or {}
        adaptive = diagnostics.get("adaptive_enhancement") or {}
        rejection_reason = diagnostics.get("rejection_reason")
        selection_reason = (
            result.get("selection_reason")
            or rejection_reason
            or result.get("reason")
        )
        persistence_outcome = diagnostics.get("persistence_outcome")
        if sample_sequence is not None:
            if result.get("saved"):
                selection_outcome = "saved"
                processing_status = "completed"
            elif result.get("processing_error"):
                selection_outcome = "error"
                processing_status = "error"
            elif result.get("quality_accepted"):
                selection_outcome = "accepted_not_persisted"
                processing_status = "completed"
            else:
                selection_outcome = "rejected"
                processing_status = "completed"
            rejection_sub_reason = result.get("quality_recovery_reason")
            if rejection_sub_reason is None and rejection_reason == "blur_gate":
                rejection_sub_reason = quality.get("decision")
            hash_distance = result.get("perceptual_distance")
            borderline_boundary = None
            if hash_distance is not None:
                if abs(hash_distance - FRAME_PHASH_DISTANCE_THRESHOLD) <= 2:
                    borderline_boundary = "visual_change"
                elif abs(
                    hash_distance
                    - FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE
                ) <= 2:
                    borderline_boundary = "temporal_refresh"
            self._record_frame_diagnostic_update(
                state,
                sample_sequence,
                focus={
                    "normalized_laplacian": quality.get(
                        "normalized_laplacian_sharpness"
                    ),
                    "structural_gradient": quality.get(
                        "structural_gradient"
                    ),
                    "structure_fraction": quality.get("structure_fraction"),
                    "focus_ratio": quality.get("focus_ratio"),
                    "classification": quality.get("decision"),
                    "accepted": quality.get("accepted"),
                    "rejection_sub_reason": rejection_sub_reason,
                },
                adaptive_enhancement={
                    "attempted": adaptive.get("attempted"),
                    "technique": adaptive.get("technique"),
                    "decision": adaptive.get("decision"),
                    "quality_recovered": adaptive.get("quality_recovered"),
                    "duration_ms": adaptive.get("duration_ms"),
                    "original_quality": adaptive.get("original_quality"),
                    "enhanced_quality": adaptive.get("enhanced_quality"),
                },
                selection={
                    "perceptual_hash_distance": hash_distance,
                    "perceptual_hash_threshold": (
                        FRAME_PHASH_DISTANCE_THRESHOLD
                    ),
                    "temporal_similarity_boundary": (
                        FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE
                    ),
                    "borderline": borderline_boundary is not None,
                    "borderline_boundary": borderline_boundary,
                    "outcome": selection_outcome,
                    "reason": selection_reason,
                    "persistence_outcome": persistence_outcome,
                },
                processing={
                    "duration_ms": metrics.get("processing_ms"),
                    "total_duration_ms": metrics.get("total_ms"),
                    "status": processing_status,
                },
            )
        state.latest_selection_reason = (
            result.get("selection_reason") or result.get("reason")
        )
        if metrics:
            state.latest_jpeg_bytes = metrics.get("jpeg_bytes")
            state.latest_jpeg_quality = metrics.get("jpeg_quality")
            state.latest_jpeg_encode_ms = metrics.get("jpeg_encode_ms")
            state.latest_processing_ms = metrics.get("processing_ms")
            state.latest_decoded_frame_bytes = metrics.get(
                "decoded_frame_bytes"
            )
            state.latest_decoded_sharpness = metrics.get(
                "decoded_sharpness"
            )
            state.latest_decoded_blockiness = metrics.get(
                "decoded_blockiness"
            )
            state.latest_decoded_luminance = metrics.get(
                "decoded_luminance"
            )
            state.latest_decoded_contrast = metrics.get(
                "decoded_contrast"
            )
            state.latest_decoded_noise_residual = metrics.get(
                "decoded_noise_residual"
            )
            state.latest_jpeg_blockiness = metrics.get("jpeg_blockiness")
            logger.info(
                "%s",
                json.dumps(
                    {
                        "event": "live_decoded_quality",
                        "session_id": state.session_id,
                        **{
                            key: value
                            for key, value in metrics.items()
                            if value is not None
                        },
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                ),
            )
        if result.get("saved"):
            saved_at = self._clock()
            state.latest_saved_frame_id = result.get("frame_id")
            state.latest_saved_at = saved_at
            state.latest_persistence_latency_ms = max(
                0.0,
                (saved_at - captured_at).total_seconds() * 1000.0,
            )

        async with state.processing_condition:
            state.processed_sequence += 1
            # Custom processors in older unit tests may not provide a
            # lightweight snapshot preparer. Preserve that isolated legacy
            # path without coupling production snapshots to analysis work.
            if self._snapshot_preparer is None:
                content = result.get("live_snapshot_bytes")
                usable = result.get("live_snapshot_usable") is True
                if (
                    not state.closing
                    and usable
                    and isinstance(content, bytes)
                    and content
                ):
                    state.latest_snapshot = LiveQuestionSnapshot(
                        content=content,
                        captured_at=captured_at,
                        frame_id=result.get("frame_id"),
                        sequence=state.processed_sequence,
                        object_detections=tuple(
                            result.get("object_detections") or ()
                        ),
                        ocr_results=tuple(result.get("ocr_results") or ()),
                    )
                else:
                    state.latest_snapshot = None
            state.processing_condition.notify_all()

    async def _record_processing_failure(
        self,
        state,
        captured_at,
        *,
        sample_sequence=None,
    ):
        state.frames_analyzed += 1
        self._increment_diagnostic_counter(
            state.diagnostic_rejection_reasons,
            "processing_exception",
        )
        self._increment_diagnostic_counter(
            state.diagnostic_persistence_outcomes,
            "not_attempted",
        )
        if sample_sequence is not None:
            self._record_frame_diagnostic_update(
                state,
                sample_sequence,
                selection={
                    "perceptual_hash_distance": None,
                    "outcome": "error",
                    "reason": "processing_exception",
                    "persistence_outcome": "not_attempted",
                },
                processing={
                    "duration_ms": None,
                    "total_duration_ms": None,
                    "status": "error",
                },
            )
        async with state.processing_condition:
            state.processed_sequence += 1
            if self._snapshot_preparer is None:
                state.latest_snapshot = None
            state.processing_condition.notify_all()

    def _record_frame_diagnostic_update(self, state, sample_sequence, **details):
        try:
            self._frame_diagnostics.record(
                {
                    "event": "live_frame_diagnostic",
                    "session_id": state.session_id,
                    "sample_sequence": sample_sequence,
                    **details,
                }
            )
        except Exception:
            # The store already isolates its own failures. Keep this boundary
            # so even a substituted test or deployment store cannot affect
            # camera processing.
            logger.exception("Live frame diagnostic update failed")

    @staticmethod
    def _increment_diagnostic_counter(counter, key):
        # Keys are produced by server code, but cap both cardinality and length
        # so a malformed processor result cannot create unbounded diagnostics.
        normalized = str(key or "unknown")[:64]
        if normalized not in counter and len(counter) >= 24:
            normalized = "other"
        counter[normalized] = counter.get(normalized, 0) + 1

    def _accumulate_session_diagnostics(self, state, result):
        diagnostics = result.get("diagnostics") or {}
        quality = diagnostics.get("quality") or {}
        adaptive = diagnostics.get("adaptive_enhancement") or {}
        evidence = diagnostics.get("evidence") or {}
        pipeline_metrics = result.get("pipeline_metrics") or {}

        state.diagnostic_laplacian.observe(
            quality.get("laplacian_sharpness")
        )
        state.diagnostic_structural_gradient.observe(
            quality.get("structural_gradient")
        )
        state.diagnostic_processing_ms.observe(
            pipeline_metrics.get("processing_ms")
        )
        state.diagnostic_total_ms.observe(pipeline_metrics.get("total_ms"))

        focus_decision = quality.get("decision")
        if focus_decision:
            self._increment_diagnostic_counter(
                state.diagnostic_focus_decisions,
                focus_decision,
            )

        adaptive_decision = adaptive.get("decision")
        if adaptive_decision:
            self._increment_diagnostic_counter(
                state.diagnostic_adaptive_decisions,
                adaptive_decision,
            )
        if evidence.get("yolo_available") is True:
            state.diagnostic_yolo_evidence_frames += 1
        if evidence.get("ocr_available") is True:
            state.diagnostic_ocr_evidence_frames += 1

        rejection_reason = diagnostics.get("rejection_reason")
        if rejection_reason is None and not result.get("saved"):
            rejection_reason = result.get("selection_reason")
        if rejection_reason:
            self._increment_diagnostic_counter(
                state.diagnostic_rejection_reasons,
                rejection_reason,
            )

        persistence_outcome = diagnostics.get("persistence_outcome")
        if persistence_outcome is None:
            if result.get("saved"):
                persistence_outcome = "saved"
            elif result.get("persistence_disabled"):
                persistence_outcome = "disabled"
            else:
                persistence_outcome = "not_attempted"
        self._increment_diagnostic_counter(
            state.diagnostic_persistence_outcomes,
            persistence_outcome,
        )

    def _emit_session_diagnostics(self, state):
        if state.diagnostic_emitted:
            return
        state.diagnostic_emitted = True
        ended_at = self._clock()
        summary = {
            "event": "live_session_summary",
            "session_id": state.session_id,
            "created_at": state.created_at.isoformat(),
            "ended_at": ended_at.isoformat(),
            "duration_ms": round(
                max(0.0, (ended_at - state.created_at).total_seconds() * 1000),
                3,
            ),
            "status": state.status,
            "connection_state": state.connection_state,
            "ice_connection_state": state.ice_connection_state,
            "termination": {
                "reason": state.termination_reason,
                "initiating_side": state.termination_initiator,
                "observed_by": state.termination_observed_by,
            },
            "previous_session_id": state.previous_session_id,
            "recovery": {
                "window_ms": round(self._recovery_seconds * 1000),
                "attempts": state.recovery_attempts,
                "successes": state.recovery_successes,
                "timeouts": state.recovery_timeouts,
            },
            "transport_events": list(state.transport_events),
            "transport_metrics": {
                "producer_connection_state": (
                    state.producer_connection_state
                ),
                "producer_ice_connection_state": (
                    state.producer_ice_connection_state
                ),
                "candidate_pair_sequence": state.candidate_pair_sequence,
                "local_candidate_type": (
                    state.producer_local_candidate_type
                ),
                "remote_candidate_type": (
                    state.producer_remote_candidate_type
                ),
                "transport_protocol": state.producer_transport_protocol,
                "producer_packet_loss_percent": (
                    state.producer_packet_loss_percent
                ),
                "producer_rtt_ms": state.producer_rtt_ms,
                "producer_media_bitrate_bps": (
                    state.producer_media_bitrate_bps
                ),
                "inbound_packets_lost": state.inbound_packets_lost,
                "inbound_jitter_ms": state.inbound_jitter_ms,
                "inbound_bitrate_bps": state.inbound_bitrate_bps,
            },
            "video": {
                "width": state.video_width,
                "height": state.video_height,
                "received_fps": (
                    round(state.received_fps, 3)
                    if state.received_fps is not None
                    else None
                ),
                "codec": state.video_codec,
            },
            "counts": {
                "decoded": state.frames_received,
                "sampled": state.frames_sampled,
                "analyzed": state.frames_analyzed,
                "accepted": state.frames_accepted,
                "rejected": state.frames_rejected,
                "dropped": state.frames_dropped,
                "processing_errors": state.processing_errors,
            },
            "rejection_reasons": dict(
                sorted(state.diagnostic_rejection_reasons.items())
            ),
            "quality": {
                "laplacian_sharpness": (
                    state.diagnostic_laplacian.snapshot()
                ),
                "structural_gradient": (
                    state.diagnostic_structural_gradient.snapshot()
                ),
            },
            "adaptive_enhancement_decisions": dict(
                sorted(state.diagnostic_adaptive_decisions.items())
            ),
            "focus_decisions": dict(
                sorted(state.diagnostic_focus_decisions.items())
            ),
            "processing_latency_ms": {
                "analysis": state.diagnostic_processing_ms.snapshot(),
                "total_pipeline": state.diagnostic_total_ms.snapshot(),
            },
            "live_snapshots": {
                "sampled": state.snapshots_sampled,
                "prepared": state.snapshots_prepared,
                "accepted": state.snapshots_accepted,
                "strict_accepted": state.snapshots_strict_accepted,
                "accessibility_accepted": (
                    state.snapshots_accessibility_accepted
                ),
                "rejected": state.snapshots_rejected,
                "dropped": state.snapshots_dropped,
                "errors": state.snapshot_errors,
                "preparation_latency_ms": (
                    state.diagnostic_snapshot_preparation_ms.snapshot()
                ),
                "question_age_at_submission_ms": (
                    state.diagnostic_question_snapshot_age_ms.snapshot()
                ),
            },
            "model_evidence": {
                "yolo_frames": state.diagnostic_yolo_evidence_frames,
                "ocr_frames": state.diagnostic_ocr_evidence_frames,
            },
            "persistence_outcomes": dict(
                sorted(state.diagnostic_persistence_outcomes.items())
            ),
        }
        self._recent_diagnostics.append(summary)
        self._persist_recent_diagnostics()
        diagnostic_logger.info(
            "%s",
            json.dumps(summary, separators=(",", ":"), sort_keys=True),
        )

    async def _handle_connection_state(self, state, peer_connection):
        if state.closing or state.peer_connection is not peer_connection:
            return

        previous_state = state.connection_state
        state.connection_state = peer_connection.connectionState
        if state.connection_state != previous_state:
            self._record_transport_event(
                state,
                "connection_state",
                previous_state=previous_state,
                current_state=state.connection_state,
                observed_by="backend",
            )
        if state.connection_state == "connected":
            self._finish_recovery(state)
            state.status = (
                "receiving" if state.frames_received else "connected"
            )
        elif state.connection_state == "disconnected":
            self._start_recovery(state, peer_connection, "connection_state")
        elif state.connection_state in {"failed", "closed"}:
            state.status = "failed"
            self._set_termination(
                state,
                f"connection_{state.connection_state}",
                None,
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_connection_state",
            )

    async def _handle_ice_connection_state(self, state, peer_connection):
        if state.closing or state.peer_connection is not peer_connection:
            return
        ice_state = getattr(peer_connection, "iceConnectionState", "unknown")
        previous_state = state.ice_connection_state
        state.ice_connection_state = ice_state
        if ice_state != previous_state:
            self._record_transport_event(
                state,
                "ice_connection_state",
                previous_state=previous_state,
                current_state=ice_state,
                observed_by="backend",
            )
        if ice_state == "disconnected":
            self._start_recovery(state, peer_connection, "ice_state")
        elif ice_state in {"connected", "completed"}:
            if peer_connection.connectionState == "connected":
                self._finish_recovery(state)
                state.status = (
                    "receiving" if state.frames_received else "connected"
                )
        elif ice_state in {"failed", "closed"}:
            state.status = "failed"
            self._set_termination(
                state,
                f"ice_{ice_state}",
                None,
                observed_by="backend",
            )
            await self._close_peer(
                state,
                cleanup_initiator="backend_ice_state",
            )

    def _start_recovery(self, state, peer_connection, trigger):
        if state.closing:
            return
        task = state.recovery_task
        if task is not None and not task.done():
            return
        state.status = "reconnecting"
        state.recovery_attempts += 1
        state.recovery_started_at = self._clock()
        state.recovery_generation += 1
        generation = state.recovery_generation
        self._record_transport_event(
            state,
            "recovery_start",
            trigger=trigger,
            recovery_attempt=state.recovery_attempts,
            recovery_window_ms=round(self._recovery_seconds * 1000),
            observed_by="backend",
        )
        state.recovery_task = asyncio.create_task(
            self._wait_for_recovery_timeout(
                state,
                peer_connection,
                generation,
            )
        )

    def _finish_recovery(self, state):
        task = state.recovery_task
        if task is None:
            return
        duration_ms = None
        if state.recovery_started_at is not None:
            duration_ms = round(
                max(
                    0.0,
                    (self._clock() - state.recovery_started_at).total_seconds()
                    * 1000.0,
                ),
                3,
            )
        self._cancel_recovery(state)
        state.recovery_successes += 1
        self._record_transport_event(
            state,
            "recovery_success",
            recovery_duration_ms=duration_ms,
            observed_by="backend",
        )

    def _cancel_recovery(self, state):
        task = state.recovery_task
        state.recovery_task = None
        state.recovery_started_at = None
        state.recovery_generation += 1
        if task is not None and task is not asyncio.current_task():
            task.cancel()

    async def _wait_for_recovery_timeout(
        self,
        state,
        peer_connection,
        generation,
    ):
        try:
            await asyncio.sleep(self._recovery_seconds)
        except asyncio.CancelledError:
            return
        if (
            state.closing
            or state.peer_connection is not peer_connection
            or state.recovery_generation != generation
            or peer_connection.connectionState == "connected"
        ):
            return
        state.recovery_task = None
        state.recovery_started_at = None
        state.recovery_timeouts += 1
        state.status = "failed"
        self._record_transport_event(
            state,
            "recovery_timeout",
            recovery_window_ms=round(self._recovery_seconds * 1000),
            observed_by="backend",
        )
        self._set_termination(
            state,
            "recovery_timeout",
            "backend",
            observed_by="backend",
        )
        await self._close_peer(
            state,
            cleanup_initiator="backend_recovery_timeout",
        )

    @staticmethod
    def _set_termination(
        state,
        reason,
        initiating_side,
        *,
        observed_by=None,
    ):
        if state.termination_reason is None:
            state.termination_reason = reason
            state.termination_initiator = initiating_side
            state.termination_observed_by = observed_by

    async def _close_peer(self, state, *, cleanup_initiator="backend_cleanup"):
        if state.closing:
            return

        state.closing = True
        self._record_transport_event(
            state,
            "peer_cleanup_started",
            observed_by="backend",
            cleanup_initiator=cleanup_initiator,
        )
        self._cancel_recovery(state)
        async with self._lock:
            if self._sessions.get(state.session_id) is state:
                self._sessions.pop(state.session_id, None)
            self._remember_tombstone_locked(
                state,
                observed_by=state.termination_observed_by or "backend",
            )
        state.proactive_observations.close()
        self._stop_question_acquisition(state, reason="session_ended")
        state.accessibility_candidate_sequence = None
        state.accessibility_candidate_captured_at = None
        state.accessibility_candidate_progress = 0
        async with state.processing_condition:
            state.processing_condition.notify_all()
        async with state.snapshot_condition:
            state.latest_snapshot = None
            state.snapshot_condition.notify_all()
        async with state.observation_condition:
            state.observation_condition.notify_all()

        viewers = list(state.viewers.values())
        state.viewers.clear()
        await asyncio.gather(
            *(self._close_viewer(viewer) for viewer in viewers),
            return_exceptions=True,
        )

        frame_task = state.frame_task
        state.frame_task = None
        current_task = asyncio.current_task()
        if frame_task is not None and frame_task is not current_task:
            frame_task.cancel()
            await asyncio.gather(frame_task, return_exceptions=True)

        if state.processing_video_track is not None:
            state.processing_video_track.stop()
            state.processing_video_track = None

        if state.video_track is not None:
            state.video_track.stop()
            state.video_track = None
        state.media_relay = None

        peer_connection = state.peer_connection
        state.peer_connection = None
        if peer_connection is not None:
            state.connection_state = peer_connection.connectionState
            if peer_connection.connectionState != "closed":
                self._record_transport_event(
                    state,
                    "peer_close_called",
                    observed_by="backend",
                    cleanup_initiator=cleanup_initiator,
                    prior_connection_state=peer_connection.connectionState,
                )
                await peer_connection.close()
            state.connection_state = "closed"

        await asyncio.gather(
            self._stop_frame_processing(state),
            self._stop_snapshot_preparation(state),
            self._stop_sampling_probe(state),
            self._stop_runtime_diagnostics(state),
        )
        frame_selector.clear(state.session_id)
        self._emit_session_diagnostics(state)
        await self._frame_diagnostics.flush()

    async def _close_viewer(self, viewer):
        if viewer.closing:
            return

        viewer.closing = True
        recovery_task = viewer.recovery_task
        viewer.recovery_task = None
        if (
            recovery_task is not None
            and recovery_task is not asyncio.current_task()
        ):
            recovery_task.cancel()
        if viewer.video_track is not None:
            viewer.video_track.stop()
            viewer.video_track = None

        peer_connection = viewer.peer_connection
        if peer_connection.connectionState != "closed":
            await peer_connection.close()

    async def _stop_frame_processing(self, state):
        frame_queue = state.frame_queue
        processing_task = state.processing_task
        state.frame_queue = None
        state.processing_task = None

        if frame_queue is None or processing_task is None:
            return

        while not frame_queue.empty():
            try:
                queued_frame = frame_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            else:
                frame_queue.task_done()
                if isinstance(queued_frame, _QueuedFrame):
                    self._record_frame_diagnostic_update(
                        state,
                        queued_frame.sample_sequence,
                        selection={
                            "outcome": "session_ended",
                            "reason": "session_ended_before_processing",
                            "persistence_outcome": "not_attempted",
                        },
                        processing={
                            "duration_ms": None,
                            "total_duration_ms": None,
                            "status": "session_ended",
                        },
                    )

        if not processing_task.done():
            frame_queue.put_nowait(_STOP_PROCESSING)

        await asyncio.gather(processing_task, return_exceptions=True)

    async def _stop_snapshot_preparation(self, state):
        snapshot_queue = state.snapshot_queue
        snapshot_task = state.snapshot_task
        state.snapshot_queue = None
        state.snapshot_task = None

        if snapshot_queue is None or snapshot_task is None:
            return

        while not snapshot_queue.empty():
            try:
                queued_frame = snapshot_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            else:
                snapshot_queue.task_done()
                if isinstance(queued_frame, _QueuedFrame):
                    self._record_frame_diagnostic_update(
                        state,
                        queued_frame.sample_sequence,
                        snapshot={
                            "usable": None,
                            "outcome": "session_ended",
                            "focus_reason": None,
                            "preparation_ms": None,
                        },
                    )

        if not snapshot_task.done():
            snapshot_queue.put_nowait(_STOP_SNAPSHOT_PREPARATION)

        await asyncio.gather(snapshot_task, return_exceptions=True)

    async def _stop_sampling_probe(self, state):
        task = state.sampling_probe_task
        state.sampling_probe_task = None
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def _stop_runtime_diagnostics(self, state):
        task = state.runtime_diagnostic_task
        state.runtime_diagnostic_task = None
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    @staticmethod
    def _prefer_h264_for_sender(peer_connection, sender):
        get_transceivers = getattr(peer_connection, "getTransceivers", None)
        if sender is None or not callable(get_transceivers):
            return
        transceiver = next(
            (
                item
                for item in get_transceivers()
                if item.sender is sender
            ),
            None,
        )
        if transceiver is None:
            return
        codecs = RTCRtpSender.getCapabilities("video").codecs
        h264 = [
            codec
            for codec in codecs
            if codec.mimeType.lower() == "video/h264"
        ]
        fallback = [
            codec
            for codec in codecs
            if codec.mimeType.lower() != "video/h264"
        ]
        if h264:
            transceiver.setCodecPreferences(h264 + fallback)

    def _validate_offer(self, sdp):
        if not sdp or len(sdp.encode("utf-8")) > LIVE_MAX_SDP_BYTES:
            raise InvalidLiveOffer("The SDP offer size is invalid")

        normalized_lines = [line.strip() for line in sdp.splitlines()]
        if normalized_lines.count("v=0") != 1:
            raise InvalidLiveOffer("The SDP offer header is invalid")

        video_sections = sum(
            line.startswith("m=video ") for line in normalized_lines
        )
        if video_sections != 1:
            raise InvalidLiveOffer(
                "The offer must contain exactly one video media section"
            )

    @staticmethod
    def _tune_producer_h264_answer_sdp(sdp, *, offer_sdp=None):
        """Advertise the verified 1080p receive level to mobile producers.

        This is deliberately applied only to the producer answer returned by
        ``accept_offer``. Dashboard viewer answers keep aiortc's independent
        sender negotiation and codec preferences unchanged.
        """
        if not sdp or not offer_sdp:
            return sdp

        newline = "\r\n" if "\r\n" in sdp else "\n"
        lines = sdp.splitlines()
        h264_payloads = set()
        in_video = False
        for line in lines:
            if line.startswith("m="):
                in_video = line.startswith("m=video ")
                continue
            if not in_video or not line.startswith("a=rtpmap:"):
                continue
            mapping = line.removeprefix("a=rtpmap:")
            payload, separator, codec = mapping.partition(" ")
            if separator and codec.upper() == "H264/90000":
                h264_payloads.add(payload)

        if not h264_payloads:
            return sdp

        offered_1080p_payloads = set()
        offered_h264_payloads = set()
        in_video = False
        offer_lines = offer_sdp.splitlines()
        for line in offer_lines:
            if line.startswith("m="):
                in_video = line.startswith("m=video ")
                continue
            if not in_video or not line.startswith("a=rtpmap:"):
                continue
            mapping = line.removeprefix("a=rtpmap:")
            payload, separator, codec = mapping.partition(" ")
            if separator and codec.upper() == "H264/90000":
                offered_h264_payloads.add(payload)
        for line in offer_lines:
            if not line.startswith("a=fmtp:"):
                continue
            mapping = line.removeprefix("a=fmtp:")
            payload, separator, raw_parameters = mapping.partition(" ")
            if not separator or payload not in offered_h264_payloads:
                continue
            parameters = {}
            for raw_parameter in raw_parameters.split(";"):
                key, equals, value = raw_parameter.strip().partition("=")
                if equals:
                    parameters[key.lower()] = value.lower()
            profile_level_id = parameters.get("profile-level-id")
            if (
                parameters.get("level-asymmetry-allowed") == "1"
                and profile_level_id is not None
                and len(profile_level_id) == 6
            ):
                try:
                    level_idc = int(profile_level_id[-2:], 16)
                except ValueError:
                    continue
                if level_idc >= 0x28:
                    offered_1080p_payloads.add(payload)

        for index, line in enumerate(lines):
            if not line.startswith("a=fmtp:"):
                continue
            mapping = line.removeprefix("a=fmtp:")
            payload, separator, raw_parameters = mapping.partition(" ")
            if (
                not separator
                or payload not in h264_payloads
                or payload not in offered_1080p_payloads
            ):
                continue
            parameters = []
            profile_replaced = False
            for raw_parameter in raw_parameters.split(";"):
                parameter = raw_parameter.strip()
                key, equals, value = parameter.partition("=")
                if (
                    equals
                    and key.lower() == "profile-level-id"
                    and value.lower() in {"42001f", "42e01f"}
                ):
                    parameter = (
                        f"profile-level-id={PRODUCER_H264_PROFILE_LEVEL_ID}"
                    )
                    profile_replaced = True
                parameters.append(parameter)
            if profile_replaced:
                lines[index] = f"a=fmtp:{payload} {';'.join(parameters)}"

        trailing_newline = newline if sdp.endswith(("\r\n", "\n")) else ""
        return newline.join(lines) + trailing_newline

    @staticmethod
    def _video_codec_from_sdp(sdp):
        payloads = []
        rtp_maps = {}
        in_video = False
        for raw_line in (sdp or "").splitlines():
            line = raw_line.strip()
            if line.startswith("m="):
                in_video = line.startswith("m=video ")
                if in_video:
                    payloads = line.split()[3:]
                continue
            if in_video and line.startswith("a=rtpmap:"):
                mapping = line.removeprefix("a=rtpmap:")
                payload, separator, codec = mapping.partition(" ")
                if separator:
                    rtp_maps[payload] = codec
        for payload in payloads:
            codec = rtp_maps.get(payload)
            if codec and not codec.upper().startswith(
                ("RTX/", "RED/", "ULPFEC/")
            ):
                return codec
        return None

    @staticmethod
    def _digest_token(access_token):
        return hashlib.sha256(access_token.encode("utf-8")).digest()

    @staticmethod
    def _snapshot(state):
        return LiveSessionSnapshot(
            session_id=state.session_id,
            status=state.status,
            connection_state=state.connection_state,
            video_track_received=state.video_track_received,
            frames_received=state.frames_received,
            frames_sampled=state.frames_sampled,
            frames_analyzed=state.frames_analyzed,
            frames_accepted=state.frames_accepted,
            frames_rejected=state.frames_rejected,
            frames_dropped=state.frames_dropped,
            processing_errors=state.processing_errors,
            accepted_frame_ids=tuple(state.accepted_frame_ids),
            created_at=state.created_at,
            expires_at=state.expires_at,
            last_frame_at=state.last_frame_at,
            video_width=state.video_width,
            video_height=state.video_height,
            received_fps=state.received_fps,
            inbound_bitrate_bps=state.inbound_bitrate_bps,
            video_codec=state.video_codec,
            latest_jpeg_bytes=state.latest_jpeg_bytes,
            latest_jpeg_quality=state.latest_jpeg_quality,
            latest_jpeg_encode_ms=state.latest_jpeg_encode_ms,
            latest_processing_ms=state.latest_processing_ms,
            producer_media_bitrate_bps=state.producer_media_bitrate_bps,
            producer_available_outgoing_bitrate_bps=(
                state.producer_available_outgoing_bitrate_bps
            ),
            producer_target_encoder_bitrate_bps=(
                state.producer_target_encoder_bitrate_bps
            ),
            producer_encoder_fps=state.producer_encoder_fps,
            producer_capture_width=state.producer_capture_width,
            producer_capture_height=state.producer_capture_height,
            producer_capture_fps=state.producer_capture_fps,
            producer_frame_width=state.producer_frame_width,
            producer_frame_height=state.producer_frame_height,
            producer_camera_focus_mode=state.producer_camera_focus_mode,
            producer_camera_exposure_mode=(
                state.producer_camera_exposure_mode
            ),
            producer_encoder_average_qp=(
                state.producer_encoder_average_qp
            ),
            producer_encoder_average_encode_time_ms=(
                state.producer_encoder_average_encode_time_ms
            ),
            producer_nack_count=state.producer_nack_count,
            producer_pli_count=state.producer_pli_count,
            producer_packets_sent=state.producer_packets_sent,
            producer_packets_lost=state.producer_packets_lost,
            producer_packet_loss_percent=(
                state.producer_packet_loss_percent
            ),
            producer_rtt_ms=state.producer_rtt_ms,
            producer_quality_limitation_reason=(
                state.producer_quality_limitation_reason
            ),
            producer_codec=state.producer_codec,
            inbound_packets_lost=state.inbound_packets_lost,
            inbound_jitter_ms=state.inbound_jitter_ms,
            latest_decoded_frame_bytes=state.latest_decoded_frame_bytes,
            latest_decoded_sharpness=state.latest_decoded_sharpness,
            latest_decoded_blockiness=state.latest_decoded_blockiness,
            latest_decoded_luminance=state.latest_decoded_luminance,
            latest_decoded_contrast=state.latest_decoded_contrast,
            latest_decoded_noise_residual=(
                state.latest_decoded_noise_residual
            ),
            latest_jpeg_blockiness=state.latest_jpeg_blockiness,
        )


live_session_manager = LiveSessionManager(
    diagnostic_path=LIVE_SESSION_DIAGNOSTICS_PATH,
    transport_diagnostic_path=LIVE_TRANSPORT_DIAGNOSTICS_PATH,
    frame_diagnostic_path=LIVE_FRAME_DIAGNOSTICS_PATH,
)


def get_live_session_manager():
    return live_session_manager
