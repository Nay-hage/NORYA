"""Persistent trusted-browser credentials and short administrator elevation.

The Secure, HttpOnly browser cookie contains a 256-bit opaque credential whose
digest and revocation state are persisted in PostgreSQL. Ordinary dashboard
access therefore survives browser and backend restarts. Administrator
elevation is intentionally separate, short-lived, and process-local for the
single-worker local deployment.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import RLock

from backend.app.core.config import (
    DASHBOARD_ADMIN_CODE_TTL_SECONDS,
    DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS,
    DASHBOARD_BROWSER_SESSION_MAX_ACTIVE,
    DASHBOARD_BROWSER_SESSION_TTL_SECONDS,
)
from backend.app.services.device_auth import (
    DeviceAuthenticationError,
    get_device_auth_manager,
)


BROWSER_SESSION_COOKIE = "norya_dashboard_session"
CSRF_HEADER_NAME = "X-CSRF-Token"
PAIRING_CODE_DIGITS = 8


class BrowserSessionError(RuntimeError):
    pass


class BrowserSessionInvalid(BrowserSessionError):
    pass


class BrowserSessionExpired(BrowserSessionError):
    pass


class BrowserSessionCsrfInvalid(BrowserSessionError):
    pass


class BrowserSessionCapacityExceeded(BrowserSessionError):
    pass


class BrowserAdministratorCodeInvalid(BrowserSessionError):
    pass


@dataclass(frozen=True)
class BrowserSession:
    device_id: str
    device_name: str
    permission: str
    csrf_token: str
    created_at: datetime
    expires_at: datetime
    administrator: bool = False
    administrator_expires_at: datetime | None = None


@dataclass(frozen=True)
class IssuedBrowserSession(BrowserSession):
    session_token: str = ""


@dataclass(frozen=True)
class BrowserAdministratorChallenge:
    pairing_code: str
    expires_at: datetime


@dataclass(frozen=True)
class _PendingAdministratorCode:
    expires_at: datetime


class BrowserSessionManager:
    def __init__(
        self,
        *,
        device_auth_manager=None,
        session_ttl_seconds=DASHBOARD_BROWSER_SESSION_TTL_SECONDS,
        max_active_sessions=DASHBOARD_BROWSER_SESSION_MAX_ACTIVE,
        administrator_code_ttl_seconds=DASHBOARD_ADMIN_CODE_TTL_SECONDS,
        administrator_elevation_ttl_seconds=(
            DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS
        ),
        now=None,
    ):
        if session_ttl_seconds <= 0:
            raise ValueError("Browser credential lifetime must be positive")
        if max_active_sessions <= 0:
            raise ValueError("Browser credential capacity must be positive")
        if administrator_code_ttl_seconds <= 0:
            raise ValueError("Administrator code lifetime must be positive")
        if administrator_elevation_ttl_seconds <= 0:
            raise ValueError("Administrator elevation lifetime must be positive")
        self._device_auth = device_auth_manager or get_device_auth_manager()
        self._credential_ttl = timedelta(seconds=session_ttl_seconds)
        self._max_active_sessions = max_active_sessions
        self._administrator_code_ttl = timedelta(
            seconds=administrator_code_ttl_seconds
        )
        self._administrator_elevation_ttl = timedelta(
            seconds=administrator_elevation_ttl_seconds
        )
        self._now = now or (lambda: datetime.now(UTC))
        self._administrator_codes = {}
        self._administrator_elevations = {}
        self._lock = RLock()

    def claim_pairing_code(self, pairing_code, browser_name):
        """Consume a generic pairing code as a trusted browser credential."""
        with self._lock:
            if (
                self._device_auth.active_count("browser")
                >= self._max_active_sessions
            ):
                raise BrowserSessionCapacityExceeded(
                    "The trusted-browser limit has been reached"
                )
            return self._device_auth.claim_pairing_code(
                pairing_code,
                browser_name,
                credential_type="browser",
                credential_ttl=self._credential_ttl,
            )

    def create(self, session_token):
        session = self.authenticate(session_token)
        return IssuedBrowserSession(
            session_token=session_token,
            device_id=session.device_id,
            device_name=session.device_name,
            permission=session.permission,
            csrf_token=session.csrf_token,
            created_at=session.created_at,
            expires_at=session.expires_at,
            administrator=session.administrator,
            administrator_expires_at=session.administrator_expires_at,
        )

    def create_administrator_challenge(self):
        now = self._utc_now()
        with self._lock:
            self._remove_expired_locked(now)
            for _ in range(20):
                code = f"{secrets.randbelow(10 ** PAIRING_CODE_DIGITS):08d}"
                digest = _digest(f"administrator:{code}")
                if digest not in self._administrator_codes:
                    break
            else:
                raise RuntimeError(
                    "Could not allocate an administrator pairing code"
                )
            expires_at = now + self._administrator_code_ttl
            self._administrator_codes[digest] = (
                _PendingAdministratorCode(expires_at=expires_at)
            )
        return BrowserAdministratorChallenge(code, expires_at)

    def elevate_administrator(self, session_token, pairing_code):
        session = self.authenticate(session_token)
        code = self._normalize_pairing_code(pairing_code)
        digest = _digest(f"administrator:{code}")
        now = self._utc_now()
        with self._lock:
            self._remove_expired_locked(now)
            pending = self._administrator_codes.pop(digest, None)
            if pending is None or pending.expires_at <= now:
                raise BrowserAdministratorCodeInvalid(
                    "The administrator pairing code is invalid or expired"
                )
            self._administrator_elevations[session.device_id] = min(
                now + self._administrator_elevation_ttl,
                session.expires_at,
            )
        return self.authenticate(session_token)

    def authenticate(self, session_token):
        try:
            credential = self._device_auth.authenticate_browser(session_token)
            csrf_token = self._device_auth.browser_csrf_token(session_token)
        except DeviceAuthenticationError as error:
            raise BrowserSessionInvalid(
                "The browser credential is no longer authorized"
            ) from error

        now = self._utc_now()
        if credential.expires_at <= now:
            raise BrowserSessionExpired("The browser credential expired")
        with self._lock:
            self._remove_expired_locked(now)
            administrator_expires_at = self._administrator_elevations.get(
                credential.device_id
            )
        return BrowserSession(
            device_id=credential.device_id,
            device_name=credential.device_name,
            permission=credential.permission,
            csrf_token=csrf_token,
            created_at=credential.created_at,
            expires_at=credential.expires_at,
            administrator=administrator_expires_at is not None,
            administrator_expires_at=administrator_expires_at,
        )

    def verify_csrf(self, session, supplied_token):
        if not isinstance(supplied_token, str) or len(supplied_token) > 256:
            raise BrowserSessionCsrfInvalid("The CSRF token is invalid")
        try:
            supplied_bytes = supplied_token.encode("ascii")
        except UnicodeEncodeError as error:
            raise BrowserSessionCsrfInvalid(
                "The CSRF token is invalid"
            ) from error
        if not hmac.compare_digest(
            session.csrf_token.encode("ascii"), supplied_bytes
        ):
            raise BrowserSessionCsrfInvalid("The CSRF token is invalid")

    def terminate(self, session_token):
        try:
            session = self.authenticate(session_token)
        except BrowserSessionError:
            return False
        self._device_auth.revoke(session.device_id)
        with self._lock:
            self._administrator_elevations.pop(session.device_id, None)
        return True

    def active_count(self):
        return self._device_auth.active_count("browser")

    def _remove_expired_locked(self, now):
        expired_codes = [
            digest
            for digest, pending in self._administrator_codes.items()
            if pending.expires_at <= now
        ]
        for digest in expired_codes:
            self._administrator_codes.pop(digest, None)
        expired_elevations = [
            device_id
            for device_id, expires_at in self._administrator_elevations.items()
            if expires_at <= now
        ]
        for device_id in expired_elevations:
            self._administrator_elevations.pop(device_id, None)

    def _utc_now(self):
        value = self._now()
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @staticmethod
    def _normalize_pairing_code(value):
        if not isinstance(value, str):
            raise BrowserAdministratorCodeInvalid(
                "The administrator pairing code is invalid or expired"
            )
        code = "".join(character for character in value if character.isdigit())
        if len(code) != PAIRING_CODE_DIGITS or not code.isascii():
            raise BrowserAdministratorCodeInvalid(
                "The administrator pairing code is invalid or expired"
            )
        return code


def _digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


browser_session_manager = BrowserSessionManager()


def get_browser_session_manager():
    return browser_session_manager
