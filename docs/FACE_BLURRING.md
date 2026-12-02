# Best-effort face blurring

NORYA can blur detected faces in **newly persisted JPEGs**. The privacy setting
is enabled by default and can be changed only through the existing
administrator-authorized privacy API, dashboard, or Flutter settings screen.
It is best-effort face detection—not face recognition and not guaranteed
anonymization.

## Scope and data flow

The persistence path is:

1. Decode the original camera frame and perform the existing quality gate.
2. Run YOLO, OCR, proactive observations, and smart frame selection on the
   original frame.
3. Check persistent-storage consent.
4. For an accepted frame, run SCRFD-500M at 640 pixels and apply a strong
   feathered elliptical Gaussian mask to every detected face.
5. Encode the final JPEG, then calculate its SHA-256 checksum and byte size.
6. Create the database record and atomically place the final JPEG.

Detection, masking, or JPEG-encoding failure is fail-closed: that observation
is not persisted. The unprocessed original is never used as a fallback. When
face blurring is disabled by an authorized administrator, selected frames use
the existing unmodified persistence path.

The feature does not modify historical images or backups. Live video and live
Qwen evidence remain original, as do the YOLO/OCR inputs. OCR metadata can
still contain identifying text. A missed face receives no mask, so users must
not interpret this feature as complete system-wide anonymization.

## Model provenance and license

The detector is `det_500m.onnx` from InsightFace's official `buffalo_sc.zip`
model-zoo release. The verified detector is 2,524,817 bytes with SHA-256:

`5e4447f50245bbd7966bd6c0fa52938c61474a04ec7def48753668a9d8b4ea3a`

The source code is MIT licensed, but the pretrained InsightFace weights have
separate terms restricting them to non-commercial academic/research use unless
the appropriate commercial license is obtained. NORYA uses the checkpoint for
this non-commercial university project. The weight is kept outside Git and
must not be redistributed with a submission unless separately permitted.

Official references:

- <https://github.com/deepinsight/insightface/blob/master/detection/scrfd/README.md>
- <https://github.com/deepinsight/insightface/releases>
- <https://github.com/deepinsight/insightface/blob/master/python-package/docs/model_zoo.md>
- <https://github.com/deepinsight/insightface/blob/master/server/LICENSING.md>

## Local checkpoint

The default model location is outside the repository:

`~/Library/Application Support/NORYA/models/det_500m.onnx`

`NORYA_FACE_BLUR_MODEL_PATH` may select another external location. NORYA
verifies the expected SHA-256 before OpenCV loads the checkpoint. No face
recognition model, identity embedding, or identity database is used.

## Measured limitations

The frozen Phase 3 benchmark measured SCRFD-500M at 640 pixels with 100% pooled
precision and 71.4% pooled recall. It missed difficult small, profile, and
low-light faces. Mean detector latency was 9.81 ms; the measured masking stage
added 25.67 ms on the test Mac. These measurements support a lightweight
best-effort feature with prominent disclosure, not a guarantee of anonymity.
