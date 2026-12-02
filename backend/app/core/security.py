import asyncio
import hmac

from fastapi import Depends, Header, HTTPException, Request

from backend.app.core.config import (
    LIVE_MAX_AUTHORIZATION_BYTES,
    PRIVACY_ADMIN_TOKEN,
    PRIVACY_ADMIN_TOKEN_MIN_BYTES,
)
from backend.app.services.device_auth import (
    DeviceAuthenticationError,
    DeviceAuthManager,
    get_device_auth_manager,
)


def bearer_token(authorization):
    if authorization is None or len(authorization.encode("utf-8")) > (
        LIVE_MAX_AUTHORIZATION_BYTES
    ):
        return None
    scheme, separator, supplied = authorization.partition(" ")
    if separator != " " or scheme.lower() != "bearer" or not supplied:
        return None
    return supplied


def is_configured_administrator_token(token):
    configured = PRIVACY_ADMIN_TOKEN.encode("utf-8")
    if len(configured) < PRIVACY_ADMIN_TOKEN_MIN_BYTES or token is None:
        return False
    return hmac.compare_digest(token.encode("utf-8"), configured)


def require_privacy_admin(
    request: Request,
    authorization: str | None = Header(default=None),
):
    principal = getattr(request.state, "security_principal", None)
    if (
        isinstance(principal, dict)
        and principal.get("kind") == "administrator-browser"
    ):
        return True

    configured = PRIVACY_ADMIN_TOKEN.encode("utf-8")
    if len(configured) < PRIVACY_ADMIN_TOKEN_MIN_BYTES:
        raise HTTPException(
            status_code=503,
            detail="Privacy administration is disabled until a strong server token is configured.",
        )

    supplied = bearer_token(authorization)
    if supplied is None:
        raise HTTPException(status_code=401, detail="Administrator authorization is required.")

    if not hmac.compare_digest(supplied.encode("utf-8"), configured):
        raise HTTPException(status_code=403, detail="Administrator authorization was rejected.")

    return True


require_administrator = require_privacy_admin


async def require_device_credential(
    authorization: str | None = Header(default=None),
    manager: DeviceAuthManager = Depends(get_device_auth_manager),
):
    token = bearer_token(authorization)
    if token is None:
        raise _device_unauthorized()
    try:
        return await asyncio.to_thread(manager.authenticate, token)
    except DeviceAuthenticationError as error:
        raise _device_unauthorized() from error


def _device_unauthorized():
    return HTTPException(
        status_code=401,
        detail="A valid paired-device credential is required.",
        headers={
            "WWW-Authenticate": "Bearer",
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )
