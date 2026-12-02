import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BLUR_THRESHOLD = 100.0
# Focus evaluation is normalized to 720p's 1,280-pixel long edge so the same
# physical scene receives comparable measurements from 720p and 1080p video.
# The global Laplacian threshold is retained as one signal, not weakened.
FOCUS_EVALUATION_MAX_DIMENSION = 1280
FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD = 100.0
FOCUS_LOW_TEXTURE_MIN_STRUCTURAL_GRADIENT = 90.0
FOCUS_LOW_TEXTURE_MIN_STRUCTURE_FRACTION = 0.001
FOCUS_LOW_TEXTURE_MAX_STRUCTURE_FRACTION = 0.20
FOCUS_LOW_TEXTURE_MIN_RATIO = 2.0
FOCUS_DENSE_STRUCTURE_FRACTION = 0.70
LIVE_DIAGNOSTIC_HISTORY_SIZE = 32
LIVE_FRAME_DIAGNOSTIC_HISTORY_SIZE = int(
    os.getenv("LIVE_FRAME_DIAGNOSTIC_HISTORY_SIZE", "2048")
)
YOLO_CONFIDENCE_THRESHOLD = 0.5
OCR_LATIN_LANGUAGES = ["en", "fr"]
OCR_ARABIC_LANGUAGES = ["en", "ar"]
OCR_ARABIC_FALLBACK_CONFIDENCE = 0.5
OCR_GAMMA_TARGET_LUMINANCE = 105.0
OCR_DARK_LUMINANCE_THRESHOLD = 90.0
OCR_DARK_UNDEREXPOSED_FRACTION = 0.08
OCR_LOW_CONTRAST_THRESHOLD = 38.0
OCR_CLAHE_CLIP_LIMIT = 1.5
OCR_CLAHE_TILE_GRID_SIZE = (8, 8)
OCR_MAX_INPUT_DIMENSION = int(os.getenv("OCR_MAX_INPUT_DIMENSION", "640"))
FRAME_PHASH_DISTANCE_THRESHOLD = 20
FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE = int(
    os.getenv("FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE", "6")
)
FRAME_SHARPNESS_IMPROVEMENT_RATIO = 1.75
FRAME_SHARPNESS_IMPROVEMENT_MINIMUM = 75.0
FRAME_DUPLICATE_MAX_AGE_SECONDS = 30.0
FRAME_DUPLICATE_HARD_REFRESH_SECONDS = float(
    os.getenv("FRAME_DUPLICATE_HARD_REFRESH_SECONDS", "60.0")
)
FRAME_SCENE_HISTORY_SIZE = 8
FRAME_SCENE_HISTORY_MAX_AGE_SECONDS = 60.0
FRAME_OBJECT_MIN_CONFIDENCE = 0.65
FRAME_OBJECT_MIN_AREA_RATIO = 0.08
FRAME_OBJECT_MAX_AREA_RATIO = 0.85
FRAME_OCR_SIMILARITY_THRESHOLD = 0.55
FRAME_OCR_MIN_CONFIDENCE = 0.45
FRAME_OCR_STRONG_CHANGE_CONFIDENCE = 0.6
FRAME_OCR_CONFIDENCE_IMPROVEMENT = 0.25
FRAME_OCR_IMPROVEMENT_SIMILARITY = 0.9
COMPARE_SIZE = (320, 240)
EMBEDDING_MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIMENSIONS = 384
EMBEDDING_QUERY_PREFIX = "query: "
EMBEDDING_PASSAGE_PREFIX = "passage: "
AUTOMATIC_EMBEDDING_QUEUE_SIZE = int(
    os.getenv("AUTOMATIC_EMBEDDING_QUEUE_SIZE", "100")
)
# Compatibility default for existing diagnostics. Runtime selection is stored
# in privacy_settings and remains local Ollama until explicitly changed.
VISION_PROVIDER = "ollama"
VISION_MODEL_NAME = "qwen3-vl:4b-instruct-q4_K_M"
OLLAMA_TIMEOUT_SECONDS = 120.0
VISION_MAX_IMAGES = 3
VISION_RETRIEVAL_CANDIDATES = 6
VISION_TEMPORAL_SEMANTIC_CANDIDATES = int(
    os.getenv("VISION_TEMPORAL_SEMANTIC_CANDIDATES", "100")
)
VISION_TEMPORAL_MAX_IMAGES = 1
VISION_CONTEXT_SAFE_MAX_IMAGES = 2
VISION_MAX_IMAGE_BYTES = 5 * 1024 * 1024
VISION_MAX_QUESTION_LENGTH = 1000
FRAME_UPLOAD_MAX_BYTES = 10 * 1024 * 1024
LIVE_SESSION_TTL_SECONDS = int(
    os.getenv("LIVE_SESSION_TTL_SECONDS", "600")
)
LIVE_SESSION_CLEANUP_INTERVAL_SECONDS = int(
    os.getenv("LIVE_SESSION_CLEANUP_INTERVAL_SECONDS", "30")
)
LIVE_CONNECTION_RECOVERY_SECONDS = float(
    os.getenv("LIVE_CONNECTION_RECOVERY_SECONDS", "10.0")
)
LIVE_SESSION_TOMBSTONE_SECONDS = float(
    os.getenv("LIVE_SESSION_TOMBSTONE_SECONDS", "30.0")
)
LIVE_SESSION_TOMBSTONE_LIMIT = int(
    os.getenv("LIVE_SESSION_TOMBSTONE_LIMIT", "64")
)
LIVE_RUNTIME_DIAGNOSTIC_INTERVAL_SECONDS = float(
    os.getenv("LIVE_RUNTIME_DIAGNOSTIC_INTERVAL_SECONDS", "10.0")
)
LIVE_SNAPSHOT_EXECUTOR_WORKERS = int(
    os.getenv("LIVE_SNAPSHOT_EXECUTOR_WORKERS", "2")
)
LIVE_HISTORICAL_EXECUTOR_WORKERS = int(
    os.getenv("LIVE_HISTORICAL_EXECUTOR_WORKERS", "1")
)
LIVE_EMBEDDING_EXECUTOR_WORKERS = int(
    os.getenv("LIVE_EMBEDDING_EXECUTOR_WORKERS", "1")
)
LIVE_AI_EXECUTOR_WORKERS = int(
    os.getenv("LIVE_AI_EXECUTOR_WORKERS", "1")
)
LIVE_FRAME_SAMPLE_INTERVAL_SECONDS = float(
    os.getenv("LIVE_FRAME_SAMPLE_INTERVAL_SECONDS", "1.0")
)
LIVE_FRAME_QUEUE_SIZE = int(os.getenv("LIVE_FRAME_QUEUE_SIZE", "1"))
LIVE_HISTORICAL_PENDING_QUEUE_SIZE = int(
    os.getenv("LIVE_HISTORICAL_PENDING_QUEUE_SIZE", "2")
)
LIVE_JPEG_QUALITY = int(os.getenv("LIVE_JPEG_QUALITY", "95"))
LIVE_QUESTION_WAIT_SECONDS = float(
    os.getenv("LIVE_QUESTION_WAIT_SECONDS", "4.0")
)
LIVE_QUESTION_SNAPSHOT_MAX_AGE_SECONDS = float(
    os.getenv("LIVE_QUESTION_SNAPSHOT_MAX_AGE_SECONDS", "5.0")
)
LIVE_QUESTION_BURST_SAMPLE_INTERVAL_SECONDS = float(
    os.getenv("LIVE_QUESTION_BURST_SAMPLE_INTERVAL_SECONDS", "0.5")
)
LIVE_QUESTION_BURST_MAX_CANDIDATES = int(
    os.getenv("LIVE_QUESTION_BURST_MAX_CANDIDATES", "8")
)
LIVE_MAX_SDP_BYTES = 128 * 1024
LIVE_MAX_AUTHORIZATION_BYTES = 512
PRIVACY_ADMIN_TOKEN_MIN_BYTES = 32
BACKUP_MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
BACKUP_MAX_FILES = 10000
FACE_BLUR_INPUT_SIZE = 640
FACE_BLUR_CONFIDENCE_THRESHOLD = 0.50
FACE_BLUR_NMS_THRESHOLD = 0.40
FACE_BLUR_JPEG_QUALITY = 95
FACE_BLUR_MODEL_SHA256 = (
    "5e4447f50245bbd7966bd6c0fa52938c61474a04ec7def48753668a9d8b4ea3a"
)

