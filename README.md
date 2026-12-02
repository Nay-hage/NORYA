# NORYA — AI Accessibility Assistant

NORYA is a multilingual, voice-first visual accessibility assistant designed
primarily for blind and visually impaired users. An iPhone streams live camera
video to a local FastAPI service over WebRTC. NORYA can describe the current
scene, answer questions about recent live video or consented visual history,
read grounded answers aloud, and present the same information through an
accessible web dashboard.

This publication snapshot corresponds to the final demonstrated mobile release,
**version 1.0.0, Build 14**. It includes the final backend, dashboard, Flutter,
native iOS, database migration, privacy, authentication, local Qwen, optional
OpenAI, and regression-test implementations. Runtime data, credentials, model
weights, captured images, databases, backups, certificates, and signing
identities are intentionally excluded.

> NORYA is an assistive academic project, not a certified safety system. Its
> descriptions can be incomplete or incorrect and must not be used to declare
> an environment safe.

## Key capabilities

- Live iPhone camera streaming over WebRTC at a requested 1080p/20 FPS, with
  adaptive `BALANCED` degradation and bounded connection recovery.
- Independent ephemeral live snapshots for live visual questions, without
  requiring historical persistence.
- Consent-controlled visual memory with full-resolution JPEG storage,
  PostgreSQL metadata, semantic embeddings, search, and historical Q&A.
- Bounded 1 FPS historical analysis with content-aware focus assessment,
  adaptive enhancement, smart duplicate selection, OCR, object detection, and
  privacy-safe diagnostics.
- YOLO11n object detection and proactive, conservative spoken observations.
- EasyOCR for English, French, and Arabic text, with bounded adaptive OCR
  preprocessing.
- Local Qwen3-VL through Ollama as the default visual-language provider.
- Optional OpenAI vision provider with separate cloud consent, administrative
  authorization, privacy processing, usage limits, and no silent fallback.
- Best-effort SCRFD face blurring for newly persisted images when enabled.
- English, French, and Arabic UI, RTL layout, Dynamic Type, VoiceOver semantics,
  large touch targets, high-contrast support, and reduced-motion behavior.
- Foreground hands-free mode with native Apple speech recognition and speech
  synthesis, bounded wake-word handling, exact multilingual commands, and
  Lebanese Arabic command and response support.
- Protected responsive dashboard for the live monitor, visual timeline,
  full-resolution zoom/pan viewer, Q&A history, privacy controls, backup and
  restore, authentication, device pairing, and AI-provider selection.

## Architecture

```text
                    WebRTC video / protected REST APIs
┌────────────────┐  ───────────────────────────────────▶  ┌──────────────────┐
│ Flutter iPhone │                                        │ FastAPI backend  │
│ + native Swift │  ◀───────────────────────────────────  │ aiortc + PyAV    │
└────────────────┘     answers, status, observations       └────────┬─────────┘
                                                                    │
                       ┌────────────────────────────────────────────┼──────────┐
                       │                                            │          │
                ┌──────▼──────┐  ┌──────────────┐  ┌──────────────▼─┐  ┌────▼─────┐
                │ OpenCV /    │  │ YOLO11n /   │  │ PostgreSQL +   │  │ Qwen3-VL │
                │ NumPy/PyAV  │  │ EasyOCR     │  │ pgvector       │  │ or OpenAI│
                └─────────────┘  └──────────────┘  └────────────────┘  └──────────┘
                                                                    │
                                                          ┌─────────▼────────┐
                                                          │ Web dashboard   │
                                                          │ HTML/CSS/JS     │
                                                          └──────────────────┘
```

### Data flow

1. Flutter captures the iPhone camera and negotiates H.264 WebRTC media with
   the backend through SDP/ICE signaling.
2. aiortc receives media and PyAV exposes decoded frames without placing model
   work on the real-time receive loop.
3. Bounded queues feed two separate paths:
   - an ephemeral live-snapshot path for fresh live Q&A;
   - a 1 FPS historical path for quality assessment, YOLO, OCR, selection,
     privacy processing, persistence, and embeddings.
4. Historical metadata is stored in PostgreSQL; semantic vectors use pgvector.
   Consented JPEGs are stored on disk outside Git.
5. Questions use either a session-local live snapshot or selected historical
   evidence. The configured provider returns a structured answer that is
   validated and localized before presentation or speech.
6. The protected dashboard reads the same APIs and can monitor live media,
   browse observations, search history, and administer privacy settings.

## Repository layout

