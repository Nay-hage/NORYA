from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.security import require_privacy_admin
from backend.app.schemas.vision_provider import (
    VisionProviderSettingsResponse,
    VisionProviderSettingsUpdate,
)
from backend.app.services.vision_provider_selection import (
    VisionProviderSelectionError,
    read_vision_provider_settings,
    update_vision_provider_settings,
)


router = APIRouter(prefix="/api/v1/vision-provider", tags=["vision-provider"])


@router.get("", response_model=VisionProviderSettingsResponse)
def provider_settings(_: bool = Depends(require_privacy_admin)):
    return read_vision_provider_settings()


@router.put("", response_model=VisionProviderSettingsResponse)
def change_provider_settings(
    request: VisionProviderSettingsUpdate,
    _: bool = Depends(require_privacy_admin),
):
    try:
        return update_vision_provider_settings(
            request.provider,
            request.cloud_vision_consent,
        )
    except VisionProviderSelectionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
