import asyncio
import ipaddress
import re
from dataclasses import dataclass

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from backend.app.core.config import (
    DASHBOARD_AUTH_REQUIRED,
    DEVICE_AUTH_REQUIRED,
    SECURITY_BACKUP_OPERATIONS_PER_WINDOW,
    SECURITY_DASHBOARD_VIEWERS_PER_WINDOW,
    SECURITY_FRAME_UPLOADS_PER_WINDOW,
    SECURITY_LIVE_SESSION_CREATIONS_PER_WINDOW,
    SECURITY_PAIRING_CLAIMS_PER_WINDOW,
    SECURITY_QWEN_REQUESTS_PER_WINDOW,
    SECURITY_RATE_LIMIT_WINDOW_SECONDS,
    SECURITY_RATE_LIMITING_ENABLED,
    SECURITY_TRUSTED_PROXY_IPS,
)
from backend.app.services.browser_sessions import (
    BROWSER_SESSION_COOKIE,
    CSRF_HEADER_NAME,
    BrowserSessionCsrfInvalid,
    BrowserSessionError,
    get_browser_session_manager,
)
from backend.app.core.security import (
    bearer_token,
    is_configured_administrator_token,
)
from backend.app.services.device_auth import (
    DeviceAuthenticationError,
    get_device_auth_manager,
)
from backend.app.services.rate_limiting import get_security_rate_limiter


_LIVE_ASK = re.compile(r"^/api/v1/live/sessions/[^/]+/ask$")
_DASHBOARD_VIEWER_CREATE = re.compile(
    r"^/api/v1/dashboard/live/sessions/[^/]+/viewers$"
)
_BACKUP_OPERATION = re.compile(
    r"^/api/v1/privacy/(?:backup(?:/validate)?|restore)$"
)


@dataclass(frozen=True)
class _RateSpec:
    bucket: str
    limit: int


class EssentialSecurityMiddleware:
    """Shared opt-in device authentication, rate limits and cache controls."""

    def __init__(
        self,
        app,
        *,
        device_auth_required=DEVICE_AUTH_REQUIRED,
        dashboard_auth_required=DASHBOARD_AUTH_REQUIRED,
        rate_limiting_enabled=SECURITY_RATE_LIMITING_ENABLED,
        auth_manager=None,
        browser_session_manager=None,
        rate_limiter=None,
        rate_limit_window_seconds=SECURITY_RATE_LIMIT_WINDOW_SECONDS,
        rate_limits=None,
        trusted_proxy_ips=SECURITY_TRUSTED_PROXY_IPS,
    ):
        self.app = app
        self.device_auth_required = device_auth_required
        self.dashboard_auth_required = dashboard_auth_required
        self.rate_limiting_enabled = rate_limiting_enabled
        self.auth_manager = auth_manager or get_device_auth_manager()
        self.browser_session_manager = (
            browser_session_manager or get_browser_session_manager()
        )
        self.rate_limiter = rate_limiter or get_security_rate_limiter()
        self.rate_limit_window_seconds = rate_limit_window_seconds
        self.rate_limits = {
            "qwen": SECURITY_QWEN_REQUESTS_PER_WINDOW,
            "live-session-create": SECURITY_LIVE_SESSION_CREATIONS_PER_WINDOW,
            "frame-upload": SECURITY_FRAME_UPLOADS_PER_WINDOW,
            "dashboard-viewer": SECURITY_DASHBOARD_VIEWERS_PER_WINDOW,
            "pairing-claim": SECURITY_PAIRING_CLAIMS_PER_WINDOW,
            "backup-operation": SECURITY_BACKUP_OPERATIONS_PER_WINDOW,
        }
        if rate_limits:
            self.rate_limits.update(rate_limits)
        self.trusted_proxy_ips = frozenset(trusted_proxy_ips)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        sensitive = _is_sensitive_path(path)
        headers = Headers(scope=scope)
        principal = None

        device_access_path = _requires_device_access(path, method)
        authentication_required = (
            self.device_auth_required or self.dashboard_auth_required
        ) and device_access_path
        session_token = Request(scope).cookies.get(BROWSER_SESSION_COOKIE)
        should_authenticate = authentication_required or (
            device_access_path and session_token is not None
        )
        if method != "OPTIONS" and should_authenticate:
            token = bearer_token(headers.get("authorization"))
            if authentication_required and is_configured_administrator_token(
                token
            ):
                principal = ("administrator", "administrator")
            elif authentication_required and token is not None:
                try:
                    device = await asyncio.to_thread(
                        self.auth_manager.authenticate,
                        token,
                    )
                except DeviceAuthenticationError:
                    await _security_error(
                        scope,
                        receive,
                        send,
                        401,
                        "A valid paired-device credential is required.",
                        authenticate=True,
                    )
                    return
                principal = ("device", device.device_id)
            else:
                if session_token is None:
                    await _security_error(
                        scope,
                        receive,
                        send,
                        401,
                        "A valid paired-device or dashboard session is required.",
                        authenticate=True,
                    )
                    return
                try:
                    browser_session = await asyncio.to_thread(
                        self.browser_session_manager.authenticate,
                        session_token,
                    )
                except BrowserSessionError:
                    await _security_error(
                        scope,
                        receive,
                        send,
                        401,
                        "A valid paired-device or dashboard session is required.",
                        authenticate=True,
                        clear_browser_session=True,
                    )
                    return
                principal_kind = (
                    "administrator-browser"
                    if browser_session.administrator
                    else "browser"
                )
                principal = (principal_kind, browser_session.device_id)
                if method not in {"GET", "HEAD", "OPTIONS"}:
                    try:
                        await asyncio.to_thread(
                            self.browser_session_manager.verify_csrf,
                            browser_session,
                            headers.get(CSRF_HEADER_NAME),
                        )
                    except BrowserSessionCsrfInvalid:
                        await _security_error(
                            scope,
                            receive,
                            send,
                            403,
                            "The dashboard request could not be verified.",
                        )
                        return

        rate_spec = _rate_spec(path, method, self.rate_limits)
        if (
            method != "OPTIONS"
            and self.rate_limiting_enabled
            and rate_spec is not None
        ):
            identity = (
                f"{principal[0]}:{principal[1]}"
                if principal is not None
                else _client_identity(scope, headers, self.trusted_proxy_ips)
            )
            decision = await self.rate_limiter.check(
                rate_spec.bucket,
                identity,
                limit=rate_spec.limit,
                window_seconds=self.rate_limit_window_seconds,
            )
            if not decision.allowed:
                await _security_error(
                    scope,
                    receive,
                    send,
                    429,
                    "Too many requests. Please try again later.",
                    retry_after=decision.retry_after_seconds,
                )
                return

        if principal is not None:
            scope.setdefault("state", {})["security_principal"] = {
                "kind": principal[0],
                "identifier": principal[1],
            }

        async def secure_send(message):
            if sensitive and message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["Cache-Control"] = "no-store"
                response_headers["Pragma"] = "no-cache"
                response_headers["Expires"] = "0"
            await send(message)

        await self.app(scope, receive, secure_send)


