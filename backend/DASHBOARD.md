# NORYA Web Dashboard

The dashboard is served locally by FastAPI at:

`http://127.0.0.1:8000/dashboard`

For a manual development run, start the backend from the project root with:

`uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000`

The dashboard reuses the existing `/search` and `/ask` endpoints. Its timeline,
overview, and validated frame-image routes are read-only.

The Live Camera Monitor attaches a receive-only browser WebRTC peer to the
active iPhone session. When no current session is available, it displays the
newest processed stored frame as an explicitly labeled still-image fallback.

Dashboard, image, search, AI, and live-viewer routes support a paired trusted
browser. Mandatory enforcement remains disabled until the approved physical
client rollout is complete. Once enabled, the Secure, HttpOnly,
SameSite=Strict browser credential is PostgreSQL-backed, revocable, and valid
for 30 days; it is never available to dashboard JavaScript. NORYA remains a
local HTTPS application and must not be exposed publicly.

Privacy administration, deletion, backup, and restore routes require a strong
bearer value configured as `NORYA_ADMIN_TOKEN` in the ignored `backend/.env`
file. The token must contain at least 32 UTF-8 bytes. If it is absent or too
short, every administrative route fails closed with HTTP 503. The token is
used only by the owner-local administration CLI. Dashboard JavaScript never
receives it; an already paired browser instead consumes a separate one-time
administrator code for a 30-minute elevation.

The privacy panel also controls best-effort face blurring for newly persisted
JPEGs. It is enabled by default and changing it requires the same administrator
authorization. The feature does not alter existing images or backups and does
not blur live video or live Qwen evidence. See `docs/FACE_BLURRING.md` for its
scope and limitations.

Question-and-answer history is also protected by administrator elevation. It
stores historical and live questions only after separate, explicit
Q&A-history consent is enabled. Supported retention periods are 7, 30, or 90
days, or indefinite storage. Expired entries are removed when a new answer is
stored; administrators can also preview and explicitly apply the retention
rule. Individual and complete deletion require confirmation. Turning
off Q&A-history consent stops new storage but does not silently delete existing
history.

## Historical retrieval time rules

Historical questions use the `Asia/Beirut` calendar. `Today` means from local
midnight through the question time, `yesterday` means the preceding local
calendar day, and `recently` means the rolling 24 hours immediately before the
question. This means that `recently` can cross midnight while `today` cannot. Supported
explicit calendar dates are interpreted as complete local days.

General time questions such as “What did I see recently?” retrieve ready stored
observations newest first, including valid observations that do not have a text
embedding. Object- or text-specific time questions first apply the requested
time boundary and then rank the remaining embedded observations by E5 semantic
similarity. If the requested period contains no usable evidence, NORYA returns
a localized uncertainty response rather than falling back to images outside
that period. Semantic or combined questions still cannot retrieve an
unembedded observation by meaning; chronological questions are the fallback
for that coverage gap. Temporal answers send only the strongest selected
capture to the vision model so separate historical observations cannot be
described as one simultaneous physical scene.

Use the Caddy HTTPS address for all dashboard access from the LAN. The
dashboard refuses to unlock administrative controls on an HTTP page. Pairing,
credential revocation, CSRF protection, ordinary/admin permission separation,
and the owner-local CLI are documented in `backend/AUTHENTICATION.md`.

Apply Alembic migrations before using privacy controls:

`cd backend && ../.venv/bin/alembic upgrade head`

The backend performs a retention check at startup and then every hour by
default. Destructive periodic cleanup is disabled by default and is enabled
only with `NORYA_AUTOMATIC_RETENTION_ENABLED=true`; while disabled, every check
is a read-only dry run. The interval can be changed with the positive integer
`NORYA_AUTOMATIC_RETENTION_INTERVAL_SECONDS`. Finite visual-memory and Q&amp;A
periods are evaluated independently; indefinite storage is never deleted by
the automatic task. Visual cleanup uses the same lock and JPEG quarantine as
frame persistence, backup, and restore. The dashboard always previews the count
before a confirmed manual deletion. Restore first validates the versioned manifest,
archive paths, expanded size, and SHA-256 checksums, then refuses to overwrite
any existing database ID, filename, or image file.

## Backup format and recovery

New exports use backup format version 2. A v2 archive contains frame records,
explicit present/missing image states, referenced JPEGs, detections, OCR,
multilingual E5 embeddings, and complete historical/live Q&A history. Its
manifest records the active Alembic revision, model/vector compatibility,
file sizes, and SHA-256 checksums. The privacy-policy snapshot is informational
only: restore deliberately keeps the destination's active consent and
retention policies.

Version 1 archives remain valid restore inputs, but they contain visual-memory
frames only and require every referenced JPEG. Unsupported versions and schema
revisions are rejected. Version 2 preserves Q&A answers and their original
evidence references even when an image is unavailable; it never substitutes a
different frame.

Restore is conflict-safe and never overwrites existing identifiers, filenames,
or JPEGs. A checksummed, phase-aware journal coordinates database and file
placement. On backend startup, uncommitted unambiguous copies are removed and
committed complete restores are finalized. Partial, mismatched, or corrupted
states fail closed and require administrator review. Restore recovery, normal
frame persistence, retention cleanup, backup, and restore share the same
in-process visual-memory lock. The first release remains a single-backend-
process design; do not run multiple backend workers against the same image
directory.
