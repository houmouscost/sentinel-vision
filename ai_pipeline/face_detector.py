"""Face detection.

Two interchangeable backends are supported:

* ``opencv_dnn``  - ships with OpenCV; uses a Caffe SSD/ResNet model.
* ``retinaface``  - the higher-accuracy :mod:`retinaface` package.

Both implement :class:`BaseFaceDetector`. A factory,
:func:`build_face_detector`, returns the backend selected by configuration.
"""

from __future__ import annotations

import logging
import os
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config import DEFAULT_CONFIG, FaceDetectorConfig, PipelineConfig

logger = logging.getLogger(__name__)


@dataclass
class FaceDetection:
    """A single face detection.

    ``bbox`` is ``(x1, y1, x2, y2)`` in absolute pixel coordinates.
    ``landmarks`` (optional) holds 5 keypoints as ``(x, y)`` tuples in the
    order ``[left_eye, right_eye, nose, mouth_left, mouth_right]``.
    """

    bbox: Tuple[int, int, int, int]
    confidence: float
    landmarks: Optional[List[Tuple[float, float]]] = None
    embedding: Optional[np.ndarray] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.bbox = tuple(int(round(v)) for v in self.bbox)  # type: ignore[assignment]

    @property
    def center(self) -> Tuple[int, int]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) // 2, (y1 + y2) // 2)


class BaseFaceDetector(ABC):
    """Abstract base class for face detectors."""

    @abstractmethod
    def load_model(self) -> None:
        ...

    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[FaceDetection]:
        ...


class _BaseSingleton(BaseFaceDetector):
    """Common singleton + thread-safety plumbing."""

    _instances: Dict[str, "_BaseSingleton"] = {}
    _instances_lock = threading.Lock()

    def __new__(cls, *args: Any, **kwargs: Any) -> "_BaseSingleton":
        key = cls.__name__
        with cls._instances_lock:
            if key not in cls._instances:
                cls._instances[key] = super().__new__(cls)
        return cls._instances[key]

    def __init__(
        self,
        config: Optional[FaceDetectorConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        # Singleton: avoid re-initialising on repeated construction.
        if getattr(self, "_initialised", False):
            return
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.face
        self._device = self.pipeline_config.device_str
        self._lock = threading.RLock()
        self._initialised = True


class OpenCVDNNDetector(_BaseSingleton):
    """OpenCV DNN face detector (Caffe SSD/ResNet-10)."""

    def load_model(self) -> None:
        with self._lock:
            if getattr(self, "_net", None) is not None:
                return
            import cv2

            proto = self.config.model_proto
            weights = self.config.model_weights
            if not proto or not weights or not os.path.exists(weights):
                # Fall back to the bundled DNN face detector that ships with
                # modern OpenCV builds (haar / res10_int8).
                logger.warning(
                    "OpenCV DNN face model paths not configured; falling back "
                    "to cv2.FaceDetectorYN if available."
                )
                try:
                    self._yn = cv2.FaceDetectorYN.create(
                        "", "", (320, 320)
                    )
                    self._net = None
                    return
                except Exception:
                    self._net = None
                    return
            self._net = cv2.dnn.readNetFromCaffe(proto, weights)
            if self._device.startswith("cuda"):
                self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_CUDA)
                self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CUDA)
            else:
                self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_DEFAULT)
                self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    def detect(self, frame: np.ndarray) -> List[FaceDetection]:
        if frame is None or frame.size == 0:
            return []
        self.load_model()
        with self._lock:
            return self._detect_locked(frame)

    def _detect_locked(self, frame: np.ndarray) -> List[FaceDetection]:
        import cv2

        h, w = frame.shape[:2]
        results: List[FaceDetection] = []

        if getattr(self, "_net", None) is not None:
            blob = cv2.dnn.blobFromImage(
                cv2.resize(frame, self.config.input_size),
                1.0,
                self.config.input_size,
                (104.0, 177.0, 123.0),
                swapRB=False,
                crop=False,
            )
            self._net.setInput(blob)
            detections = self._net.forward()
            for i in range(detections.shape[2]):
                conf = float(detections[0, 0, i, 2])
                if conf < self.config.confidence_threshold:
                    continue
                x1 = int(detections[0, 0, i, 3] * w)
                y1 = int(detections[0, 0, i, 4] * h)
                x2 = int(detections[0, 0, i, 5] * w)
                y2 = int(detections[0, 0, i, 6] * h)
                results.append(FaceDetection(bbox=(x1, y1, x2, y2), confidence=conf))
            return results

        # FaceDetectorYN fallback.
        yn = getattr(self, "_yn", None)
        if yn is not None:
            try:
                yn.setInputSize((w, h))
                _, faces = yn.detect(frame)
                for f in faces:
                    x1, y1, xw2, yh2 = int(f[0]), int(f[1]), int(f[2]), int(f[3])
                    conf = float(f[14]) if len(f) > 14 else 0.9
                    if conf < self.config.confidence_threshold:
                        continue
                    landmarks = None
                    if len(f) >= 14:
                        landmarks = [
                            (float(f[4]), float(f[5])),
                            (float(f[6]), float(f[7])),
                            (float(f[8]), float(f[9])),
                            (float(f[10]), float(f[11])),
                            (float(f[12]), float(f[13])),
                        ]
                    results.append(
                        FaceDetection(
                            bbox=(x1, y1, xw2, yh2),
                            confidence=conf,
                            landmarks=landmarks,
                        )
                    )
            except Exception:  # pragma: no cover
                logger.debug("FaceDetectorYN failed", exc_info=True)
        return results


