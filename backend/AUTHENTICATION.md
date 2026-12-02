# NORYA local authentication contract

NORYA separates ordinary paired-device access from administrator authority.
The administrator bearer token is server configuration and must never be sent
to the Flutter application or stored by dashboard JavaScript.

Device authentication is deliberately disabled by default during the client
transition. Set `NORYA_DEVICE_AUTH_REQUIRED=true` only after both clients send
their device credential on every protected request and physical HTTPS testing
has passed. Rate limiting and sensitive-response `no-store` headers are
independent of that activation flag.

## Pairing flow

1. An administrator calls `POST /api/v1/auth/pairing-codes` with the existing
   administrator bearer credential. The response contains an eight-digit,
   single-use pairing code valid for five minutes by default.
2. The user enters that code on the intended device. The device calls
   `POST /api/v1/auth/pairing-codes/claim` with:

   ```json
   {"pairing_code":"12345678","device_name":"NORYA iPhone"}
   ```

3. The successful response contains the ordinary device bearer credential
   once. Flutter must store it in the iOS Keychain, never SharedPreferences.
4. The device sends `Authorization: Bearer <device credential>` to protected
   application endpoints. It can verify itself with `GET /api/v1/auth/device`.
5. An administrator can list credential metadata with
   `GET /api/v1/auth/devices` and revoke one credential with
   `DELETE /api/v1/auth/devices/{device_id}`. Revocation is effective on the
   next request.

Only a SHA-256 digest of each 256-bit random credential secret is stored.
Records are explicitly typed as `device` or `browser`; a browser cookie cannot
be replayed as a mobile bearer credential. Pairing codes exist only in the
single backend process and disappear on restart.

## Owner-local administration CLI

The CLI works without Codex and communicates only with the persistent backend
over `127.0.0.1`. It reads the administrator token from the untracked
`backend/.env`, never from a command-line argument and never prints it:

```bash
.venv/bin/python backend/scripts/norya_security.py pairing-code
.venv/bin/python backend/scripts/norya_security.py administrator-code
.venv/bin/python backend/scripts/norya_security.py list
.venv/bin/python backend/scripts/norya_security.py revoke <credential-id>
```

The ordinary pairing code is single-use and can be claimed by either one
mobile device or one trusted browser. Administrator codes are separate,
single-use, and can elevate only an already paired browser.

## Permission boundary

When mandatory device authentication is enabled, paired devices can access:

- stored-image search and historical `/ask`;
- frame upload and the camera page;
- dashboard overview, stored frames and live-view signaling;
- privacy preference reads; and
- creation of a new live session.

Established live sessions continue using their existing session-specific
bearer token. A device credential cannot authorize privacy changes, deletion,
retention execution, backup/restore, Q&A-history administration or device
management. Those operations require either the administrator bearer through
a trusted non-browser client or a separately elevated browser session.

The HTML dashboard cannot be switched to mandatory authentication until its
client integration supplies an ordinary device credential for API requests and
uses a secure browser credential mechanism. Do not embed either credential in
tracked JavaScript or HTML.

## Local deployment notes

- Keep FastAPI bound to `127.0.0.1`; expose it only through trusted Caddy HTTPS.
- Never disable TLS certificate verification.
- Run the new Alembic migration before issuing device credentials.
- Keep a single FastAPI worker. Pairing challenges and rate counters are
  process-local even though issued credentials are persistent.
- Credential and pairing responses use `Cache-Control: no-store`.
- Authentication failures are generic and no raw credentials are logged.

## Relevant configuration

All limits are configurable through environment variables. Defaults are:

- device authentication required: `false`;
- device credential lifetime: 180 days;
- pairing code lifetime: 300 seconds;
- rate-limit window: 60 seconds;
- historical/live Qwen requests: 30 per identity per window (the stricter
  global one-at-a-time Qwen inference gate remains authoritative);
- live-session creation: 20 per identity per window;
- frame uploads: 90 per identity per window;
- dashboard viewer creation: 20 per identity per window;
- pairing claims: 10 per identity per window; and
- backup/restore operations: 4 per identity per window.

The existing global Qwen concurrency and bounded waiting queue remain the
primary protection against simultaneous model inference.

## Dashboard browser sessions

The server-side browser flow and dashboard UI are implemented, but enforcement
remains disabled until the device-credential migration and physical HTTPS
verification are complete. It uses the same administrator-created, single-use
pairing codes as ordinary devices:

1. The browser sends the eight-digit code and a local browser name to
   `POST /api/v1/dashboard/auth/pair`.
2. The server consumes the code, creates a revocable `browser` credential,
   and sets its opaque value as `norya_dashboard_session`. The response never
   contains a device or administrator bearer credential.
3. The cookie is `HttpOnly`, `Secure`, `SameSite=Strict`, scoped to `/`, and
   expires after 30 days. Its digest, type, expiry and revocation state are in
   PostgreSQL, so ordinary dashboard trust survives browser and backend
   restarts. Logging out revokes the credential before clearing the cookie.
4. `GET /api/v1/dashboard/auth/session` returns session metadata and the
   session-bound CSRF token. Dashboard JavaScript must keep that token only in
   memory and send it as `X-CSRF-Token` on every state-changing request.
5. `POST /api/v1/dashboard/auth/logout` requires the CSRF token, terminates the
   server-side session, and clears the cookie.

Every browser request revalidates the associated PostgreSQL device record, so
administrator revocation or browser-credential expiration takes effect on the
next request. Browser credentials grant only the ordinary `application`
permission. Privacy administration, deletion, backup/restore, retention and
credential management require a separately elevated administrator session.
To avoid placing the administrator bearer in dashboard JavaScript, an
administrator generates a five-minute one-time code outside the browser with
`POST /api/v1/auth/dashboard-administrator-codes`. An already paired browser
submits that code, with its CSRF header, to
`POST /api/v1/dashboard/auth/administrator`. Elevation is held only in that
single backend process for 30 minutes, is never persisted into the browser
credential, and the code cannot be reused. A backend restart removes elevation
without removing ordinary browser trust. The existing
administrator bearer remains valid for trusted command-line administration.

Set `NORYA_DASHBOARD_AUTH_REQUIRED=true` only after applying the credential
migration and physically verifying pairing, CSRF handling, logout, expiry and
revocation through trusted HTTPS.
This enforcement flag is separate from `NORYA_DEVICE_AUTH_REQUIRED`, and both
remain `false` by default during the client transition. When either is enabled,
protected application surfaces accept a valid device bearer or browser
session; cookie-authenticated unsafe methods additionally require CSRF.

Browser-session defaults are configurable with:

- `NORYA_DASHBOARD_SESSION_TTL_SECONDS=2592000` (30 days);
- `NORYA_DASHBOARD_SESSION_MAX_ACTIVE=32`; and
- `NORYA_DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS=1800` (30 minutes); and
- `NORYA_DASHBOARD_ADMIN_CODE_TTL_SECONDS=300`.

Trusted-browser credentials are PostgreSQL-backed. Pairing challenges,
administrator codes, administrator elevation and rate-limit state are
intentionally process-local, so the backend remains a single-worker local
deployment. A multi-worker deployment would require shared expiring state.

The dashboard displays the browser-trust expiry separately from administrator
elevation. It warns before browser expiry and drops only elevated controls when
the 30-minute administrator window ends. Browser trust is absolute rather than
sliding; background polling does not extend it. Revocation-on-request, HTTPS,
Secure cookies and CSRF remain mandatory at any configured lifetime.
