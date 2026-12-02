# Optional OpenAI vision provider

NORYA keeps the local Ollama/Qwen3-VL provider as the default. The OpenAI
adapter is optional, backend-only, disabled without explicit consent, and never
used as an automatic fallback.

## Verified API contract (2026-11-30)

The implementation targets `gpt-6.1-terra` through `POST /v1/responses` using
the official Python SDK 3.60.0. OpenAI's official model documentation currently
lists image input, multilingual capability, the Responses API, Structured
Outputs, and `reasoning.effort: none` for this model. Standard token prices are
currently US$1.00 per million input tokens and US$5.00 per million output
tokens. These facts and prices must be rechecked before production activation.
Project-level access is not assumed and has not been tested.

Every request uses base64 JPEG input, `detail: high`, strict JSON Schema,
`store: false`, low verbosity, at most two images, at most 256 output tokens,
no tools, no background mode, no SDK retries, and a 45-second deadline by
default. `store: false` avoids Responses application-state storage, but does
not imply Zero Data Retention. Standard API abuse-monitoring retention may
still apply according to the account's data controls.

Official references:

- <https://developers.openai.com/api/docs/models/gpt-6.1-terra>
- <https://developers.openai.com/api/docs/guides/images-vision>
- <https://developers.openai.com/api/docs/guides/structured-outputs>
- <https://developers.openai.com/api/docs/guides/your-data>
- <https://developers.openai.com/api/docs/pricing>

## Provider-selection API

Both endpoints require existing administrator authorization and return
`Cache-Control: no-store` through the security middleware.

```text
GET /api/v1/vision-provider
PUT /api/v1/vision-provider
```

Update body:

```json
{
  "provider": "ollama",
  "cloud_vision_consent": false
}
```

Valid providers are `ollama` and `openai`. Activating `openai` requires a
backend `OPENAI_API_KEY` and explicit cloud consent. Consent can be withdrawn
while OpenAI remains selected; this immediately blocks new cloud requests and
does not silently fall back. Explicitly selecting `ollama` restores local
inference. Provider selection is read inside the shared inference worker, so it
takes effect without restarting FastAPI or the camera.

The response discloses only provider state, the consent-policy version and
disclosure, model identifier, whether the key is configured, and bounded
workload limits. It never returns the key. Consent is accepted only for the
current policy version, so a later disclosure change requires renewed consent.

## Privacy boundary

Visual-memory consent is separate from cloud consent. Before outbound OpenAI
use, selected images are decoded into memory, bounded in size and dimensions,
and passed through the existing SCRFD face-blurring implementation whenever
face blurring is enabled. This includes live images and legacy historical
images whose original state is unknown. Stored JPEGs are never modified. Any
decode, detector, masking, or encoding failure blocks transmission.

Only the first two already-selected evidence images are eligible. Frame IDs,
paths, embeddings, unrelated history, and database contents are not included.
Reliable YOLO labels are bounded to eight. Raw OCR metadata is disabled by
default because it can contain private text; the model may still read visible
text from the authorized image. If OCR metadata is deliberately enabled, only
three high-confidence, length-bounded values are included and remain explicitly
untrusted in the shared grounding prompt.

## Workload and spending protection

The existing global asynchronous vision admission manager remains shared by
Qwen and OpenAI, with one active request and two waiters by default. Cloud
requests additionally create a privacy-safe PostgreSQL reservation immediately
before transmission. Daily/monthly request counts and conservative cost
reservations are checked under the singleton privacy-row lock. Successful
responses settle from actual token usage; failures release the cost commitment
but still count as attempts. Stale reservations expire safely.

Defaults are 50 requests/US$0.50 daily, 500 requests/US$5.00 monthly, and a
US$0.05 reservation per request. Prices and limits are configuration because a
model change can invalidate the default rates. OpenAI project spend limits are
still recommended; NORYA does not treat budget alerts as hard enforcement.

Telemetry contains provider/model identifiers, timings, token counts, evidence
count, outcome, and estimated micro-US-dollar cost. It never contains questions,
answers, OCR, images, paths, or credentials.

## Controlled evaluation (not yet executed)

Preserve the measured local live baseline of 93.393, 73.487, and 106.015
seconds, with snapshot acquisition of 0.280, 2.559, and 1.614 seconds. Freeze an
authorized evidence set and run retrieval/snapshot selection once. Feed the
identical protected JPEG bytes, timestamps, metadata policy, prompt, schema,
question, and language to both providers.

Use at least 12 scenarios across English, French, Modern Standard Arabic, and
Lebanese Arabic: object identification, scene description, OCR, spatial
relations, historical location, temporal questions, live questions, negative
evidence, ambiguous scenes, and deliberately incorrect YOLO metadata. Score
visual correctness, unsupported claims, temporal correctness, language
naturalness, accessibility usefulness, uncertainty calibration, evidence
references, JSON validity, validator modifications, provider latency,
end-to-end latency, tokens, cost, and local resource impact.

Suggested acceptance criteria are at least 60% lower median provider latency
than the measured Qwen baseline, no grounding or temporal regression, no
increase in unsupported claims, valid evidence references in every accepted
answer, typical Terra cost below US$0.01 per request, no WebRTC responsiveness
regression, and verified Qwen operation with no OpenAI key. No cloud evaluation
may run without separate authorization and informed consent for its images.

## Migration and client coordination

Migration `20261130_08` adds provider/consent fields and privacy-safe usage
rows. Defaults are local `ollama` and cloud consent `false`. Backups include an
informational provider/consent snapshot but never restore active policy.

Flutter and dashboard work is intentionally excluded. Later clients need an
administrator-only provider/consent control, the disclosure above, localized
errors for consent/configuration/budget failures, and no API-key field. The
public `/ask` and live-question request/response contracts are unchanged.
