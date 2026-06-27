"""Centralised configuration for the AI inference pipeline.

Configuration values can be supplied via environment variables (preferred
for production / Docker) or by editing the :data:`PipelineConfig` defaults.
The module exposes a ready-to-use :data:`DEFAULT_CONFIG` instance plus a
:data:`get_config()` factory that reads the environment on each call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Tuple


class Device(str, Enum):
    """Inference device."""

    CPU = "cpu"
    CUDA = "cuda"
    CUDA0 = "cuda:0"
    CUDA1 = "cuda:1"

    @classmethod
    def auto(cls) -> "Device":
        """Pick CUDA if available, otherwise fall back to CPU."""
        try:
            import torch

            return cls.CUDA if torch.cuda.is_available() else cls.CPU
        except Exception:  # pragma: no cover - torch optional at import time
            return cls.CPU


# COCO 80-class ordering used by YOLOv8 out of the box.
COCO_CLASSES: Tuple[str, ...] = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train",
    "truck", "boat", "traffic light", "fire hydrant", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep",
    "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard",
    "sports ball", "kite", "baseball bat", "baseball glove", "skateboard",
    "surfboard", "tennis racket", "bottle", "wine glass", "cup", "fork",
    "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv",
    "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave",
    "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush",
)

# A convenience subset often surfaced by the narrative engine.
PERSON_CLASSES: Tuple[str, ...] = ("person",)
VEHICLE_CLASSES: Tuple[str, ...] = (
    "car", "motorcycle", "bus", "truck", "bicycle",
)


@dataclass
class DetectorConfig:
    """Object-detector settings."""

    model_path: str = "yolov8n.pt"           # default nano weights
    onnx_path: str = ""                       # set to use ONNX runtime
    input_size: Tuple[int, int] = (640, 640)  # (h, w)
    confidence_threshold: float = 0.35
    iou_threshold: float = 0.5                # NMS IoU
    half_precision: bool = True               # FP16 on CUDA
    use_onnx: bool = False
    class_filter: Tuple[int, ...] = ()        # empty == all classes


@dataclass
class TrackerConfig:
    """ByteTrack settings."""

    match_threshold: float = 0.8
    high_confidence_threshold: float = 0.5
    low_confidence_threshold: float = 0.1
    max_time_lost: int = 30                   # frames before track deletion
    min_box_area: int = 10                    # ignore tiny boxes


@dataclass
class FaceDetectorConfig:
    """Face detector settings."""

    backend: str = "opencv_dnn"               # "opencv_dnn" | "retinaface"
    model_proto: str = ""
    model_weights: str = ""
    confidence_threshold: float = 0.5
    nms_threshold: float = 0.3
    input_size: Tuple[int, int] = (300, 300)


@dataclass
class AttributeConfig:
    """Person-attribute recognition settings."""

    n_color_clusters: int = 1
    color_sample_ratio: float = 0.6           # central crop ratio for color
    gender_model_path: str = ""
    gender_threshold: float = 0.5


@dataclass
class ZoneConfig:
    """Geofence / zone-detection settings."""

    loiter_time_seconds: float = 30.0         # min dwell time to flag loiter
    loiter_movement_threshold: float = 35.0   # max pixels moved in window


@dataclass
class ActivityConfig:
    """Activity-recognition settings."""

    history_length: int = 30                  # frames of trajectory kept
    walk_speed: float = 5.0                   # px/frame
    run_speed: float = 20.0                   # px/frame
    gathering_distance: float = 80.0          # px
    gathering_min_people: int = 3
    fighting_distance: float = 40.0           # px
    fighting_velocity: float = 15.0           # px/frame


@dataclass
class StreamConfig:
    """RTSP stream ingestion settings."""

    target_fps: int = 10
    reconnect_delay: float = 5.0
    max_reconnect_attempts: int = 0           # 0 == infinite
    buffer_size: int = 2
    transport: str = "tcp"                    # "tcp" | "udp"
    timeout_seconds: float = 15.0


@dataclass
class PipelineConfig:
    """Top-level pipeline configuration."""

    device: Device = field(default_factory=Device.auto)

    detector: DetectorConfig = field(default_factory=DetectorConfig)
    tracker: TrackerConfig = field(default_factory=TrackerConfig)
    face: FaceDetectorConfig = field(default_factory=FaceDetectorConfig)
    attributes: AttributeConfig = field(default_factory=AttributeConfig)
    zone: ZoneConfig = field(default_factory=ZoneConfig)
    activity: ActivityConfig = field(default_factory=ActivityConfig)
    stream: StreamConfig = field(default_factory=StreamConfig)

    # Per-stage enable flags. A camera profile can override these.
    enable_detection: bool = True
    enable_tracking: bool = True
    enable_face_detection: bool = False
    enable_attributes: bool = True
    enable_zones: bool = True
    enable_activity: bool = True
    enable_narrative: bool = True

    # Class catalogue used across modules.
    class_names: Tuple[str, ...] = COCO_CLASSES
    person_classes: Tuple[str, ...] = PERSON_CLASSES
    vehicle_classes: Tuple[str, ...] = VEHICLE_CLASSES

    # GPU maintenance.
    empty_cache_every: int = 0                # 0 == never, N == every N frames

    @property
    def device_str(self) -> str:
        return self.device.value


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    val = os.environ.get(name)
    return float(val) if val else default


def _env_int(name: str, default: int) -> int:
    val = os.environ.get(name)
    return int(val) if val else default


def get_config() -> PipelineConfig:
    """Build a :class:`PipelineConfig` from environment overrides.

    Environment variables understood:

    ``SV_DEVICE``                         -> Device value
    ``SV_DETECTOR_MODEL``                 -> detector.model_path
    ``SV_DETECTOR_ONNX``                  -> detector.onnx_path
    ``SV_DETECTOR_USE_ONNX``              -> detector.use_onnx
    ``SV_DETECTOR_CONF``                  -> detector.confidence_threshold
    ``SV_TRACKER_MATCH``                  -> tracker.match_threshold
    ``SV_FACE_BACKEND``                   -> face.backend
    ``SV_FACE_CONF``                      -> face.confidence_threshold
    ``SV_ZONE_LOITER``                    -> zone.loiter_time_seconds
    ``SV_STREAM_FPS``                     -> stream.target_fps
    ``SV_STREAM_RECONNECT_DELAY``         -> stream.reconnect_delay
    ``SV_ENABLE_FACE``                    -> enable_face_detection
    ``SV_ENABLE_ATTRIBUTES``              -> enable_attributes
    ``SV_ENABLE_ZONES``                   -> enable_zones
    ``SV_ENABLE_ACTIVITY``                -> enable_activity
    ``SV_ENABLE_NARRATIVE``               -> enable_narrative
    ``SV_EMPTY_CACHE_EVERY``              -> empty_cache_every
    """

    cfg = PipelineConfig()

    dev = os.environ.get("SV_DEVICE")
    if dev:
        try:
            cfg.device = Device(dev)
        except ValueError:
            cfg.device = Device.auto()

    cfg.detector.model_path = os.environ.get("SV_DETECTOR_MODEL", cfg.detector.model_path)
    cfg.detector.onnx_path = os.environ.get("SV_DETECTOR_ONNX", cfg.detector.onnx_path)
    cfg.detector.use_onnx = _env_bool("SV_DETECTOR_USE_ONNX", cfg.detector.use_onnx)
    cfg.detector.confidence_threshold = _env_float("SV_DETECTOR_CONF", cfg.detector.confidence_threshold)

    cfg.tracker.match_threshold = _env_float("SV_TRACKER_MATCH", cfg.tracker.match_threshold)

    cfg.face.backend = os.environ.get("SV_FACE_BACKEND", cfg.face.backend)
    cfg.face.confidence_threshold = _env_float("SV_FACE_CONF", cfg.face.confidence_threshold)

    cfg.zone.loiter_time_seconds = _env_float("SV_ZONE_LOITER", cfg.zone.loiter_time_seconds)

    cfg.stream.target_fps = _env_int("SV_STREAM_FPS", cfg.stream.target_fps)
    cfg.stream.reconnect_delay = _env_float("SV_STREAM_RECONNECT_DELAY", cfg.stream.reconnect_delay)

    cfg.enable_face_detection = _env_bool("SV_ENABLE_FACE", cfg.enable_face_detection)
    cfg.enable_attributes = _env_bool("SV_ENABLE_ATTRIBUTES", cfg.enable_attributes)
    cfg.enable_zones = _env_bool("SV_ENABLE_ZONES", cfg.enable_zones)
    cfg.enable_activity = _env_bool("SV_ENABLE_ACTIVITY", cfg.enable_activity)
    cfg.enable_narrative = _env_bool("SV_ENABLE_NARRATIVE", cfg.enable_narrative)
    cfg.empty_cache_every = _env_int("SV_EMPTY_CACHE_EVERY", cfg.empty_cache_every)

    return cfg


#: Module-wide default configuration instance.
DEFAULT_CONFIG: PipelineConfig = get_config()