if not 85 <= LIVE_JPEG_QUALITY <= 100:
    raise RuntimeError("Live JPEG quality must be between 85 and 100.")
if OCR_MAX_INPUT_DIMENSION <= 0:
    raise RuntimeError("OCR maximum input dimension must be positive.")
if LIVE_FRAME_DIAGNOSTIC_HISTORY_SIZE <= 0:
    raise RuntimeError("Live frame diagnostic history size must be positive.")
if LIVE_HISTORICAL_PENDING_QUEUE_SIZE < 2:
    raise RuntimeError("Historical pending queue size must be at least two.")
if not 0 <= FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE < FRAME_PHASH_DISTANCE_THRESHOLD:
    raise RuntimeError("Temporal similarity distance must be below the visual-change threshold.")
if not FRAME_DUPLICATE_MAX_AGE_SECONDS < FRAME_DUPLICATE_HARD_REFRESH_SECONDS:
    raise RuntimeError("The hard frame refresh deadline must exceed the soft refresh interval.")
if LIVE_SESSION_TOMBSTONE_SECONDS <= 0 or LIVE_SESSION_TOMBSTONE_LIMIT <= 0:
    raise RuntimeError("Live session tombstone limits must be positive.")
if LIVE_RUNTIME_DIAGNOSTIC_INTERVAL_SECONDS <= 0:
    raise RuntimeError("Live runtime diagnostic interval must be positive.")
