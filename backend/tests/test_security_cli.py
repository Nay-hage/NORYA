import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from backend.scripts import norya_security


class SecurityCliTests(unittest.TestCase):
    def run_cli(self, argv, response):
        output = io.StringIO()
        with (
            patch.object(
                norya_security,
                "_request_json",
                return_value=response,
            ) as request,
            redirect_stdout(output),
        ):
            result = norya_security.main(argv)
        return result, output.getvalue(), request

    def test_generates_pairing_and_administrator_codes_without_secrets(self):
        response = {
            "pairing_code": "12345678",
            "expires_at": "2026-11-29T12:05:00Z",
        }
        for command, path in (
            ("pairing-code", "/api/v1/auth/pairing-codes"),
            (
                "administrator-code",
                "/api/v1/auth/dashboard-administrator-codes",
            ),
        ):
            with self.subTest(command=command):
                result, output, request = self.run_cli([command], response)
                self.assertEqual(result, 0)
                self.assertIn("12345678", output)
                self.assertIn("2026-11-29T12:05:00Z", output)
                self.assertNotIn("Authorization", output)
                request.assert_called_once_with("POST", path)

    def test_lists_devices_and_browsers_without_token_material(self):
        response = {
            "items": [
                {
                    "device_id": "11111111-1111-1111-1111-111111111111",
                    "device_name": "NORYA iPhone",
                    "credential_type": "device",
                    "expires_at": "2027-05-28T12:00:00Z",
                    "revoked_at": None,
                },
                {
                    "device_id": "22222222-2222-2222-2222-222222222222",
                    "device_name": "Safari",
                    "credential_type": "browser",
                    "expires_at": "2026-12-29T12:00:00Z",
                    "revoked_at": "2026-11-29T12:00:00Z",
                },
            ]
        }
        result, output, request = self.run_cli(["list"], response)

        self.assertEqual(result, 0)
        self.assertIn("device\t11111111", output)
        self.assertIn("browser\t22222222", output)
        self.assertIn("revoked", output)
        self.assertNotIn("token", output.lower())
        request.assert_called_once_with("GET", "/api/v1/auth/devices")

    def test_revokes_only_the_requested_identifier(self):
        credential_id = "11111111-1111-1111-1111-111111111111"
        response = {
            "device_id": credential_id,
            "revoked_at": "2026-11-29T12:00:00Z",
        }
        result, output, request = self.run_cli(
            ["revoke", credential_id],
            response,
        )

        self.assertEqual(result, 0)
        self.assertIn(credential_id, output)
        request.assert_called_once_with(
            "DELETE",
            f"/api/v1/auth/devices/{credential_id}",
        )


if __name__ == "__main__":
    unittest.main()
