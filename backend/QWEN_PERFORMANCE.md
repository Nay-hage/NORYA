# Qwen workload protection and telemetry

NORYA uses one in-process `QwenInferenceManager` for historical and live
questions. The default is one active Ollama request, two waiting callers, and
a 15-second queue wait. This matches the measured limits of the 16 GB MacBook
Air and prevents concurrent Qwen jobs from competing with live frame
processing. Per-session live-question locking remains in place.

This guard is process-local. NORYA must continue to run as a single FastAPI
worker unless admission control is moved to a shared service. Starting multiple
Uvicorn workers would create one independent inference limit per worker.

If a request is cancelled while it is waiting, it is removed without taking a
permit. If it is cancelled after its synchronous Ollama request has started,
the request is tracked in a background drain and retains its permit until the
provider call ends. This prevents an abandoned inference from allowing another
Qwen workload to start concurrently. Provider failure and timeout paths always
release their permits.

Performance telemetry is a bounded in-memory buffer plus structured operational
logging. One event contains only:

- request type (`historical` or `live`), outcome and total time;
- queue, retrieval, embedding, database, image, Ollama and validation timings;
- input/output token counts when Ollama supplies them;
- evidence image count and model identifier.

It never records questions, answers, OCR content, image bytes, access tokens or
personal identifiers. Missing Ollama timing fields remain absent rather than
being reported as zero. No telemetry database table is used.

For live questions, the same privacy-safe fields are also copied into the
bounded durable `question_provider_completed` transport event: provider
admission wait, model-loading time, prompt/image evaluation time, token
generation time, input/output token counts and total provider time. The first
three successful build 10 physical measurements remain the real-world local
provider baseline: 93.393, 73.487 and 106.015 seconds end to end. They are
observations, not performance targets.

Configuration:

```text
NORYA_VISION_MAX_CONCURRENT_INFERENCES=1
NORYA_VISION_INFERENCE_MAX_WAITERS=2
NORYA_VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS=15
NORYA_PERFORMANCE_TELEMETRY_ENABLED=true
NORYA_PERFORMANCE_TELEMETRY_BUFFER_SIZE=200
```

The existing Qwen model, five-minute keep-alive, image resolution, grounding
prompt, structured response, validation and adaptive evidence selection are
unchanged.
