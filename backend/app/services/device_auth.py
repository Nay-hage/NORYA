"""Short-lived local pairing and revocable ordinary-device credentials.

Pairing challenges and rate-limit state are intentionally in memory for the
single-process university deployment. Issued credential digests are persisted
in PostgreSQL; plaintext bearer credentials are returned once and never stored.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import RLock
from uuid import UUID, uuid4

from backend.app.core.config import (
    DEVICE_CREDENTIAL_TTL_DAYS,
    DEVICE_PAIRING_CODE_TTL_SECONDS,
)
from backend.app.database.device_credentials_repository import (
    DeviceCredentialRecord,
    DeviceCredentialStore,
)


DEVICE_TOKEN_PREFIX = "norya_device_v1"
BROWSER_TOKEN_PREFIX = "norya_browser_v2"
SUPPORTED_CREDENTIAL_TYPES = frozenset({"device", "browser"})
PAIRING_CODE_DIGITS = 8


class DeviceAuthenticationError(RuntimeError):
    pass


class PairingCodeInvalid(DeviceAuthenticationError):
    pass


class DeviceCredentialInvalid(DeviceAuthenticationError):
    pass


class DeviceCredentialRevoked(DeviceAuthenticationError):
    pass


class DeviceCredentialExpired(DeviceAuthenticationError):
    pass


class DeviceCredentialNotFound(DeviceAuthenticationError):
    pass


@dataclass(frozen=True)
class PairingChallenge:
    pairing_code: str
    expires_at: datetime


@dataclass(frozen=True)
class IssuedDeviceCredential:
    device_id: str
    device_name: str
    access_token: str
    permission: str
    credential_type: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class AuthenticatedDevice:
    device_id: str
    device_name: str
    permission: str
    credential_type: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class _PendingPairing:
    digest: bytes
    expires_at: datetime


class DeviceAuthManager:
    def __init__(
        self,
        *,
        store=None,
        pairing_ttl_seconds=DEVICE_PAIRING_CODE_TTL_SECONDS,
        credential_ttl_days=DEVICE_CREDENTIAL_TTL_DAYS,
        now=None,
    ):
        self._store = store or DeviceCredentialStore()
        self._pairing_ttl = timedelta(seconds=pairing_ttl_seconds)
        self._credential_ttl = timedelta(days=credential_ttl_days)
        self._now = now or (lambda: datetime.now(UTC))
        self._pairings = {}
        self._lock = RLock()

    def create_pairing_challenge(self):
        now = self._utc_now()
        with self._lock:
            self._remove_expired_pairings(now)
            for _ in range(20):
                code = f"{secrets.randbelow(10 ** PAIRING_CODE_DIGITS):08d}"
                digest = self._pairing_digest(code)
                if digest not in self._pairings:
                    break
            else:
                raise RuntimeError("Could not allocate a unique pairing code")

            expires_at = now + self._pairing_ttl
            self._pairings[digest] = _PendingPairing(
                digest=digest,
                expires_at=expires_at,
            )
        return PairingChallenge(code, expires_at)

    def claim_pairing_code(
        self,
        pairing_code,
        device_name,
        *,
        credential_type="device",
        credential_ttl=None,
    ):
        normalized_code = self._normalize_pairing_code(pairing_code)
        clean_name = " ".join(device_name.split())
        if not clean_name or len(clean_name) > 80:
            raise PairingCodeInvalid("The pairing request is invalid")
        if credential_type not in SUPPORTED_CREDENTIAL_TYPES:
            raise PairingCodeInvalid("The pairing request is invalid")

        now = self._utc_now()
        digest = self._pairing_digest(normalized_code)
        with self._lock:
            self._remove_expired_pairings(now)
            pending = self._pairings.get(digest)
            if pending is None or pending.expires_at <= now:
                raise PairingCodeInvalid("The pairing code is invalid or expired")

            device_id = str(uuid4())
            secret = secrets.token_urlsafe(32)
            prefix = (
                DEVICE_TOKEN_PREFIX
                if credential_type == "device"
                else BROWSER_TOKEN_PREFIX
            )
            access_token = f"{prefix}.{device_id}.{secret}"
            lifetime = credential_ttl or self._credential_ttl
            if lifetime <= timedelta(0):
                raise PairingCodeInvalid("The pairing request is invalid")
            expires_at = now + lifetime
            record = self._store.create(
                device_id=device_id,
                device_name=clean_name,
                token_digest=self._token_digest(secret),
                credential_type=credential_type,
                expires_at=expires_at,
            )
            self._pairings.pop(digest, None)
        return IssuedDeviceCredential(
            device_id=record.id,
            device_name=record.device_name,
            access_token=access_token,
            permission=record.permission,
            credential_type=record.credential_type,
            created_at=_as_utc(record.created_at),
            expires_at=_as_utc(record.expires_at),
        )

    def authenticate(self, access_token):
        return self._authenticate(access_token, expected_type="device")

    def authenticate_browser(self, access_token):
        return self._authenticate(access_token, expected_type="browser")

    def browser_csrf_token(self, access_token):
        _, secret = self._parse_access_token(
            access_token,
            expected_type="browser",
        )
        return hashlib.sha256(
            f"browser-csrf:{secret}".encode("ascii")
        ).hexdigest()

    def _authenticate(self, access_token, *, expected_type):
        device_id, secret = self._parse_access_token(
            access_token,
            expected_type=expected_type,
        )
        record = self._store.get(device_id)
        if record is None:
            raise DeviceCredentialInvalid("The device credential is invalid")

        supplied_digest = self._token_digest(secret)
        if not hmac.compare_digest(record.token_digest, supplied_digest):
            raise DeviceCredentialInvalid("The device credential is invalid")
        return self._validate_record(record, expected_type=expected_type)

    def authenticate_device_id(self, device_id, *, expected_type="device"):
        """Revalidate a persisted credential by its server-owned identifier."""
        record = self._store.get(device_id)
        if record is None:
            raise DeviceCredentialInvalid("The device credential is invalid")
        return self._validate_record(record, expected_type=expected_type)

    def _validate_record(self, record, *, expected_type):
        if record.permission != "application":
            raise DeviceCredentialInvalid("The device credential is invalid")
        if record.credential_type != expected_type:
            raise DeviceCredentialInvalid("The device credential is invalid")
        if record.revoked_at is not None:
            raise DeviceCredentialRevoked("The device credential was revoked")
        if _as_utc(record.expires_at) <= self._utc_now():
            raise DeviceCredentialExpired("The device credential expired")
        return _authenticated(record)

    def list_devices(self):
        return list(self._store.list())

    def active_count(self, credential_type):
        if credential_type not in SUPPORTED_CREDENTIAL_TYPES:
            raise ValueError("Unsupported credential type")
        now = self._utc_now()
        return sum(
            1
            for record in self._store.list()
            if record.credential_type == credential_type
            and record.revoked_at is None
            and _as_utc(record.expires_at) > now
        )

    def revoke(self, device_id):
        try:
            normalized = str(UUID(device_id))
        except (ValueError, TypeError) as error:
            raise DeviceCredentialNotFound("Device credential not found") from error
        record = self._store.revoke(normalized, self._utc_now())
        if record is None:
            raise DeviceCredentialNotFound("Device credential not found")
        return record

    def _remove_expired_pairings(self, now):
        expired = [
            digest
            for digest, pairing in self._pairings.items()
            if pairing.expires_at <= now
        ]
        for digest in expired:
            self._pairings.pop(digest, None)

    def _utc_now(self):
        return _as_utc(self._now())

    @staticmethod
    def _normalize_pairing_code(value):
        code = "".join(character for character in value if character.isdigit())
        if len(code) != PAIRING_CODE_DIGITS or not code.isascii():
            raise PairingCodeInvalid("The pairing code is invalid or expired")
        return code

    @staticmethod
    def _pairing_digest(code):
        return hashlib.sha256(f"pairing:{code}".encode("ascii")).digest()

    @staticmethod
    def _token_digest(secret):
        return hashlib.sha256(secret.encode("ascii")).hexdigest()

    @staticmethod
    def _parse_access_token(value, *, expected_type):
        if not isinstance(value, str) or len(value) > 512:
            raise DeviceCredentialInvalid("The device credential is invalid")
        prefix, separator, remainder = value.partition(".")
        device_id, separator_two, secret = remainder.partition(".")
        if (
            prefix
            != (
                DEVICE_TOKEN_PREFIX
                if expected_type == "device"
                else BROWSER_TOKEN_PREFIX
            )
            or separator != "."
            or separator_two != "."
            or not secret
            or len(secret) > 128
        ):
            raise DeviceCredentialInvalid("The device credential is invalid")
        try:
            normalized_id = str(UUID(device_id))
            secret.encode("ascii")
        except (ValueError, UnicodeEncodeError) as error:
            raise DeviceCredentialInvalid(
                "The device credential is invalid"
            ) from error
        return normalized_id, secret


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _authenticated(record: DeviceCredentialRecord):
    return AuthenticatedDevice(
        device_id=record.id,
        device_name=record.device_name,
        permission=record.permission,
        credential_type=record.credential_type,
        created_at=_as_utc(record.created_at),
        expires_at=_as_utc(record.expires_at),
    )


device_auth_manager = DeviceAuthManager()


def get_device_auth_manager():
    return device_auth_manager
