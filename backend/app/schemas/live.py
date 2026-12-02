from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.config import LIVE_MAX_SDP_BYTES, VISION_MAX_QUESTION_LENGTH


LiveSessionStatus = Literal[
    "waiting",
    "connecting",
    "connected",
    "receiving",
    "reconnecting",
    "disconnected",
    "failed",
]


class LiveSessionCreatedResponse(BaseModel):
    session_id: str
    access_token: str
    status: LiveSessionStatus
    created_at: datetime
    expires_at: datetime


class LiveOfferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sdp: str = Field(min_length=1, max_length=LIVE_MAX_SDP_BYTES)
    type: Literal["offer"]

    @field_validator("sdp")
    @classmethod
    def validate_sdp_size(cls, value):
        if len(value.encode("utf-8")) > LIVE_MAX_SDP_BYTES:
            raise ValueError("SDP payload is too large")

        if "\x00" in value:
            raise ValueError("SDP payload contains invalid characters")

        return value


class LiveOfferResponse(BaseModel):
    sdp: str
    type: Literal["answer"]
    status: LiveSessionStatus
    expires_at: datetime


class LiveSessionStatusResponse(BaseModel):
    session_id: str
    status: LiveSessionStatus
    connection_state: str
    video_track_received: bool
    frames_received: int = Field(ge=0)
    frames_sampled: int = Field(ge=0)
    frames_analyzed: int = Field(ge=0)
    frames_accepted: int = Field(ge=0)
    frames_rejected: int = Field(ge=0)
    frames_dropped: int = Field(ge=0)
    processing_errors: int = Field(ge=0)
    accepted_frame_ids: list[int]
    created_at: datetime
    expires_at: datetime
    last_frame_at: datetime | None
    video_width: int | None = Field(default=None, ge=1)
    video_height: int | None = Field(default=None, ge=1)
    received_fps: float | None = Field(default=None, ge=0)
    inbound_bitrate_bps: int | None = Field(default=None, ge=0)
    video_codec: str | None = None
    latest_jpeg_bytes: int | None = Field(default=None, ge=0)
    latest_jpeg_quality: int | None = Field(default=None, ge=1, le=100)
    latest_jpeg_encode_ms: float | None = Field(default=None, ge=0)
    latest_processing_ms: float | None = Field(default=None, ge=0)
    producer_media_bitrate_bps: int | None = Field(default=None, ge=0)
    producer_available_outgoing_bitrate_bps: int | None = Field(
        default=None,
        ge=0,
    )
    producer_target_encoder_bitrate_bps: int | None = Field(
        default=None,
        ge=0,
    )
    producer_encoder_fps: float | None = Field(default=None, ge=0)
    producer_capture_width: int | None = Field(default=None, ge=1)
    producer_capture_height: int | None = Field(default=None, ge=1)
    producer_capture_fps: float | None = Field(default=None, ge=0, le=120)
    producer_frame_width: int | None = Field(default=None, ge=1)
    producer_frame_height: int | None = Field(default=None, ge=1)
    producer_camera_focus_mode: str | None = None
    producer_camera_exposure_mode: str | None = None
    producer_encoder_average_qp: float | None = Field(
        default=None,
        ge=0,
        le=63,
    )
    producer_encoder_average_encode_time_ms: float | None = Field(
        default=None,
        ge=0,
    )
    producer_nack_count: int | None = Field(default=None, ge=0)
    producer_pli_count: int | None = Field(default=None, ge=0)
    producer_packets_sent: int | None = Field(default=None, ge=0)
    producer_packets_lost: int | None = Field(default=None, ge=0)
    producer_packet_loss_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )
    producer_rtt_ms: float | None = Field(default=None, ge=0)
    producer_quality_limitation_reason: str | None = None
    producer_codec: str | None = None
    inbound_packets_lost: int | None = Field(default=None, ge=0)
    inbound_jitter_ms: float | None = Field(default=None, ge=0)
    latest_decoded_frame_bytes: int | None = Field(default=None, ge=0)
    latest_decoded_sharpness: float | None = Field(default=None, ge=0)
    latest_decoded_blockiness: float | None = Field(default=None, ge=0)
    latest_decoded_luminance: float | None = Field(default=None, ge=0, le=255)
    latest_decoded_contrast: float | None = Field(default=None, ge=0)
    latest_decoded_noise_residual: float | None = Field(default=None, ge=0)
    latest_jpeg_blockiness: float | None = Field(default=None, ge=0)


class LiveProducerTelemetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_bitrate_bps: int | None = Field(default=None, ge=0)
    available_outgoing_bitrate_bps: int | None = Field(default=None, ge=0)
    target_encoder_bitrate_bps: int | None = Field(default=None, ge=0)
    encoder_fps: float | None = Field(default=None, ge=0, le=120)
    capture_width: int | None = Field(default=None, ge=1)
    capture_height: int | None = Field(default=None, ge=1)
    capture_fps: float | None = Field(default=None, ge=0, le=120)
    camera_focus_mode: str | None = Field(default=None, max_length=32)
    camera_exposure_mode: str | None = Field(default=None, max_length=32)
    frame_width: int | None = Field(default=None, ge=1)
    frame_height: int | None = Field(default=None, ge=1)
    encoder_average_qp: float | None = Field(default=None, ge=0, le=63)
    encoder_average_encode_time_ms: float | None = Field(default=None, ge=0)
    nack_count: int | None = Field(default=None, ge=0)
    pli_count: int | None = Field(default=None, ge=0)
    packets_sent: int | None = Field(default=None, ge=0)
    packets_lost: int | None = Field(default=None, ge=0)
    fraction_lost: float | None = Field(default=None, ge=0, le=1)
    round_trip_time_ms: float | None = Field(default=None, ge=0)
    quality_limitation_reason: str | None = Field(
        default=None,
        max_length=64,
    )
    codec: str | None = Field(default=None, max_length=64)
    connection_state: str | None = Field(default=None, max_length=32)
    ice_connection_state: str | None = Field(default=None, max_length=32)
    candidate_pair_sequence: int | None = Field(default=None, ge=0)
    local_candidate_type: str | None = Field(default=None, max_length=32)
    remote_candidate_type: str | None = Field(default=None, max_length=32)
    transport_protocol: str | None = Field(default=None, max_length=16)
    recovery_event: Literal[
        "temporary_recovery_start",
        "temporary_recovery_success",
        "temporary_recovery_timeout",
        "temporary_recovery_cancelled",
        "terminal_reconnection_start",
        "terminal_reconnection_success",
        "terminal_reconnection_failure",
        "terminal_reconnection_cancelled",
    ] | None = None
    correlated_session_id: str | None = Field(default=None, max_length=64)


class LiveAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=VISION_MAX_QUESTION_LENGTH)
    language: Literal["en", "fr", "ar"]

    @field_validator("question")
    @classmethod
    def validate_question_text(cls, value):
        if not value.strip():
            raise ValueError("Question cannot be blank")

        return value


class LiveEvidenceResponse(BaseModel):
    captured_at: datetime
    frame_id: int | None


class LiveAskResponse(BaseModel):
    answer: str
    language: Literal["en", "fr", "ar"]
    uncertain: bool
    evidence: LiveEvidenceResponse


class ProactiveObservationsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ProactiveObservationsStateResponse(BaseModel):
    enabled: bool
    sequence: int = Field(ge=0)


class ProactiveObservationEventResponse(BaseModel):
    sequence: int = Field(ge=1)
    category: Literal["person", "chair", "vehicle"]
    position: Literal["left", "center", "right"]
    observed_at: datetime
    expires_at: datetime


class ProactiveObservationPollResponse(BaseModel):
    enabled: bool
    sequence: int = Field(ge=0)
    event: ProactiveObservationEventResponse | None
