# NORYA mobile

Flutter mobile client for **NORYA**, a voice-first visual assistant for blind
and visually impaired people.

The application currently provides:

- an accessible, responsive Material interface;
- English, French, and Arabic localization with RTL Arabic layout;
- historical questions through the existing FastAPI `POST /ask` endpoint;
- live iPhone camera streaming through WebRTC;
- live questions using only the active session's recent processed snapshot;
- native Apple speech recognition and speech synthesis;
- a foreground hands-free mode with localized wake phrases;
- FastAPI health checks through `GET /`;
- persistent on-device historical question history and settings; and
- visual-memory consent and retention settings backed by protected FastAPI
  administration endpoints.

The hands-free listener is foreground-only. It stops when the app is
backgrounded. Backup, restore, retention deletion, and observation deletion
are available from the local web dashboard rather than the iOS interface.

## Run

The backend address can be entered in **Settings** or supplied at launch:

```sh
flutter run --dart-define=API_BASE_URL=http://192.168.1.20:8000
```

For a physical iPhone, use the Mac's reachable LAN address rather than
`localhost`.

Chrome is included only as a development and validation target. The product is
a native Flutter mobile application with Android and iOS projects under their
respective platform directories.

## Validate

```sh
flutter analyze
flutter test
```
