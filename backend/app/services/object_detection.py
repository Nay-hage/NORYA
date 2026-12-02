from ultralytics import YOLO

from backend.app.core.config import YOLO_CONFIDENCE_THRESHOLD, YOLO_MODEL

try:
    object_detector = YOLO(str(YOLO_MODEL))
except Exception as error:
    print(f"YOLO initialization failed: {error}")
    object_detector = None


class DetectionDetails(list):
    """Persisted detections plus every instance from the same inference."""

    def __init__(self, values=(), *, all_instances=()):
        super().__init__(values)
        self.all_instances = tuple(dict(item) for item in all_instances)


def detect_object_details(frame):
    if object_detector is None:
        return []

    try:
        detection_results = object_detector.predict(
            frame,
            device="cpu",
            conf=YOLO_CONFIDENCE_THRESHOLD,
            verbose=False,
        )
        all_instances = []
        object_details = []
        object_names = set()

        for result in detection_results:
            for box in result.boxes:
                class_id = int(box.cls.item())
                object_name = result.names[class_id]

                coordinates = box.xyxy[0].tolist()
                instance = {
                    "label": object_name,
                    "confidence": float(box.conf.item()),
                    "bbox_x_min": float(coordinates[0]),
                    "bbox_y_min": float(coordinates[1]),
                    "bbox_x_max": float(coordinates[2]),
                    "bbox_y_max": float(coordinates[3]),
                }
                all_instances.append(instance)
                if object_name in object_names:
                    continue
                object_details.append(instance)
                object_names.add(object_name)

        return DetectionDetails(
            object_details,
            all_instances=all_instances,
        )
    except Exception as error:
        print(f"Object detection failed: {error}")

    return []


def detect_objects(frame):
    object_details = detect_object_details(frame)

    if object_details:
        return ", ".join(item["label"] for item in object_details)

    return None
