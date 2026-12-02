import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from backend.app.core.config import (
    OLLAMA_BASE_URL,
    VISION_MODEL_NAME,
    VISION_PROVIDER,
)
from backend.app.database.repository import get_dashboard_overview


def get_ai_service_status(timeout_seconds=2.0):
    request = Request(
        f"{OLLAMA_BASE_URL}/api/tags",
        headers={"Accept": "application/json"},
        method="GET",
    )
    status = "unavailable"
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        model_names = {
            model.get("name")
            for model in payload.get("models", [])
            if isinstance(model, dict)
        }
        status = (
            "available"
            if VISION_MODEL_NAME in model_names
            else "model_missing"
        )
    except (HTTPError, URLError, OSError, ValueError, json.JSONDecodeError):
        status = "unavailable"

    return {
        "status": status,
        "provider": VISION_PROVIDER,
        "model": VISION_MODEL_NAME,
    }


def build_dashboard_overview():
    try:
        overview = get_dashboard_overview()
        database_status = "available"
    except Exception:
        overview = {
            "total_frames": 0,
            "total_detections": 0,
            "distinct_objects": 0,
            "recent_captures": 0,
            "latest_capture": None,
        }
        database_status = "unavailable"

    latest_capture = overview["latest_capture"]
    return {
        **overview,
        "latest_capture": (
            latest_capture.isoformat() if latest_capture is not None else None
        ),
        "database_status": database_status,
        "ai_service": get_ai_service_status(),
    }