def _requires_device_access(path, method):
    if path.startswith("/api/v1/dashboard/auth/"):
        return False
    if path in {"/ask", "/search", "/upload-frame", "/camera"}:
        return True
    if path == "/api/v1/live/sessions":
        return method == "POST"
    if path.startswith("/api/v1/live/"):
        return False
    if path == "/dashboard":
        return False
    if path.startswith("/api/v1/dashboard/"):
        return True
    if path == "/api/v1/privacy" or path.startswith("/api/v1/privacy/"):
        return True
    if path == "/api/v1/vision-provider":
        return True
    return False


def _is_sensitive_path(path):
    return (
        path in {"/ask", "/search", "/upload-frame", "/camera", "/dashboard"}
        or path.startswith("/api/v1/dashboard/")
        or path.startswith("/api/v1/live/")
        or path == "/api/v1/live/sessions"
        or path == "/api/v1/privacy"
        or path.startswith("/api/v1/privacy/")
        or path == "/api/v1/vision-provider"
        or path.startswith("/api/v1/auth/")
    )


def _rate_spec(path, method, limits):
    if method == "POST" and (path == "/ask" or _LIVE_ASK.fullmatch(path)):
        return _RateSpec("qwen", limits["qwen"])
    if method == "POST" and path == "/api/v1/live/sessions":
        return _RateSpec(
            "live-session-create",
            limits["live-session-create"],
        )
    if method == "POST" and path == "/upload-frame":
        return _RateSpec("frame-upload", limits["frame-upload"])
    if method == "POST" and _DASHBOARD_VIEWER_CREATE.fullmatch(path):
        return _RateSpec(
            "dashboard-viewer",
            limits["dashboard-viewer"],
        )
    if method == "POST" and path in {
        "/api/v1/auth/pairing-codes/claim",
        "/api/v1/dashboard/auth/pair",
        "/api/v1/dashboard/auth/administrator",
    }:
        return _RateSpec(
            "pairing-claim",
            limits["pairing-claim"],
        )
    if method == "POST" and _BACKUP_OPERATION.fullmatch(path):
        return _RateSpec(
            "backup-operation",
            limits["backup-operation"],
        )
    return None


def _client_identity(scope, headers, trusted_proxy_ips):
    client = scope.get("client")
    peer = client[0] if client else "unknown"
    forwarded = headers.get("x-forwarded-for")
    if peer in trusted_proxy_ips and forwarded:
        candidate = forwarded.split(",", 1)[0].strip()
        try:
            return f"ip:{ipaddress.ip_address(candidate).compressed}"
        except ValueError:
            pass
    try:
        return f"ip:{ipaddress.ip_address(peer).compressed}"
    except ValueError:
        return "ip:unknown"


async def _security_error(
    scope,
    receive,
    send,
    status_code,
    detail,
    *,
    authenticate=False,
    retry_after=None,
    clear_browser_session=False,
):
    headers = {
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
    }
    if authenticate:
        headers["WWW-Authenticate"] = "Bearer"
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    response = JSONResponse(
        {"detail": detail},
        status_code=status_code,
        headers=headers,
    )
    if clear_browser_session:
        response.delete_cookie(
            key=BROWSER_SESSION_COOKIE,
            path="/",
            secure=True,
            httponly=True,
            samesite="strict",
        )
    await response(scope, receive, send)