if (
    LIVE_QUESTION_BURST_SAMPLE_INTERVAL_SECONDS <= 0
    or LIVE_QUESTION_BURST_MAX_CANDIDATES <= 0
):
    raise RuntimeError("Live question acquisition limits must be positive.")
if min(
    LIVE_SNAPSHOT_EXECUTOR_WORKERS,
    LIVE_HISTORICAL_EXECUTOR_WORKERS,
    LIVE_EMBEDDING_EXECUTOR_WORKERS,
    LIVE_AI_EXECUTOR_WORKERS,
) <= 0:
    raise RuntimeError("Live workload executor sizes must be positive.")

BACKEND_DIR = Path(__file__).resolve().parents[2]
APP_DIR = BACKEND_DIR / "app"
CAPTURED_FRAMES = BACKEND_DIR / "captured_frames"
YOLO_MODEL = BACKEND_DIR / "yolo11n.pt"
CAMERA_TEMPLATE = APP_DIR / "templates" / "camera.html"
DASHBOARD_TEMPLATE_DIR = APP_DIR / "templates"
DASHBOARD_STATIC_DIR = APP_DIR / "static"
ENV_FILE = BACKEND_DIR / ".env"
APP_TIMEZONE = ZoneInfo("Asia/Beirut")
LIVE_SESSION_DIAGNOSTICS_PATH = (
    Path.home()
    / "Library"
    / "Logs"
    / "NORYA"
    / "live_session_diagnostics.json"
)
LIVE_TRANSPORT_DIAGNOSTICS_PATH = (
    Path.home()
    / "Library"
    / "Logs"
    / "NORYA"
    / "live_transport_diagnostics.json"
)
LIVE_FRAME_DIAGNOSTICS_PATH = (
    Path.home()
    / "Library"
    / "Logs"
    / "NORYA"
    / "live_frame_diagnostics.json"
)

load_dotenv(ENV_FILE)

# A content-aware path admits structured WebRTC scenes that fall just below
# the global Laplacian threshold while still requiring multiple independent
# signs of usable focus. These values are intentionally configurable through
# backend/.env without weakening the global threshold.
FOCUS_STRUCTURED_MIN_NORMALIZED_LAPLACIAN = float(
    os.getenv("NORYA_FOCUS_STRUCTURED_MIN_NORMALIZED_LAPLACIAN", "80")
)
FOCUS_STRUCTURED_MIN_STRUCTURAL_GRADIENT = float(
    os.getenv("NORYA_FOCUS_STRUCTURED_MIN_STRUCTURAL_GRADIENT", "280")
)
FOCUS_STRUCTURED_MIN_RATIO = float(
    os.getenv("NORYA_FOCUS_STRUCTURED_MIN_RATIO", "3.5")
)
FOCUS_STRUCTURED_MIN_STRUCTURE_FRACTION = float(
    os.getenv("NORYA_FOCUS_STRUCTURED_MIN_STRUCTURE_FRACTION", "0.25")
)
FOCUS_STRUCTURED_MAX_STRUCTURE_FRACTION = float(
    os.getenv("NORYA_FOCUS_STRUCTURED_MAX_STRUCTURE_FRACTION", "0.70")
)
# This provisional policy applies only to session-local ephemeral live Q&A
# snapshots. Historical assessment, selection, and persistence do not read it.
LIVE_ACCESSIBILITY_MIN_NORMALIZED_LAPLACIAN = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_MIN_NORMALIZED_LAPLACIAN", "40")
)
LIVE_ACCESSIBILITY_MIN_STRUCTURAL_GRADIENT = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_MIN_STRUCTURAL_GRADIENT", "220")
)
LIVE_ACCESSIBILITY_MIN_FOCUS_RATIO = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_MIN_FOCUS_RATIO", "2.2")
)
LIVE_ACCESSIBILITY_MIN_STRUCTURE_FRACTION = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_MIN_STRUCTURE_FRACTION", "0.25")
)
LIVE_ACCESSIBILITY_MAX_STRUCTURE_FRACTION = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_MAX_STRUCTURE_FRACTION", "0.70")
)
LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES = int(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES", "2")
)
LIVE_ACCESSIBILITY_CONSECUTIVE_WINDOW_SECONDS = float(
    os.getenv("NORYA_LIVE_ACCESSIBILITY_CONSECUTIVE_WINDOW_SECONDS", "1.5")
)
if not (
    0
    <= FOCUS_STRUCTURED_MIN_NORMALIZED_LAPLACIAN
    < FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD
):
    raise RuntimeError("Structured-scene Laplacian threshold is invalid.")
