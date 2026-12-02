from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from backend.app.database.models import DeviceCredential
from backend.app.database.session import session_scope


class DeviceCredentialStore:
    """PostgreSQL persistence for revocable ordinary-device credentials."""

    def create(
        self,
        *,
        device_id,
        device_name,
        token_digest,
        credential_type,
        expires_at,
    ):
        with session_scope() as session:
            credential = DeviceCredential(
                id=device_id,
                device_name=device_name,
                token_digest=token_digest,
                credential_type=credential_type,
                expires_at=expires_at,
            )
            session.add(credential)
            session.flush()
            return _snapshot(credential)

    def get(self, device_id):
        with session_scope() as session:
            credential = session.get(DeviceCredential, device_id)
            return _snapshot(credential) if credential is not None else None

    def list(self):
        with session_scope() as session:
            credentials = session.scalars(
                select(DeviceCredential).order_by(
                    DeviceCredential.created_at.desc(),
                    DeviceCredential.id,
                )
            )
            return [_snapshot(item) for item in credentials]

    def revoke(self, device_id, revoked_at):
        with session_scope() as session:
            credential = session.get(DeviceCredential, device_id)
            if credential is None:
                return None
            if credential.revoked_at is None:
                credential.revoked_at = revoked_at
                session.flush()
            return _snapshot(credential)


def _snapshot(credential):
    return DeviceCredentialRecord(
        id=credential.id,
        device_name=credential.device_name,
        token_digest=credential.token_digest,
        permission=credential.permission,
        credential_type=credential.credential_type,
        created_at=credential.created_at,
        expires_at=credential.expires_at,
        revoked_at=credential.revoked_at,
    )


@dataclass(frozen=True)
class DeviceCredentialRecord:
    id: str
    device_name: str
    token_digest: str
    permission: str
    credential_type: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
