import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from backend.app.database.device_credentials_repository import (
    DeviceCredentialRecord,
)
from backend.app.services.device_auth import (
    DeviceAuthManager,
    DeviceCredentialExpired,
    DeviceCredentialInvalid,
    DeviceCredentialRevoked,
    PairingCodeInvalid,
)


class MemoryCredentialStore:
    def __init__(self, now):
        self.now = now
        self.records = {}

    def create(
        self,
        *,
        device_id,
        device_name,
        token_digest,
        credential_type,
        expires_at,
    ):
        record = DeviceCredentialRecord(
            id=device_id,
            device_name=device_name,
            token_digest=token_digest,
            permission="application",
            credential_type=credential_type,
            created_at=self.now(),
            expires_at=expires_at,
            revoked_at=None,
        )
        self.records[device_id] = record
        return record

    def get(self, device_id):
        return self.records.get(device_id)

    def list(self):
        return list(self.records.values())

    def revoke(self, device_id, revoked_at):
        record = self.records.get(device_id)
        if record is None:
            return None
        if record.revoked_at is None:
            record = replace(record, revoked_at=revoked_at)
            self.records[device_id] = record
        return record


class DeviceAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.current_time = datetime(2026, 11, 28, 20, 0, tzinfo=UTC)
        self.store = MemoryCredentialStore(lambda: self.current_time)
        self.manager = DeviceAuthManager(
            store=self.store,
            pairing_ttl_seconds=60,
            credential_ttl_days=30,
            now=lambda: self.current_time,
        )

    def pair(self, name="NORYA iPhone"):
        challenge = self.manager.create_pairing_challenge()
        issued = self.manager.claim_pairing_code(
            challenge.pairing_code,
            name,
        )
        return challenge, issued

    def test_pairing_issues_one_time_revocable_credential_without_storing_secret(self):
        challenge, issued = self.pair()

        self.assertEqual(len(challenge.pairing_code), 8)
        self.assertTrue(challenge.pairing_code.isascii())
        self.assertTrue(challenge.pairing_code.isdigit())
        self.assertTrue(issued.access_token.startswith("norya_device_v1."))
        stored = self.store.records[issued.device_id]
        self.assertEqual(len(stored.token_digest), 64)
        self.assertNotIn(issued.access_token, stored.token_digest)

        authenticated = self.manager.authenticate(issued.access_token)
        self.assertEqual(authenticated.device_id, issued.device_id)
        self.assertEqual(authenticated.permission, "application")
        self.assertEqual(authenticated.credential_type, "device")

        with self.assertRaises(PairingCodeInvalid):
            self.manager.claim_pairing_code(
                challenge.pairing_code,
                "Second device",
            )

    def test_invalid_and_expired_pairing_codes_are_rejected(self):
        with self.assertRaises(PairingCodeInvalid):
            self.manager.claim_pairing_code("0000-0000", "Unknown")

        challenge = self.manager.create_pairing_challenge()
        self.current_time += timedelta(seconds=61)
        with self.assertRaises(PairingCodeInvalid):
            self.manager.claim_pairing_code(
                challenge.pairing_code,
                "Expired",
            )

    def test_invalid_revoked_and_expired_device_credentials_are_rejected(self):
        _, issued = self.pair()
        with self.assertRaises(DeviceCredentialInvalid):
            self.manager.authenticate(issued.access_token + "changed")

        self.manager.revoke(issued.device_id)
        with self.assertRaises(DeviceCredentialRevoked):
            self.manager.authenticate(issued.access_token)

        _, expiring = self.pair("Short lived")
        self.current_time += timedelta(days=31)
        with self.assertRaises(DeviceCredentialExpired):
            self.manager.authenticate(expiring.access_token)

    def test_device_listing_never_contains_plaintext_access_tokens(self):
        _, issued = self.pair()
        listed = self.manager.list_devices()

        self.assertEqual([item.id for item in listed], [issued.device_id])
        self.assertFalse(hasattr(listed[0], "access_token"))
        self.assertNotEqual(listed[0].token_digest, issued.access_token)

    def test_browser_credentials_are_separate_and_use_independent_lifetime(self):
        challenge = self.manager.create_pairing_challenge()
        issued = self.manager.claim_pairing_code(
            challenge.pairing_code,
            "NORYA Safari",
            credential_type="browser",
            credential_ttl=timedelta(days=7),
        )

        self.assertTrue(issued.access_token.startswith("norya_browser_v2."))
        self.assertEqual(issued.credential_type, "browser")
        authenticated = self.manager.authenticate_browser(issued.access_token)
        self.assertEqual(authenticated.credential_type, "browser")
        self.assertEqual(issued.expires_at, self.current_time + timedelta(days=7))
        self.assertEqual(
            self.manager.browser_csrf_token(issued.access_token),
            self.manager.browser_csrf_token(issued.access_token),
        )
        with self.assertRaises(DeviceCredentialInvalid):
            self.manager.authenticate(issued.access_token)


if __name__ == "__main__":
    unittest.main()
