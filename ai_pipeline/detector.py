"""Object detection wrapper around YOLOv8.

The module exposes:

* :class:`Detection` - a small dataclass describing one detection.
* :class:`BaseDetector` - the abstract detector interface.
* :class:`ObjectDetector` - the concrete YOLOv8 implementation that supports
  both PyTorch (``.pt``) and ONNX (``.onnx``) backends and runtime model
  switching.

The implementation is thread-safe for model loading via a module-level
singleton cache keyed by ``(model_path, backend)``.
"""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config import DEFAULT_CONFIG, DetectorConfig, PipelineConfig

logger = logging.getLogger(__name__)


@dataclass
class Detection:
    """A single object detection.

    ``bbox`` is in absolute image pixel coordinates as ``(x1, y1, x2, y2)``.
    """

    bbox: Tuple[int, int, int, int]
    confidence: float
    class_id: int
    class_name: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.bbox = tuple(int(round(v)) for v in self.bbox)  # type: ignore[assignment]

    @property
    def area(self) -> int:
        x1, y1, x2, y2 = self.bbox
        return max(0, (x2 - x1)) * max(0, (y2 - y1))

    @property
    def center(self) -> Tuple[int, int]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) // 2, (y1 + y2) // 2)


class BaseDetector(ABC):
    """Abstract base class for object detectors."""

    @abstractmethod
    def load_model(self, model_path: Optional[str] = None) -> None:
        """Load (or reload) the underlying model."""

    @abstractmethod
    def detect(self, frame: np.ndarray, **kwargs: Any) -> List[Detection]:
        """Run detection on a BGR ``frame`` (HxWx3)."""

    @property
    @abstractmethod
    def class_names(self) -> Tuple[str, ...]:
        ...

    def warmup(self, input_size: Tuple[int, int] = (640, 640)) -> None:
        """Perform a dummy forward pass to populate caches."""
        dummy = np.zeros((input_size[0], input_size[1], 3), dtype=np.uint8)
        try:
            self.detect(dummy)
        except Exception:  # pragma: no cover - best effort warmup
            logger.debug("Detector warmup failed", exc_info=True)