```text
backend/
  app/api/              FastAPI route modules
  app/core/             configuration and security middleware
  app/database/         SQLAlchemy models, repositories, and sessions
  app/services/         WebRTC, vision, OCR, retrieval, privacy, and AI logic
  app/static/           dashboard CSS and JavaScript
  app/templates/        dashboard HTML templates
  migrations/           Alembic migration environment and revisions
  scripts/              security, migration, repair, and validation tools
  tests/                backend regression tests and synthetic fixtures
mobile/
  lib/                  Flutter application and localization
  ios/Runner/           native Swift speech, camera, and diagnostic integration
  android/              generated Android host project
  assets/               branding, fonts, and font license texts
  test/                 Flutter unit, controller, accessibility, and UI tests
docs/                   HTTPS and face-blurring documentation
ops/caddy/              sanitized local HTTPS reverse-proxy example
```

## Technology stack

| Layer | Technologies |
| --- | --- |
| Mobile | Flutter, Dart, Swift, `flutter_webrtc`, Apple Speech and AVSpeechSynthesizer |
| API | FastAPI, Uvicorn, Pydantic, Jinja2 |
| Real-time media | WebRTC, SDP, ICE, H.264, aiortc, PyAV |
| Image processing | OpenCV, NumPy, perceptual hashing, adaptive enhancement |
| Vision and text | Ultralytics YOLO11n, EasyOCR, SCRFD-500M |
| Retrieval | Sentence Transformers, `intfloat/multilingual-e5-small`, pgvector |
| AI providers | Ollama/Qwen3-VL by default; optional OpenAI Responses API |
| Persistence | PostgreSQL, SQLAlchemy, Alembic, filesystem JPEG storage |
| Dashboard | Server-rendered HTML, CSS, accessible vanilla JavaScript |
| Local HTTPS | Caddy reverse proxy with a locally trusted CA |

## Prerequisites

The final development environment used macOS with Apple Silicon. Equivalent
recent versions may work, but were not all physically validated.

- macOS with Xcode and iOS deployment support; the project targets iOS 15+.
- Flutter compatible with Dart `^3.14.0`.
- Python 3.14 and `venv`.
- PostgreSQL with the `vector` extension available.
- Ollama with `qwen3-vl:4b-instruct-q4_K_M` for the default local provider.
- Caddy for trusted HTTPS when connecting from a physical iPhone.
- Node.js for dashboard JavaScript syntax validation.
- A personal Apple Developer signing team for physical-device installation.
- Model checkpoints described under [Model setup](#model-setup).

The publication copy does not contain an Apple team identifier. Select your own
team in Xcode (`mobile/ios/Runner.xcworkspace`) before signing. The application
bundle identifier remains `com.multimediaai.multimediaAi`; use a unique bundle
identifier if your Apple account cannot sign that identity.

## Backend installation

### 1. Create an isolated Python environment

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

Python packages may download additional model assets on first use. Review the
licenses in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) before doing so.

### 2. Prepare PostgreSQL

Create an application role and an empty database using values specific to your
machine. As a PostgreSQL administrator, enable pgvector in that database:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Never reuse production credentials in a development or publication checkout.

### 3. Configure the backend

```sh
cp backend/.env.example backend/.env
```

Edit the ignored `backend/.env` and provide a strong database password and
administrator token. Qwen remains the default. Leave `OPENAI_API_KEY` empty and
cloud consent disabled unless an administrator deliberately configures the
optional provider and accepts its disclosure.

### 4. Apply database migrations

```sh
cd backend
../.venv/bin/alembic upgrade head
../.venv/bin/alembic current
cd ..
```

The migration history ends at `20261130_08`. Apply migrations only to an empty,
backed-up, or explicitly approved database.

### 5. Configure local Qwen

```sh
ollama pull qwen3-vl:4b-instruct-q4_K_M
```

The backend expects Ollama on `http://127.0.0.1:11434` unless configured
otherwise.

### 6. Start the backend

```sh
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Run exactly one backend worker. WebRTC sessions and their bounded queues are
process-local. The dashboard is available locally at
`http://127.0.0.1:8000/dashboard`.

For a physical iPhone, keep FastAPI bound to loopback and use the trusted Caddy
configuration described in [`docs/LOCAL_HTTPS.md`](docs/LOCAL_HTTPS.md). Do not
bypass TLS warnings or expose port 8000 directly to the LAN.

## Model setup

Model weights are deliberately excluded from this repository.