if (
    FOCUS_STRUCTURED_MIN_STRUCTURAL_GRADIENT < 0
    or FOCUS_STRUCTURED_MIN_RATIO < 0
):
    raise RuntimeError("Structured-scene focus thresholds cannot be negative.")
if not (
    0
    <= FOCUS_STRUCTURED_MIN_STRUCTURE_FRACTION
    < FOCUS_STRUCTURED_MAX_STRUCTURE_FRACTION
    <= FOCUS_DENSE_STRUCTURE_FRACTION
):
    raise RuntimeError("Structured-scene fraction thresholds are invalid.")
if (
    LIVE_ACCESSIBILITY_MIN_NORMALIZED_LAPLACIAN < 0
    or LIVE_ACCESSIBILITY_MIN_STRUCTURAL_GRADIENT < 0
    or LIVE_ACCESSIBILITY_MIN_FOCUS_RATIO < 0
    or LIVE_ACCESSIBILITY_CONSECUTIVE_CANDIDATES < 2
    or LIVE_ACCESSIBILITY_CONSECUTIVE_WINDOW_SECONDS <= 0
):
    raise RuntimeError("Live accessibility focus thresholds are invalid.")
if not (
    0
    <= LIVE_ACCESSIBILITY_MIN_STRUCTURE_FRACTION
    < LIVE_ACCESSIBILITY_MAX_STRUCTURE_FRACTION
    <= FOCUS_DENSE_STRUCTURE_FRACTION
):
    raise RuntimeError(
        "Live accessibility structure-fraction bounds are invalid."
    )

DEVICE_AUTH_REQUIRED = os.getenv(
    "NORYA_DEVICE_AUTH_REQUIRED",
    "false",
).strip().lower() in {"1", "true", "yes", "on"}
DEVICE_CREDENTIAL_TTL_DAYS = int(
    os.getenv("NORYA_DEVICE_CREDENTIAL_TTL_DAYS", "180")
)
DEVICE_PAIRING_CODE_TTL_SECONDS = int(
    os.getenv("NORYA_DEVICE_PAIRING_CODE_TTL_SECONDS", "300")
)
DASHBOARD_AUTH_REQUIRED = os.getenv(
    "NORYA_DASHBOARD_AUTH_REQUIRED",
    "false",
).strip().lower() in {"1", "true", "yes", "on"}
DASHBOARD_BROWSER_SESSION_TTL_SECONDS = int(
    os.getenv("NORYA_DASHBOARD_SESSION_TTL_SECONDS", "2592000")
)
DASHBOARD_BROWSER_SESSION_MAX_ACTIVE = int(
    os.getenv("NORYA_DASHBOARD_SESSION_MAX_ACTIVE", "32")
)
DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS = int(
    os.getenv("NORYA_DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS", "1800")
)
DASHBOARD_ADMIN_CODE_TTL_SECONDS = int(
    os.getenv("NORYA_DASHBOARD_ADMIN_CODE_TTL_SECONDS", "300")
)
SECURITY_RATE_LIMITING_ENABLED = os.getenv(
    "NORYA_RATE_LIMITING_ENABLED",
    "true",
).strip().lower() in {"1", "true", "yes", "on"}
SECURITY_RATE_LIMIT_WINDOW_SECONDS = int(
    os.getenv("NORYA_RATE_LIMIT_WINDOW_SECONDS", "60")
)
SECURITY_QWEN_REQUESTS_PER_WINDOW = int(
    os.getenv("NORYA_QWEN_REQUESTS_PER_WINDOW", "30")
)
SECURITY_LIVE_SESSION_CREATIONS_PER_WINDOW = int(
    os.getenv("NORYA_LIVE_SESSION_CREATIONS_PER_WINDOW", "20")
)
SECURITY_FRAME_UPLOADS_PER_WINDOW = int(
    os.getenv("NORYA_FRAME_UPLOADS_PER_WINDOW", "90")
)
SECURITY_DASHBOARD_VIEWERS_PER_WINDOW = int(
    os.getenv("NORYA_DASHBOARD_VIEWERS_PER_WINDOW", "20")
)
SECURITY_PAIRING_CLAIMS_PER_WINDOW = int(
    os.getenv("NORYA_PAIRING_CLAIMS_PER_WINDOW", "10")
)
SECURITY_BACKUP_OPERATIONS_PER_WINDOW = int(
    os.getenv("NORYA_BACKUP_OPERATIONS_PER_WINDOW", "4")
)
SECURITY_RATE_LIMIT_MAX_IDENTITIES = int(
    os.getenv("NORYA_RATE_LIMIT_MAX_IDENTITIES", "1024")
)
SECURITY_TRUSTED_PROXY_IPS = frozenset(
    item.strip()
    for item in os.getenv(
        "NORYA_TRUSTED_PROXY_IPS",
        "127.0.0.1,::1",
    ).split(",")
    if item.strip()
)

