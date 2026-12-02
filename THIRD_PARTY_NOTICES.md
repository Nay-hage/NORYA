# Third-party notices

This document records the principal direct dependencies, bundled fonts, model
checkpoints, and external services used by the final NORYA implementation. It
is informational and is not a substitute for the complete license text shipped
by each dependency or obtained with a model.

NORYA's original source code is licensed under the GNU Affero General Public
License v3.0; see [`LICENSE`](LICENSE). This license does not replace or alter
the separate licenses, terms, or usage restrictions governing the third-party
components and pretrained model assets described below.

## Python dependencies

Versions are pinned in `requirements.txt`. License identifiers below were
verified from the installed package metadata used for final validation.

| Dependency | Version | License | Purpose |
| --- | ---: | --- | --- |
| aiortc | 1.16.0 | BSD-3-Clause | WebRTC peer connections and RTP media |
| Alembic | 1.20.1 | MIT | Database migrations |
| EasyOCR | 1.7.2 | Apache-2.0 | OCR runtime |
| FastAPI | 0.125.0 | MIT | HTTP API framework |
| Jinja2 | 3.1.6 | BSD-3-Clause | Dashboard templates |
| NumPy | 2.5.4 | BSD-3-Clause and bundled component licenses | Numerical image operations |
| OpenCV Python | 5.0.0.93 | Apache-2.0 | Image quality, enhancement, and face masking |
| OpenAI Python | 3.60.0 | Apache-2.0 | Optional cloud provider adapter |
| pgvector Python | 0.5.1 | MIT | Vector type integration |
| Psycopg | 3.3.9 | LGPL-3.0-only | PostgreSQL driver |
| python-dotenv | 1.2.4 | BSD-3-Clause | Local environment loading |
| Sentence Transformers | 6.3.0 | Apache-2.0 | Multilingual embeddings |
| SQLAlchemy | 2.1.8 | MIT | Database mapping and transactions |
| Ultralytics | 8.4.202 | AGPL-3.0 | YOLO11n inference |
| Uvicorn | 0.54.0 | BSD-3-Clause | ASGI server |

Ultralytics also offers separate commercial licensing. Distribution or hosted
use of NORYA must be reviewed for compatibility with the AGPL-3.0 terms or an
appropriate Ultralytics license before publication or commercial use.

Transitive Python dependencies retain their own licenses. Their installed
metadata and license files must be included in any binary distribution where
their terms require it.

## Flutter and Dart dependencies

Exact resolved versions are recorded in `mobile/pubspec.lock`.

| Dependency | Resolved version | License | Purpose |
| --- | ---: | --- | --- |
| cupertino_ui | 1.1.7 | BSD-3-Clause | Cupertino icons and UI assets |
| flutter_webrtc | 1.6.3 | MIT | iOS WebRTC capture and transport |
| http | 1.6.0 | BSD-3-Clause | Protected API requests |
| intl | 0.20.3 | BSD-3-Clause | Localization support |
| material_ui | 1.11.1 | BSD-3-Clause | Material UI components |
| shared_preferences | 2.5.6 | BSD-3-Clause | Non-secret local preferences |
| speech_to_text | 7.5.0 | BSD-3-Clause | Native speech-recognition bridge |
| flutter_lints | 6.0.0 | BSD-3-Clause | Development lint rules |

Flutter, Dart, WebRTC, Apple frameworks, and transitive packages retain their
own copyright and license notices. iOS speech and synthesis also remain subject
to Apple's platform terms and device availability.

## Bundled fonts

- **Atkinson Hyperlegible Next** — SIL Open Font License 1.1. The complete text
  is bundled at `mobile/assets/licenses/AtkinsonHyperlegibleNext-OFL.txt`.
- **Noto Sans Arabic** — SIL Open Font License 1.1. The complete text is bundled
  at `mobile/assets/licenses/NotoSansArabic-OFL.txt`.

## Models and checkpoints

Model weights are not included in this repository.

### Ultralytics YOLO11n

- Runtime checkpoint: `yolo11n.pt`.
- Used for COCO object detection and proactive evidence.
- Ultralytics code and model distribution are offered under AGPL-3.0, with a
  separate enterprise option from Ultralytics.
- Obtain the checkpoint from the official Ultralytics distribution and review
  the current terms before use or redistribution:
  <https://www.ultralytics.com/license>.

### EasyOCR models

- Used for English, French, and Arabic OCR.
- EasyOCR code is Apache-2.0.
- Recognition and detection model files are downloaded separately and may have
  model-specific provenance or terms. Review the upstream model documentation
  before redistribution; this repository does not redistribute those files.

### `intfloat/multilingual-e5-small`

- Used to produce 384-dimensional multilingual semantic embeddings.
- The official model card identifies the checkpoint license as MIT:
  <https://huggingface.co/intfloat/multilingual-e5-small>.
- The model is downloaded at runtime and is not included here. Review the model
  card and license at the time of download.

### Qwen3-VL through Ollama

- Runtime identifier: `qwen3-vl:4b-instruct-q4_K_M`.
- Default local visual-language provider.
- The upstream Qwen3-VL repository publishes the model family under Apache-2.0:
  <https://github.com/QwenLM/Qwen3-VL/blob/main/LICENSE>.
- The Ollama package and its model manifest are separate distributions. Verify
  that the exact quantized artifact corresponds to the upstream checkpoint and
  preserve all notices supplied with it.

### InsightFace SCRFD-500M

- Checkpoint: `det_500m.onnx` from the InsightFace `buffalo_sc` model release.
- Used only for face detection and best-effort masking; NORYA performs no face
  recognition.
- InsightFace source code is MIT licensed, but its pretrained model weights have
  separate restrictions. The project documentation records them as limited to
  non-commercial academic/research use unless an appropriate license is
  obtained.
- The required checksum and official provenance links are documented in
  `docs/FACE_BLURRING.md`.

## Optional OpenAI service

The OpenAI Python package is Apache-2.0. Use of the optional hosted API is also
subject to the current OpenAI service terms, privacy policies, model access,
and pricing. NORYA does not include an API key, does not enable cloud consent by
default, and does not silently fall back to OpenAI.

## PostgreSQL, pgvector, Caddy, and Ollama

These are installed separately and are not redistributed in this repository.
Each retains its own license and operational terms. Consult the official
distribution used by your deployment.

## Publication checklist

Before publishing a source or binary distribution:

1. Preserve NORYA's AGPL-3.0 license and provide Corresponding Source when its
   terms require it.
2. Preserve all required third-party notices and bundled license texts.
3. Recheck the exact license of every downloaded model checkpoint.
4. Review AGPL obligations associated with Ultralytics or obtain an appropriate
   alternative license.
5. Do not redistribute InsightFace pretrained weights without confirming that
   the intended academic or commercial use is permitted.
6. Generate a complete dependency-license report for the final resolved Python,
   Flutter, iOS, and platform dependency graph.