class _ModelCache:
    """Thread-safe singleton cache for loaded models."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._models: Dict[Tuple[str, str], Any] = {}
        self._names: Dict[Tuple[str, str], Tuple[str, ...]] = {}

    def get_or_load(
        self,
        model_path: str,
        backend: str,
        loader,
    ) -> Any:
        key = (model_path, backend)
        with self._lock:
            if key not in self._models:
                logger.info("Loading detector model %s (%s)", model_path, backend)
                self._models[key] = loader(model_path)
                self._names[key] = tuple(self._extract_names(self._models[key]))
        return self._models[key]

    @staticmethod
    def _extract_names(model: Any) -> Tuple[str, ...]:
        names = getattr(model, "names", None)
        if isinstance(names, dict):
            return tuple(names[k] for k in sorted(names))
        if isinstance(names, (list, tuple)):
            return tuple(names)
        return DEFAULT_CONFIG.class_names

    def names_for(self, model_path: str, backend: str) -> Tuple[str, ...]:
        return self._names.get((model_path, backend), DEFAULT_CONFIG.class_names)

    def clear(self) -> None:
        with self._lock:
            self._models.clear()
            self._names.clear()


_MODEL_CACHE = _ModelCache()


class ObjectDetector(BaseDetector):
    """YOLOv8 (ultralytics) based object detector.

    Parameters
    ----------
    config:
        Optional detector config. Falls back to :data:`DEFAULT_CONFIG`.
    pipeline_config:
        Optional top-level pipeline config (used for device selection and
        class names).
    """

    def __init__(
        self,
        config: Optional[DetectorConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.detector
        self._device = self.pipeline_config.device_str
        self._model: Any = None
        self._current_path: Optional[str] = None
        self._current_backend: str = "pytorch"
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ #
    # Model management
    # ------------------------------------------------------------------ #
    def load_model(self, model_path: Optional[str] = None) -> None:
        """Load a model. If ``model_path`` is given, switch to that model."""
        with self._lock:
            path = model_path or (
                self.config.onnx_path if self.config.use_onnx else self.config.model_path
            )
            if not path:
                raise ValueError("No model path configured for detector")

            backend = "onnx" if (path.lower().endswith(".onnx") or self.config.use_onnx) else "pytorch"

            self._model = _MODEL_CACHE.get_or_load(
                path,
                backend,
                self._load_ultralytics_model,
            )
            self._current_path = path
            self._current_backend = backend
            logger.info(
                "Detector ready: %s (%s) on %s",
                path,
                backend,
                self._device,
            )

    @staticmethod
    def _load_ultralytics_model(path: str) -> Any:
        from ultralytics import YOLO  # imported lazily

        return YOLO(path)

    def switch_model(self, model_path: str, use_onnx: Optional[bool] = None) -> None:
        """Switch the active model at runtime.

        Parameters
        ----------
        model_path:
            Path to a ``.pt`` or ``.onnx`` weights file.
        use_onnx:
            Force the ONNX backend. ``None`` infers from the extension.
        """
        if use_onnx is not None:
            self.config.use_onnx = use_onnx
        self.config.onnx_path = model_path if (use_onnx or model_path.endswith(".onnx")) else self.config.onnx_path
        if not (use_onnx or model_path.endswith(".onnx")):
            self.config.model_path = model_path
        self.load_model(model_path)

    def export_onnx(self, output_path: Optional[str] = None) -> str:
        """Export the currently loaded PyTorch model to ONNX."""
        with self._lock:
            if self._model is None:
                self.load_model()
            output = self._model.export(format="onnx")
            if output_path and isinstance(output, str):
                import shutil

                shutil.move(output, output_path)
                return output_path
            return str(output)

    # ------------------------------------------------------------------ #
    # Inference
    # ------------------------------------------------------------------ #
    def detect(self, frame: np.ndarray, **kwargs: Any) -> List[Detection]:
        if frame is None or frame.size == 0:
            return []
        with self._lock:
            if self._model is None:
                self.load_model()
            model = self._model
            current_path = self._current_path or ""
            current_backend = self._current_backend

        conf = kwargs.pop("conf", self.config.confidence_threshold)
        iou = kwargs.pop("iou", self.config.iou_threshold)
        imgsz = kwargs.pop("imgsz", self.config.input_size[0])
        verbose = kwargs.pop("verbose", False)
        classes = kwargs.pop("classes", self.config.class_filter or None)

        results = model(
            frame,
            conf=conf,
            iou=iou,
            imgsz=imgsz,
            device=self._device,
            verbose=verbose,
            classes=classes,
            **kwargs,
        )

        names = _MODEL_CACHE.names_for(current_path, current_backend)
        detections: List[Detection] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None or len(boxes) == 0:
                continue
            xyxy = boxes.xyxy.cpu().numpy()
            confs = boxes.conf.cpu().numpy()
            cls_ids = boxes.cls.cpu().numpy().astype(int)
            for (x1, y1, x2, y2), c, cid in zip(xyxy, confs, cls_ids):
                cname = names[cid] if 0 <= cid < len(names) else str(cid)
                detections.append(
                    Detection(
                        bbox=(x1, y1, x2, y2),
                        confidence=float(c),
                        class_id=int(cid),
                        class_name=cname,
                    )
                )
        return detections

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def class_names(self) -> Tuple[str, ...]:
        if self._current_path:
            return _MODEL_CACHE.names_for(self._current_path, self._current_backend)
        return DEFAULT_CONFIG.class_names

    @property
    def model_info(self) -> Dict[str, Any]:
        return {
            "path": self._current_path,
            "backend": self._current_backend,
            "device": self._device,
        }


def cleanup_gpu() -> None:
    """Release any cached GPU memory held by torch."""
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # pragma: no cover
        logger.debug("GPU cleanup skipped", exc_info=True)