if DEVICE_CREDENTIAL_TTL_DAYS <= 0:
    raise RuntimeError("Device credential lifetime must be positive.")
if DEVICE_PAIRING_CODE_TTL_SECONDS <= 0:
    raise RuntimeError("Device pairing code lifetime must be positive.")
if DASHBOARD_BROWSER_SESSION_TTL_SECONDS <= 0:
    raise RuntimeError("Dashboard browser session lifetime must be positive.")
if DASHBOARD_BROWSER_SESSION_MAX_ACTIVE <= 0:
    raise RuntimeError("Dashboard browser session capacity must be positive.")
if DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS <= 0:
    raise RuntimeError("Dashboard administrator elevation lifetime must be positive.")
if DASHBOARD_ADMIN_CODE_TTL_SECONDS <= 0:
    raise RuntimeError("Dashboard administrator code lifetime must be positive.")
if SECURITY_RATE_LIMIT_WINDOW_SECONDS <= 0:
    raise RuntimeError("Security rate-limit window must be positive.")
if SECURITY_RATE_LIMIT_MAX_IDENTITIES <= 0:
    raise RuntimeError("Security rate-limit identity bound must be positive.")
if any(
    value <= 0
    for value in (
        SECURITY_QWEN_REQUESTS_PER_WINDOW,
        SECURITY_LIVE_SESSION_CREATIONS_PER_WINDOW,
        SECURITY_FRAME_UPLOADS_PER_WINDOW,
        SECURITY_DASHBOARD_VIEWERS_PER_WINDOW,
        SECURITY_PAIRING_CLAIMS_PER_WINDOW,
        SECURITY_BACKUP_OPERATIONS_PER_WINDOW,
    )
):
    raise RuntimeError("Security endpoint rate limits must be positive.")

ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED = os.getenv(
    "NORYA_ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED",
    "true",
).strip().lower() in {"1", "true", "yes", "on"}
IMAGE_ENHANCEMENT_MIN_RECOVERABLE_SHARPNESS = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_MIN_RECOVERABLE_SHARPNESS", "15")
)
IMAGE_ENHANCEMENT_MILD_BLUR_SHARPNESS = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_MILD_BLUR_SHARPNESS", "75")
)
IMAGE_ENHANCEMENT_MIN_STRUCTURE_GRADIENT = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_MIN_STRUCTURE_GRADIENT", "10")
)
IMAGE_ENHANCEMENT_DARK_LUMINANCE = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_DARK_LUMINANCE", "55")
)
IMAGE_ENHANCEMENT_DARK_FRACTION = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_DARK_FRACTION", "0.30")
)
IMAGE_ENHANCEMENT_LOW_CONTRAST = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_LOW_CONTRAST", "22")
)
IMAGE_ENHANCEMENT_HIGH_NOISE = float(
    os.getenv("NORYA_IMAGE_ENHANCEMENT_HIGH_NOISE", "12")
)
if not (
    0 <= IMAGE_ENHANCEMENT_MIN_RECOVERABLE_SHARPNESS
    <= IMAGE_ENHANCEMENT_MILD_BLUR_SHARPNESS
    < BLUR_THRESHOLD
):
    raise RuntimeError("Adaptive image sharpness thresholds are invalid.")
if IMAGE_ENHANCEMENT_MIN_STRUCTURE_GRADIENT < 0:
    raise RuntimeError("Adaptive image gradient threshold cannot be negative.")
