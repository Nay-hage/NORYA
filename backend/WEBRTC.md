# WebRTC development scope

The first live-streaming backend keeps session state and peer connections in
the FastAPI process. Run exactly one backend worker. Multiple workers would
have independent session registries, so an offer or status request could reach
a process that does not own the session. A production deployment needs shared
session coordination and explicit peer ownership before it can scale out.

Signaling uses complete ICE gathering and host candidates only. It is intended
for development on a trusted local network. LAN HTTP does not protect bearer
tokens or SDP from interception and is not production-secure. Production use
requires HTTPS, authenticated session creation, origin restrictions, rate
limits, and an appropriate STUN/TURN deployment.

On the current macOS environment, importing both OpenCV and PyAV emits an
Objective-C warning because their wheels bundle different FFmpeg
`libavdevice` versions with duplicate AVFoundation receiver classes. The
signaling and synthetic-video tests pass, but this packaging conflict remains
a reliability risk that must be investigated before production deployment.

The backend accepts one authorized incoming video producer per session. It
samples at most one frame per second. Its bounded historical queue keeps the
latest candidate plus a visually distinct pending candidate (two by default),
while the independent live-snapshot queue still keeps only its latest frame.
JPEG conversion and the existing blur, duplicate, YOLO, OCR,
image, and PostgreSQL processing pipeline run outside the video reception
loop. Processing is serialized because the current AI models and duplicate
frame state are shared by all sessions.

Live status reports received, sampled, accepted, rejected, dropped, and failed
frame counts. Accepted PostgreSQL frame IDs are associated with the authorized
session in memory. The association lasts only for the lifetime of the
single-process session registry and intentionally does not change the database
schema.

The initial signaling API is:

- `POST /api/v1/live/sessions`
- `POST /api/v1/live/sessions/{id}/offer`
- `GET /api/v1/live/sessions/{id}/status`
- `POST /api/v1/live/sessions/{id}/ask`
- `PUT /api/v1/live/sessions/{id}/observations`
- `GET /api/v1/live/sessions/{id}/observations/events`
- `DELETE /api/v1/live/sessions/{id}`

Creation returns the only plaintext copy of the session bearer token. Supply
it on every other request as `Authorization: Bearer <token>`. The server keeps
only its SHA-256 digest. A successful offer permanently claims the session's
single producer slot; create a new session after negotiation failure.

The server retains at most one recent, non-blurry processed JPEG in memory for
each active session. Duplicate-rejected frames remain eligible because they can
represent the current unchanged scene. Live questions wait briefly for a frame
processed after the question, never use semantic search or another session's
frames, and allow only one Qwen request per session. The retained JPEG is erased
when the session disconnects, expires, or is deleted.

Proactive observations are disabled by default and must be enabled explicitly
for each live session with `{"enabled": true}`. The frame pipeline reuses every
instance box from its existing YOLO inference; it does not run a second model
pass and does not require persistent visual-memory consent. Only fresh,
non-blurry frames can confirm the conservative `person`, `chair`, and `vehicle`
categories. Events contain a category, a camera-view position
(`left`/`center`/`right`), an observation time, and an expiry time. They never
express distance, collision risk, or path safety.

The current Flutter offer does not negotiate a WebRTC data channel. To keep
this backend-only phase compatible with the installed client, events use the
session-authorized HTTP polling endpoint instead. Clients pass the last handled
sequence as `after_sequence` and may long-poll with `wait_seconds` (bounded by
the server). Each session keeps at most eight short-lived events by default;
termination or disabling observations immediately erases pending state. These
queues, like WebRTC sessions, are process-local and require the documented
single-worker deployment.

## Connection recovery and transport diagnostics

Producer `disconnected` transitions use a bounded recovery window configured
by `LIVE_CONNECTION_RECOVERY_SECONDS` (10 seconds by default). The existing
peer connection, media tracks, snapshot worker, and historical processing
queues remain alive during the window. Returning to `connected` cancels the
timer and resumes the previous `connected` or `receiving` state. A `failed` or
`closed` transition is terminal because it cannot safely recover without
renegotiation. Recovery timeout closes and removes the session. Cleanup is
idempotent and cancels the pending recovery task before releasing media,
workers, viewers, and the frame-selection context.

Dashboard viewer peers use the same bounded window for a transient
`disconnected` state. The browser and backend retain the existing viewer
during that window; recovery cancels both timers, while `failed`, `closed`, or
timeout removes only that viewer and allows the normal bounded reconnect poll.

`flutter_webrtc` exposes `restartIce()` on iOS, but ICE restart requires a new
offer/answer exchange. The current API permanently claims a producer after its
first offer and aiortc does not expose a compatible one-call restart on the
answering side. NORYA therefore relies on native transient ICE recovery during
the bounded window and does not attempt unilateral ICE restart.

Session summaries remain bounded and privacy-preserving. Transport transition
events are also written atomically to
`~/Library/Logs/NORYA/live_transport_diagnostics.json` with mode `0600`.
Records include session ID, timestamp, aggregate connection and ICE states,
recovery lifecycle, the latest received frame rate, RTT and packet-loss values,
and privacy-safe candidate types/protocol when the producer reports a selected
pair change. They never contain credentials, SDP, raw frames, OCR text, IP
addresses, or candidate ports.

Current library limitations:

- aiortc's stats report does not reliably expose a selected candidate pair on
  this version, so pair changes are detected by the Flutter producer and sent
  as a per-session sequence number. Candidate addresses are deliberately not
  retained.
- RTT and loss depend on `remote-inbound-rtp`/candidate-pair statistics being
  implemented by the active iOS WebRTC build. Missing values remain `null`;
  they are not inferred.
- The durable log records observed transitions and latest metrics, but cannot
  identify the underlying radio, router, congestion, or interface-switch cause
  without corresponding WebRTC statistics.
