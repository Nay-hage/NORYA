#!/usr/bin/env python3
"""Owner-local security administration for the NORYA backend.

The administrator credential is read from backend/.env and is sent only to
FastAPI over loopback. It is never printed or accepted as a command argument.
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import (  # noqa: E402
    PRIVACY_ADMIN_TOKEN,
    PRIVACY_ADMIN_TOKEN_MIN_BYTES,
)


LOOPBACK_API = "http://127.0.0.1:8000"


def _request_json(method, path):
    if len(PRIVACY_ADMIN_TOKEN.encode("utf-8")) < PRIVACY_ADMIN_TOKEN_MIN_BYTES:
        raise RuntimeError(
            "NORYA administration is unavailable because the server token "
            "is not configured."
        )
    request = Request(
        f"{LOOPBACK_API}{path}",
        data=b"" if method in {"POST", "DELETE"} else None,
        method=method,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {PRIVACY_ADMIN_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(
            f"NORYA rejected the administration request (HTTP {error.code})."
        ) from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError(
            "The local NORYA backend is unavailable on 127.0.0.1:8000."
        ) from error


def _pairing_code(path):
    payload = _request_json("POST", path)
    print(payload["pairing_code"])
    print(f"Expires: {payload['expires_at']}")


def _list_credentials():
    payload = _request_json("GET", "/api/v1/auth/devices")
    items = payload.get("items", [])
    if not items:
        print("No paired devices or trusted browsers.")
        return
    for item in items:
        status = "revoked" if item.get("revoked_at") else "active"
        print(
            "\t".join(
                (
                    item["credential_type"],
                    item["device_id"],
                    item["device_name"],
                    status,
                    f"expires={item['expires_at']}",
                )
            )
        )


def _revoke(credential_id):
    payload = _request_json(
        "DELETE",
        f"/api/v1/auth/devices/{credential_id}",
    )
    print(f"Revoked: {payload['device_id']}")
    print(f"At: {payload['revoked_at']}")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Manage local NORYA pairing and credentials safely."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "pairing-code",
        help="Generate a single-use device or browser pairing code.",
    )
    commands.add_parser(
        "administrator-code",
        help="Generate a single-use dashboard administrator elevation code.",
    )
    commands.add_parser(
        "list",
        help="List paired mobile devices and trusted browsers.",
    )
    revoke = commands.add_parser(
        "revoke",
        help="Revoke a paired device or trusted browser by identifier.",
    )
    revoke.add_argument("credential_id")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "pairing-code":
            _pairing_code("/api/v1/auth/pairing-codes")
        elif args.command == "administrator-code":
            _pairing_code("/api/v1/auth/dashboard-administrator-codes")
        elif args.command == "list":
            _list_credentials()
        elif args.command == "revoke":
            _revoke(args.credential_id)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