if not 0 <= IMAGE_ENHANCEMENT_DARK_LUMINANCE <= 255:
    raise RuntimeError("Adaptive image luminance threshold is invalid.")
if not 0 <= IMAGE_ENHANCEMENT_DARK_FRACTION <= 1:
    raise RuntimeError("Adaptive image underexposure fraction is invalid.")
if (
    IMAGE_ENHANCEMENT_LOW_CONTRAST < 0
    or IMAGE_ENHANCEMENT_HIGH_NOISE < 0
):
    raise RuntimeError("Adaptive image contrast/noise thresholds are invalid.")

_face_blur_model_override = os.getenv(
    "NORYA_FACE_BLUR_MODEL_PATH",
    "",
).strip()
FACE_BLUR_MODEL_PATH = Path(
    _face_blur_model_override
    or Path.home()
    / "Library"
    / "Application Support"
    / "NORYA"
    / "models"
    / "det_500m.onnx"
).expanduser()

PROACTIVE_PERSON_CONFIDENCE = float(
    os.getenv("NORYA_PROACTIVE_PERSON_CONFIDENCE", "0.60")
)
PROACTIVE_CHAIR_CONFIDENCE = float(
    os.getenv("NORYA_PROACTIVE_CHAIR_CONFIDENCE", "0.55")
)
PROACTIVE_VEHICLE_CONFIDENCE = float(
    os.getenv("NORYA_PROACTIVE_VEHICLE_CONFIDENCE", "0.60")
)
PROACTIVE_CONFIRMATION_FRAMES = int(
    os.getenv("NORYA_PROACTIVE_CONFIRMATION_FRAMES", "2")
)
PROACTIVE_WINDOW_FRAMES = int(
    os.getenv("NORYA_PROACTIVE_WINDOW_FRAMES", "3")
)
PROACTIVE_MAX_EVIDENCE_AGE_SECONDS = float(
    os.getenv("NORYA_PROACTIVE_MAX_EVIDENCE_AGE_SECONDS", "3")
)
PROACTIVE_EVENT_TTL_SECONDS = float(
    os.getenv("NORYA_PROACTIVE_EVENT_TTL_SECONDS", "3")
)
PROACTIVE_EVENT_QUEUE_SIZE = int(
    os.getenv("NORYA_PROACTIVE_EVENT_QUEUE_SIZE", "8")
)
PROACTIVE_COOLDOWN_SECONDS = float(
    os.getenv("NORYA_PROACTIVE_COOLDOWN_SECONDS", "12")
)
PROACTIVE_REARM_ABSENT_FRAMES = int(
    os.getenv("NORYA_PROACTIVE_REARM_ABSENT_FRAMES", "3")
)
PROACTIVE_POSITION_HYSTERESIS = float(
    os.getenv("NORYA_PROACTIVE_POSITION_HYSTERESIS", "0.05")
)
PROACTIVE_SCENE_CHANGE_PHASH_DISTANCE = int(
    os.getenv(
        "NORYA_PROACTIVE_SCENE_CHANGE_PHASH_DISTANCE",
        str(FRAME_PHASH_DISTANCE_THRESHOLD),
    )
)
PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS = float(
    os.getenv("NORYA_PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS", "20")
)

if not all(
    0.0 <= value <= 1.0
    for value in (
        PROACTIVE_PERSON_CONFIDENCE,
        PROACTIVE_CHAIR_CONFIDENCE,
        PROACTIVE_VEHICLE_CONFIDENCE,
    )
):
    raise RuntimeError(
        "Proactive observation confidence values must be between 0 and 1."
    )
if (
    PROACTIVE_WINDOW_FRAMES <= 0
    or PROACTIVE_CONFIRMATION_FRAMES <= 0
    or PROACTIVE_CONFIRMATION_FRAMES > PROACTIVE_WINDOW_FRAMES
):
    raise RuntimeError("Proactive observation confirmation settings are invalid.")
if PROACTIVE_REARM_ABSENT_FRAMES <= 0:
    raise RuntimeError("Proactive observation re-arm frames must be positive.")
if PROACTIVE_EVENT_QUEUE_SIZE <= 0:
    raise RuntimeError("Proactive observation event queue must be positive.")
if (
    PROACTIVE_MAX_EVIDENCE_AGE_SECONDS <= 0
    or PROACTIVE_EVENT_TTL_SECONDS <= 0
    or PROACTIVE_COOLDOWN_SECONDS < 0
    or PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS <= 0
):
    raise RuntimeError("Proactive observation timing settings are invalid.")