class RetinaFaceDetector(_BaseSingleton):
    """RetinaFace detector using the ``retinaface`` python package."""

    def load_model(self) -> None:
        with self._lock:
            if getattr(self, "_model", None) is not None:
                return
            from retinaface import RetinaFace  # type: ignore

            self._model = RetinaFace

    def detect(self, frame: np.ndarray) -> List[FaceDetection]:
        if frame is None or frame.size == 0:
            return []
        self.load_model()
        with self._lock:
            from retinaface import RetinaFace  # type: ignore

            try:
                resp = RetinaFace.detect_faces(frame, threshold=self.config.confidence_threshold)
            except Exception:  # pragma: no cover
                logger.debug("RetinaFace inference failed", exc_info=True)
                return []

            if not isinstance(resp, dict):
                return []

            results: List[FaceDetection] = []
            for _, face in resp.items():
                x1, y1, x2, y2 = (int(v) for v in face["facial_area"])
                conf = float(face["score"])
                landmarks = None
                lm = face.get("landmarks")
                if lm:
                    landmarks = [
                        tuple(lm.get(k, (0.0, 0.0)))
                        for k in ("left_eye", "right_eye", "nose", "mouth_left", "mouth_right")
                    ]
                results.append(
                    FaceDetection(bbox=(x1, y1, x2, y2), confidence=conf, landmarks=landmarks)
                )
            return results


def build_face_detector(
    config: Optional[FaceDetectorConfig] = None,
    pipeline_config: Optional[PipelineConfig] = None,
) -> BaseFaceDetector:
    """Factory that returns the configured face-detector backend."""
    pipeline_config = pipeline_config or DEFAULT_CONFIG
    config = config or pipeline_config.face
    backend = (config.backend or "opencv_dnn").lower()
    if backend == "retinaface":
        return RetinaFaceDetector(config=config, pipeline_config=pipeline_config)
    return OpenCVDNNDetector(config=config, pipeline_config=pipeline_config)


class FaceDetector(BaseFaceDetector):
    """Public face detector facade.

    Delegates to the backend chosen via :class:`FaceDetectorConfig`.
    This is the class external code should import.
    """

    def __init__(
        self,
        config: Optional[FaceDetectorConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        self._impl = build_face_detector(config, pipeline_config)

    def load_model(self) -> None:
        self._impl.load_model()

    def detect(self, frame: np.ndarray) -> List[FaceDetection]:
        return self._impl.detect(frame)

    @property
    def backend(self) -> str:
        return type(self._impl).__name__
