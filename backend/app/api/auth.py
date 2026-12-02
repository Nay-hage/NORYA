import asyncio

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Header,
    HTTPException,
    Response,
    status,
)

from backend.app.core.security import (
    require_administrator,
    require_device_credential,
)
from backend.app.core.config import (
    DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS,
    DASHBOARD_AUTH_REQUIRED,
    DASHBOARD_BROWSER_SESSION_TTL_SECONDS,
)
from backend.app.schemas.auth import (
    BrowserAdministratorElevateRequest,
    BrowserLogoutResponse,
    BrowserPairingRequest,
    BrowserSessionResponse,
    DashboardAuthConfigurationResponse,
    DeviceCredentialIssuedResponse,
    DeviceCredentialResponse,
    DeviceCredentialsResponse,
    DeviceRevocationResponse,
    PairingChallengeResponse,
    PairingClaimRequest,
)
from backend.app.services.browser_sessions import (
    BROWSER_SESSION_COOKIE,
    CSRF_HEADER_NAME,
    BrowserAdministratorCodeInvalid,
    BrowserSessionCapacityExceeded,
    BrowserSessionCsrfInvalid,
    BrowserSessionError,
    BrowserSessionManager,
    get_browser_session_manager,
)
from backend.app.services.device_auth import (
    AuthenticatedDevice,
    DeviceAuthManager,
    DeviceCredentialNotFound,
    PairingCodeInvalid,
    get_device_auth_manager,
)


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
dashboard_auth_router = APIRouter(
    prefix="/api/v1/dashboard/auth",
    tags=["dashboard-authentication"],
)


@dashboard_auth_router.get(
    "/configuration",
    response_model=DashboardAuthConfigurationResponse,
)
async def dashboard_auth_configuration(response: Response):
    _no_store(response)
    return DashboardAuthConfigurationResponse(
        required=DASHBOARD_AUTH_REQUIRED,
        session_ttl_seconds=DASHBOARD_BROWSER_SESSION_TTL_SECONDS,
        administrator_elevation_ttl_seconds=(
            DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS
        ),
    )