if not 0.0 <= PROACTIVE_POSITION_HYSTERESIS < (1.0 / 3.0):
    raise RuntimeError("Proactive observation position hysteresis is invalid.")
if PROACTIVE_SCENE_CHANGE_PHASH_DISTANCE < 0:
    raise RuntimeError("Proactive observation scene threshold cannot be negative.")

ADAPTIVE_OCR_PREPROCESSING_ENABLED = os.getenv(
    "NORYA_ADAPTIVE_OCR_PREPROCESSING_ENABLED",
    "false",
).strip().lower() in {"1", "true", "yes", "on"}
PRIVACY_ADMIN_TOKEN = os.getenv("NORYA_ADMIN_TOKEN", "")
AUTOMATIC_RETENTION_ENABLED = os.getenv(
    "NORYA_AUTOMATIC_RETENTION_ENABLED",
    "false",
).strip().lower() in {"1", "true", "yes", "on"}
AUTOMATIC_RETENTION_INTERVAL_SECONDS = int(
    os.getenv("NORYA_AUTOMATIC_RETENTION_INTERVAL_SECONDS", "3600")
)
if AUTOMATIC_RETENTION_INTERVAL_SECONDS <= 0:
    raise RuntimeError(
        "NORYA_AUTOMATIC_RETENTION_INTERVAL_SECONDS must be positive."
    )

VISION_MAX_CONCURRENT_INFERENCES = int(
    os.getenv("NORYA_VISION_MAX_CONCURRENT_INFERENCES", "1")
)
VISION_INFERENCE_MAX_WAITERS = int(
    os.getenv("NORYA_VISION_INFERENCE_MAX_WAITERS", "2")
)
VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS = float(
    os.getenv("NORYA_VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS", "15")
)
PERFORMANCE_TELEMETRY_ENABLED = os.getenv(
    "NORYA_PERFORMANCE_TELEMETRY_ENABLED",
    "true",
).strip().lower() in {"1", "true", "yes", "on"}
PERFORMANCE_TELEMETRY_BUFFER_SIZE = int(
    os.getenv("NORYA_PERFORMANCE_TELEMETRY_BUFFER_SIZE", "200")
)

if VISION_MAX_CONCURRENT_INFERENCES <= 0:
    raise RuntimeError(
        "NORYA_VISION_MAX_CONCURRENT_INFERENCES must be positive."
    )
if VISION_INFERENCE_MAX_WAITERS < 0:
    raise RuntimeError(
        "NORYA_VISION_INFERENCE_MAX_WAITERS cannot be negative."
    )
if VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS <= 0:
    raise RuntimeError(
        "NORYA_VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS must be positive."
    )
if PERFORMANCE_TELEMETRY_BUFFER_SIZE <= 0:
    raise RuntimeError(
        "NORYA_PERFORMANCE_TELEMETRY_BUFFER_SIZE must be positive."
    )

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
).rstrip("/")

