import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.config import parse_cors_allowed_origins
from backend.app.main import configure_cors


FLUTTER_ORIGIN = "http://127.0.0.1:7357"


def make_client(allowed_origins):
    application = FastAPI()
    configure_cors(application, allowed_origins)

    @application.get("/")
    def health():
        return {"message": "ok"}

    @application.post("/ask")
    def ask():
        return {"answer": "ok"}

    return TestClient(application)


class CorsTests(unittest.TestCase):
    def test_cors_allows_only_configured_flutter_origin(self):
        client = make_client((FLUTTER_ORIGIN,))

        allowed = client.get("/", headers={"Origin": FLUTTER_ORIGIN})
        rejected = client.get(
            "/", headers={"Origin": "http://malicious.example"}
        )

        self.assertEqual(
            allowed.headers["access-control-allow-origin"],
            FLUTTER_ORIGIN,
        )
        self.assertNotIn("access-control-allow-origin", rejected.headers)

    def test_cors_accepts_flutter_ask_preflight(self):
        client = make_client((FLUTTER_ORIGIN,))

        response = client.options(
            "/ask",
            headers={
                "Origin": FLUTTER_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            FLUTTER_ORIGIN,
        )
        self.assertIn("POST", response.headers["access-control-allow-methods"])
        self.assertIn(
            "DELETE", response.headers["access-control-allow-methods"]
        )
        self.assertIn("PUT", response.headers["access-control-allow-methods"])
        self.assertIn(
            "content-type",
            response.headers["access-control-allow-headers"].lower(),
        )
        self.assertIn(
            "authorization",
            response.headers["access-control-allow-headers"].lower(),
        )

    def test_cors_configuration_rejects_wildcard(self):
        with self.assertRaisesRegex(RuntimeError, "explicit origins"):
            parse_cors_allowed_origins("*")
