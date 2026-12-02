from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.config import LIVE_MAX_SDP_BYTES


class DashboardAiStatus(BaseModel):
    status: Literal["available", "unavailable", "model_missing"]
    provider: str
    model: str


class DashboardOverviewResponse(BaseModel):
    total_frames: int = Field(ge=0)
    total_detections: int = Field(ge=0)
    distinct_objects: int = Field(ge=0)
    recent_captures: int = Field(ge=0)
    latest_capture: str | None
    database_status: Literal["available", "unavailable"]
    ai_service: DashboardAiStatus


class DashboardFrameResponse(BaseModel):
    id: int
    timestamp: str
    objects: str | None
    recognized_text: str | None
    processing_status: str
    image_available: bool
    image_url: str
    image_width: int | None = Field(default=None, ge=1)
    image_height: int | None = Field(default=None, ge=1)
    file_size: int | None = Field(default=None, ge=0)


class DashboardFramesResponse(BaseModel):
    items: list[DashboardFrameResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0)
    has_more: bool


class DashboardQuestionAnswerEvidence(BaseModel):
    frame_id: int | None = None
    timestamp: str | None = None
    captured_at: str | None = None
    similarity: float | None = Field(default=None, ge=-1.0, le=1.0)


class DashboardQuestionAnswerResponse(BaseModel):
    id: int
    question: str
    answer: str
    language: Literal["en", "fr", "ar"]
    question_type: Literal["historical", "live"]
    uncertain: bool
    evidence: list[DashboardQuestionAnswerEvidence]
    asked_at: datetime


class DashboardQuestionAnswerHistoryResponse(BaseModel):
    items: list[DashboardQuestionAnswerResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0)
    has_more: bool


class DashboardLiveStatusResponse(BaseModel):
    available: bool
    session_id: str | None
    last_frame_at: datetime | None
    transport_connected: bool = False
    video_track_received: bool = False
    media_flowing: bool = False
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
    viewer_media_bitrate_bps: int | None = Field(default=None, ge=0)
    viewer_packet_loss_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )
    viewer_rtt_ms: float | None = Field(default=None, ge=0)
    viewer_codec: str | None = None
    frames_received: int = Field(default=0, ge=0)
    frames_sampled: int = Field(default=0, ge=0)
    frames_analyzed: int = Field(default=0, ge=0)
    frames_accepted: int = Field(default=0, ge=0)
    frames_rejected: int = Field(default=0, ge=0)
    frames_dropped: int = Field(default=0, ge=0)
    processing_errors: int = Field(default=0, ge=0)
    latest_selection_reason: str | None = None
    latest_saved_frame_id: int | None = Field(default=None, ge=1)
    latest_saved_at: datetime | None = None
    latest_persistence_latency_ms: float | None = Field(default=None, ge=0)


class DashboardLiveOfferRequest(BaseModel):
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


class DashboardLiveOfferResponse(BaseModel):
    viewer_id: str
    session_id: str
    sdp: str
    type: Literal["answer"]