# Optional OpenAI vision. Runtime selection and consent are stored in
# PostgreSQL; these values contain only server-side capability and workload
# limits. The API key must never be returned by an endpoint or logged.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
CLOUD_VISION_CONSENT_VERSION = "2026-11-30-v1"
CLOUD_VISION_DISCLOSURE = (
    "When OpenAI is explicitly selected, NORYA sends only the selected visual "
    "evidence, the question, capture times, and bounded advisory metadata to "
    "OpenAI for external processing. OpenAI's applicable API retention and "
    "abuse-monitoring policies apply. Local Qwen remains available separately. "
    "Consent can be withdrawn at any time and no cloud fallback is automatic."
)
OPENAI_VISION_MODEL = os.getenv(
    "NORYA_OPENAI_VISION_MODEL", "gpt-6.1-terra"
).strip()
OPENAI_VISION_TIMEOUT_SECONDS = float(
    os.getenv("NORYA_OPENAI_VISION_TIMEOUT_SECONDS", "45")
)
OPENAI_VISION_MAX_OUTPUT_TOKENS = int(
    os.getenv("NORYA_OPENAI_VISION_MAX_OUTPUT_TOKENS", "256")
)
OPENAI_VISION_MAX_IMAGES = int(
    os.getenv("NORYA_OPENAI_VISION_MAX_IMAGES", "2")
)
OPENAI_VISION_MAX_IMAGE_DIMENSION = int(
    os.getenv("NORYA_OPENAI_VISION_MAX_IMAGE_DIMENSION", "1280")
)
OPENAI_VISION_MAX_IMAGE_BYTES = int(
    os.getenv("NORYA_OPENAI_VISION_MAX_IMAGE_BYTES", str(3 * 1024 * 1024))
)
OPENAI_VISION_IMAGE_DETAIL = os.getenv(
    "NORYA_OPENAI_VISION_IMAGE_DETAIL", "high"
).strip().lower()
OPENAI_VISION_SEND_OCR_METADATA = os.getenv(
    "NORYA_OPENAI_VISION_SEND_OCR_METADATA", "false"
).strip().lower() in {"1", "true", "yes", "on"}
OPENAI_VISION_DAILY_REQUEST_LIMIT = int(
    os.getenv("NORYA_OPENAI_VISION_DAILY_REQUEST_LIMIT", "50")
)
OPENAI_VISION_MONTHLY_REQUEST_LIMIT = int(
    os.getenv("NORYA_OPENAI_VISION_MONTHLY_REQUEST_LIMIT", "500")
)
OPENAI_VISION_DAILY_SPEND_MICROUSD = int(
    os.getenv("NORYA_OPENAI_VISION_DAILY_SPEND_MICROUSD", "500000")
)
OPENAI_VISION_MONTHLY_SPEND_MICROUSD = int(
    os.getenv("NORYA_OPENAI_VISION_MONTHLY_SPEND_MICROUSD", "5000000")
)
OPENAI_VISION_RESERVATION_MICROUSD = int(
    os.getenv("NORYA_OPENAI_VISION_RESERVATION_MICROUSD", "50000")
)
OPENAI_VISION_INPUT_MICROUSD_PER_MILLION = int(
    os.getenv("NORYA_OPENAI_VISION_INPUT_MICROUSD_PER_MILLION", "1000000")
)
OPENAI_VISION_OUTPUT_MICROUSD_PER_MILLION = int(
    os.getenv("NORYA_OPENAI_VISION_OUTPUT_MICROUSD_PER_MILLION", "5000000")
)
OPENAI_VISION_RESERVATION_TTL_SECONDS = int(
    os.getenv("NORYA_OPENAI_VISION_RESERVATION_TTL_SECONDS", "180")
)

if not OPENAI_VISION_MODEL:
    raise RuntimeError("NORYA_OPENAI_VISION_MODEL cannot be empty.")
if OPENAI_VISION_TIMEOUT_SECONDS <= 0:
    raise RuntimeError("OpenAI vision timeout must be positive.")
if not 1 <= OPENAI_VISION_MAX_OUTPUT_TOKENS <= 1024:
    raise RuntimeError("OpenAI vision output token limit is invalid.")
if not 1 <= OPENAI_VISION_MAX_IMAGES <= VISION_MAX_IMAGES:
    raise RuntimeError("OpenAI vision image count is invalid.")
if OPENAI_VISION_MAX_IMAGE_DIMENSION <= 0 or OPENAI_VISION_MAX_IMAGE_BYTES <= 0:
    raise RuntimeError("OpenAI vision image limits must be positive.")
if OPENAI_VISION_IMAGE_DETAIL not in {"low", "high", "auto"}:
    raise RuntimeError("OpenAI vision detail must be low, high, or auto.")
if min(
    OPENAI_VISION_DAILY_REQUEST_LIMIT,
    OPENAI_VISION_MONTHLY_REQUEST_LIMIT,
    OPENAI_VISION_DAILY_SPEND_MICROUSD,
    OPENAI_VISION_MONTHLY_SPEND_MICROUSD,
    OPENAI_VISION_RESERVATION_MICROUSD,
    OPENAI_VISION_INPUT_MICROUSD_PER_MILLION,
    OPENAI_VISION_OUTPUT_MICROUSD_PER_MILLION,
    OPENAI_VISION_RESERVATION_TTL_SECONDS,
) <= 0:
    raise RuntimeError("OpenAI vision workload and spending limits must be positive.")


def parse_cors_allowed_origins(value):
    origins = tuple(
        origin.strip().rstrip("/")
        for origin in value.split(",")
        if origin.strip()
    )

    if "*" in origins:
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS must contain explicit origins, not '*'."
        )

    return origins


CORS_ALLOWED_ORIGINS = parse_cors_allowed_origins(
    os.getenv("CORS_ALLOWED_ORIGINS", "")
)


def required_environment(name):
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")

    return value


DATABASE_URL = URL.create(
    "postgresql+psycopg",
    username=required_environment("POSTGRES_USER"),
    password=required_environment("POSTGRES_PASSWORD"),
    host=required_environment("POSTGRES_HOST"),
    port=int(required_environment("POSTGRES_PORT")),
    database=required_environment("POSTGRES_DB"),
)