| Component | Required asset | Expected location/behavior |
| --- | --- | --- |
| Object detection | Ultralytics `yolo11n.pt` | `backend/yolo11n.pt` |
| Face detection | InsightFace SCRFD `det_500m.onnx` | `~/Library/Application Support/NORYA/models/det_500m.onnx` or `NORYA_FACE_BLUR_MODEL_PATH` |
| Embeddings | `intfloat/multilingual-e5-small` | Downloaded by Sentence Transformers on first use |
| OCR | EasyOCR English/French and English/Arabic models | Downloaded to the EasyOCR cache on first use |
| Local visual AI | `qwen3-vl:4b-instruct-q4_K_M` | Managed by Ollama |

The SCRFD file must match the SHA-256 documented in
[`docs/FACE_BLURRING.md`](docs/FACE_BLURRING.md). Obtain every checkpoint from
its official distributor and comply with its separate terms. Do not add model
weights to Git.

## Flutter installation and execution

```sh
cd mobile
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=API_BASE_URL=https://YOUR-MAC.local:8443
```

The backend address may also be changed in Settings. On iOS, open
`ios/Runner.xcworkspace`, select your own signing team, and verify camera,
microphone, speech-recognition, local-network, and Siri permissions. Do not
commit generated signing profiles, certificates, provisioning files, or a
personal Apple team identifier.

## Authentication and privacy defaults

- Persistent visual memory is disabled until explicit consent is recorded.
- Qwen/Ollama is the default AI provider.
- OpenAI is optional, has no API key in the repository, and cannot activate
  without separate cloud consent and administrator authorization.
- Consent withdrawal selects local Qwen and disables cloud consent atomically.
- The mobile device credential is stored in the iOS Keychain.
- Dashboard browser credentials use protected cookies when authentication is
  enabled.
- Face blurring is best effort, applies to newly persisted images, and is not a
  guarantee of anonymity.
- Live snapshots remain session-local and expire; historical database images
  are never substituted for live questions.

Read [`backend/AUTHENTICATION.md`](backend/AUTHENTICATION.md),
[`backend/OPENAI_VISION.md`](backend/OPENAI_VISION.md), and
[`docs/FACE_BLURRING.md`](docs/FACE_BLURRING.md) before operating sensitive
features. The example environment keeps device and dashboard authentication
disabled only to support the documented staged pairing setup. Before exposing
the trusted HTTPS endpoint to other people or networks, complete pairing,
enable both mandatory-authentication flags, and verify login, CSRF, revocation,
and logout behavior as described in `backend/AUTHENTICATION.md`.

## Validation

Backend regression suite:

```sh
.venv/bin/python -m unittest discover -s backend/tests -p 'test_*.py'
.venv/bin/python -m compileall -q backend
```

Dashboard checks:

```sh
node --check backend/app/static/dashboard.js
node --check backend/app/static/dashboard-i18n.js
node --check backend/app/static/dashboard-viewport.js
.venv/bin/python -m unittest backend.tests.test_dashboard_browser
```

Flutter checks:

```sh
cd mobile
flutter analyze
flutter test
```

Database tests must target an isolated PostgreSQL database, never a production
database. Repository tests use synthetic fixtures and transaction-scoped test
state where database access is required.

## Documentation

- [`backend/AUTHENTICATION.md`](backend/AUTHENTICATION.md) — pairing,
  credentials, CSRF, authorization, and rate controls.
- [`backend/DASHBOARD.md`](backend/DASHBOARD.md) — dashboard and data-management
  behavior.
- [`backend/WEBRTC.md`](backend/WEBRTC.md) — session lifecycle, queues,
  diagnostics, and recovery.
- [`backend/QWEN_PERFORMANCE.md`](backend/QWEN_PERFORMANCE.md) — local inference
  admission and privacy-safe timings.
- [`backend/OPENAI_VISION.md`](backend/OPENAI_VISION.md) — optional cloud
  provider boundary, consent, privacy processing, and spending protection.
- [`docs/FACE_BLURRING.md`](docs/FACE_BLURRING.md) — SCRFD provenance,
  fail-closed behavior, measurements, and limitations.
- [`docs/LOCAL_HTTPS.md`](docs/LOCAL_HTTPS.md) — Caddy and physical-device trust.

## License

NORYA's original source code is licensed under the GNU Affero General Public
License v3.0. See [`LICENSE`](LICENSE). If you modify NORYA and make it
available to users over a network, AGPL-3.0 section 13 requires offering those
users the Corresponding Source of the version they are using.

Third-party packages, fonts, services, and model checkpoints retain their own
licenses and terms. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
In particular, pretrained InsightFace/SCRFD weights are not distributed by
this repository and remain subject to separate non-commercial academic or
research restrictions unless an appropriate license is obtained.