async def _require_browser_session(
    session_token: str | None = Cookie(
        default=None,
        alias=BROWSER_SESSION_COOKIE,
    ),
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    if session_token is None:
        raise _browser_auth_error()
    try:
        return await asyncio.to_thread(
            session_manager.authenticate,
            session_token,
        )
    except BrowserSessionError as error:
        raise _browser_auth_error() from error


async def _require_browser_csrf_session(
    browser_session=Depends(_require_browser_session),
    csrf_token: str | None = Header(default=None, alias=CSRF_HEADER_NAME),
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    try:
        await asyncio.to_thread(
            session_manager.verify_csrf,
            browser_session,
            csrf_token,
        )
    except BrowserSessionCsrfInvalid as error:
        raise HTTPException(
            status_code=403,
            detail="The dashboard request could not be verified.",
            headers=_no_store_headers(),
        ) from error
    return browser_session


@router.post(
    "/pairing-codes",
    response_model=PairingChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_pairing_code(
    response: Response,
    _: bool = Depends(require_administrator),
    manager: DeviceAuthManager = Depends(get_device_auth_manager),
):
    challenge = await asyncio.to_thread(manager.create_pairing_challenge)
    _no_store(response)
    return PairingChallengeResponse(**challenge.__dict__)


@router.post(
    "/pairing-codes/claim",
    response_model=DeviceCredentialIssuedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def claim_pairing_code(
    request: PairingClaimRequest,
    response: Response,
    manager: DeviceAuthManager = Depends(get_device_auth_manager),
):
    try:
        issued = await asyncio.to_thread(
            manager.claim_pairing_code,
            request.pairing_code,
            request.device_name,
        )
    except PairingCodeInvalid as error:
        raise HTTPException(
            status_code=401,
            detail="The pairing code is invalid or expired.",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        ) from error
    _no_store(response)
    return DeviceCredentialIssuedResponse(**issued.__dict__)


@router.get("/device", response_model=DeviceCredentialResponse)
async def current_device(
    response: Response,
    device: AuthenticatedDevice = Depends(require_device_credential),
):
    _no_store(response)
    return DeviceCredentialResponse(
        device_id=device.device_id,
        device_name=device.device_name,
        permission=device.permission,
        credential_type=device.credential_type,
        created_at=device.created_at,
        expires_at=device.expires_at,
        revoked_at=None,
    )


@router.get("/devices", response_model=DeviceCredentialsResponse)
async def list_devices(
    response: Response,
    _: bool = Depends(require_administrator),
    manager: DeviceAuthManager = Depends(get_device_auth_manager),
):
    records = await asyncio.to_thread(manager.list_devices)
    _no_store(response)
    return DeviceCredentialsResponse(
        items=[_device_response(record) for record in records]
    )


@router.delete(
    "/devices/{device_id}",
    response_model=DeviceRevocationResponse,
)
async def revoke_device(
    device_id: str,
    response: Response,
    _: bool = Depends(require_administrator),
    manager: DeviceAuthManager = Depends(get_device_auth_manager),
):
    try:
        record = await asyncio.to_thread(manager.revoke, device_id)
    except DeviceCredentialNotFound as error:
        raise HTTPException(
            status_code=404,
            detail="Device credential not found.",
        ) from error
    _no_store(response)
    return DeviceRevocationResponse(
        device_id=record.id,
        revoked_at=record.revoked_at,
    )


@router.post(
    "/dashboard-administrator-codes",
    response_model=PairingChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_dashboard_administrator_code(
    response: Response,
    _: bool = Depends(require_administrator),
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    challenge = await asyncio.to_thread(
        session_manager.create_administrator_challenge
    )
    _no_store(response)
    return PairingChallengeResponse(**challenge.__dict__)


@dashboard_auth_router.post(
    "/pair",
    response_model=BrowserSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def pair_dashboard_browser(
    request: BrowserPairingRequest,
    response: Response,
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    """Exchange a one-time code for an opaque Secure browser cookie."""
    try:
        issued_device = await asyncio.to_thread(
            session_manager.claim_pairing_code,
            request.pairing_code,
            request.browser_name,
        )
        issued_session = await asyncio.to_thread(
            session_manager.create,
            issued_device.access_token,
        )
    except PairingCodeInvalid as error:
        raise _browser_auth_error(
            "The pairing code is invalid or expired."
        ) from error
    except BrowserSessionCapacityExceeded as error:
        raise HTTPException(
            status_code=503,
            detail="The dashboard session limit has been reached.",
            headers=_no_store_headers(),
        ) from error

    max_age = max(
        1,
        int(
            (
                issued_session.expires_at
                - issued_session.created_at
            ).total_seconds()
        ),
    )
    response.set_cookie(
        key=BROWSER_SESSION_COOKIE,
        value=issued_session.session_token,
        max_age=max_age,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    _no_store(response)
    return _browser_session_response(issued_session)


@dashboard_auth_router.get(
    "/session",
    response_model=BrowserSessionResponse,
)
async def current_dashboard_browser_session(
    response: Response,
    browser_session=Depends(_require_browser_session),
):
    _no_store(response)
    return _browser_session_response(browser_session)


@dashboard_auth_router.post(
    "/administrator",
    response_model=BrowserSessionResponse,
)
async def elevate_dashboard_administrator(
    request: BrowserAdministratorElevateRequest,
    response: Response,
    browser_session=Depends(_require_browser_csrf_session),
    session_token: str | None = Cookie(
        default=None,
        alias=BROWSER_SESSION_COOKIE,
    ),
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    del browser_session
    try:
        elevated = await asyncio.to_thread(
            session_manager.elevate_administrator,
            session_token,
            request.pairing_code,
        )
    except BrowserAdministratorCodeInvalid as error:
        raise _browser_auth_error(
            "The administrator pairing code is invalid or expired."
        ) from error
    _no_store(response)
    return _browser_session_response(elevated)


@dashboard_auth_router.post(
    "/logout",
    response_model=BrowserLogoutResponse,
)
async def logout_dashboard_browser(
    response: Response,
    browser_session=Depends(_require_browser_csrf_session),
    session_token: str | None = Cookie(
        default=None,
        alias=BROWSER_SESSION_COOKIE,
    ),
    session_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
):
    del browser_session
    if session_token is not None:
        await asyncio.to_thread(session_manager.terminate, session_token)
    response.delete_cookie(
        key=BROWSER_SESSION_COOKIE,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    _no_store(response)
    return BrowserLogoutResponse()


def _browser_session_response(session):
    return BrowserSessionResponse(
        device_id=session.device_id,
        device_name=session.device_name,
        permission=session.permission,
        csrf_token=session.csrf_token,
        created_at=session.created_at,
        expires_at=session.expires_at,
        administrator=session.administrator,
        administrator_expires_at=session.administrator_expires_at,
    )


def _browser_auth_error(detail="A valid dashboard session is required."):
    return HTTPException(
        status_code=401,
        detail=detail,
        headers=_no_store_headers(),
    )


def _device_response(record):
    return DeviceCredentialResponse(
        device_id=record.id,
        device_name=record.device_name,
        permission=record.permission,
        credential_type=record.credential_type,
        created_at=record.created_at,
        expires_at=record.expires_at,
        revoked_at=record.revoked_at,
    )


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _no_store_headers():
    return {
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
    }
    BrowserAdministratorCodeInvalid,
