"""SurveillancePipeline - the top-level orchestrator.

Chains every stage of the analytics pipeline for a single frame:

    detect -> track -> face -> attributes -> zone -> activity -> narrative

Each stage can be enabled/disabled via :class:`PipelineConfig`. Model
components are cached as singletons and are thread-safe to load.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from .activity_recognizer import Activity, ActivityRecognizer
from .attribute_recognizer import AttributeResult, AttributeRecognizer
from .config import DEFAULT_CONFIG, PipelineConfig
from .detector import Detection, ObjectDetector, cleanup_gpu
from .face_detector import FaceDetection, FaceDetector
from .narrative_generator import NarrativeContext, NarrativeGenerator
from .tracker import MultiObjectTracker, Track
from .zone_detector import Zone, ZoneDetector, ZoneEvent

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class PersonAttributes:
    track_id: int
    bbox: tuple
    result: AttributeResult


@dataclass
class PipelineResult:
    """Everything the pipeline produces for one frame."""

    camera_id: str
    frame_index: int
    timestamp: float
    detections: List[Detection] = field(default_factory=list)
    tracks: List[Track] = field(default_factory=list)
    faces: List[FaceDetection] = field(default_factory=list)
    person_attributes: List[PersonAttributes] = field(default_factory=list)
    zone_events: List[ZoneEvent] = field(default_factory=list)
    activities: List[Activity] = field(default_factory=list)
    narrative: str = ""
    metrics: Dict[str, float] = field(default_factory=dict)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def summary(self) -> Dict[str, Any]:
        return {
            "camera_id": self.camera_id,
            "frame_index": self.frame_index,
            "timestamp": self.timestamp,
            "n_detections": len(self.detections),
            "n_tracks": len(self.tracks),
            "n_faces": len(self.faces),
            "n_zone_events": len(self.zone_events),
            "n_activities": len(self.activities),
            "narrative": self.narrative,
            "metrics": self.metrics,
            "ok": self.ok,
        }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
class SurveillancePipeline:
    """The frame-processing orchestrator.

    Parameters
    ----------
    config:
        Optional :class:`PipelineConfig`. Defaults to
        :data:`ai_pipeline.config.DEFAULT_CONFIG`.
    detector / tracker / ... :
        Optional pre-built components. Useful for tests or for swapping
        implementations.
    """

    _singleton_lock = threading.Lock()
    _singleton: Optional["SurveillancePipeline"] = None

    def __init__(
        self,
        config: Optional[PipelineConfig] = None,
        *,
        detector: Optional[ObjectDetector] = None,
        tracker: Optional[MultiObjectTracker] = None,
        face_detector: Optional[FaceDetector] = None,
        attribute_recognizer: Optional[AttributeRecognizer] = None,
        zone_detector: Optional[ZoneDetector] = None,
        activity_recognizer: Optional[ActivityRecognizer] = None,
        narrative_generator: Optional[NarrativeGenerator] = None,
    ) -> None:
        self.config = config or DEFAULT_CONFIG

        # Components are lazily initialised so importing the package does
        # not require every heavyweight dependency to be present.
        self._detector = detector
        self._tracker = tracker
        self._face_detector = face_detector
        self._attribute_recognizer = attribute_recognizer
        self._zone_detector = zone_detector
        self._activity_recognizer = activity_recognizer
        self._narrative_generator = narrative_generator

        # Per-camera state.
        self._trackers: Dict[str, MultiObjectTracker] = {}
        self._track_history: Dict[str, Dict[int, deque]] = {}
        self._frame_counters: Dict[str, int] = {}
        self._lock = threading.RLock()

        self._frame_count_since_cache = 0

    # ------------------------------------------------------------------ #
    # Singleton accessor (thread-safe).
    # ------------------------------------------------------------------ #
    @classmethod
    def get_instance(cls, config: Optional[PipelineConfig] = None) -> "SurveillancePipeline":
        """Return a process-wide singleton pipeline.

        Subsequent calls return the same instance. Pass ``config`` only on
        the first call.
        """
        with cls._singleton_lock:
            if cls._singleton is None:
                cls._singleton = cls(config=config)
            return cls._singleton

    @classmethod
    def reset_singleton(cls) -> None:
        with cls._singleton_lock:
            cls._singleton = None

    # ------------------------------------------------------------------ #
    # Lazy component accessors
    # ------------------------------------------------------------------ #
    @property
    def detector(self) -> ObjectDetector:
        if self._detector is None:
            self._detector = ObjectDetector(pipeline_config=self.config)
        return self._detector

    @property
    def tracker(self) -> MultiObjectTracker:
        if self._tracker is None:
            self._tracker = MultiObjectTracker(pipeline_config=self.config)
        return self._tracker

    @property
    def face_detector(self) -> FaceDetector:
        if self._face_detector is None:
            self._face_detector = FaceDetector(pipeline_config=self.config)
        return self._face_detector

    @property
    def attribute_recognizer(self) -> AttributeRecognizer:
        if self._attribute_recognizer is None:
            self._attribute_recognizer = AttributeRecognizer(pipeline_config=self.config)
        return self._attribute_recognizer

    @property
    def zone_detector(self) -> ZoneDetector:
        if self._zone_detector is None:
            self._zone_detector = ZoneDetector(pipeline_config=self.config)
        return self._zone_detector

    @property
    def activity_recognizer(self) -> ActivityRecognizer:
        if self._activity_recognizer is None:
            self._activity_recognizer = ActivityRecognizer(pipeline_config=self.config)
        return self._activity_recognizer

    @property
    def narrative_generator(self) -> NarrativeGenerator:
        if self._narrative_generator is None:
            self._narrative_generator = NarrativeGenerator()
        return self._narrative_generator

    # ------------------------------------------------------------------ #
    # Per-camera tracker / history
    # ------------------------------------------------------------------ #
    def _get_tracker(self, camera_id: str) -> MultiObjectTracker:
        if camera_id not in self._trackers:
            self._trackers[camera_id] = MultiObjectTracker(pipeline_config=self.config)
            self._track_history[camera_id] = {}
            self._frame_counters[camera_id] = 0
        return self._trackers[camera_id]

    def _update_history(self, camera_id: str, tracks: List[Track]) -> Dict[int, List[Track]]:
        history = self._track_history.setdefault(camera_id, {})
        max_len = max(1, self.config.activity.history_length)
        active = {t.track_id for t in tracks}
        for track in tracks:
            buf = history.setdefault(track.track_id, deque(maxlen=max_len))
            buf.append(track)
        # Prune disappeared tracks.
        for tid in list(history.keys()):
            if tid not in active:
                history.pop(tid, None)
        return {tid: list(buf) for tid, buf in history.items()}

    # ------------------------------------------------------------------ #
    # Stage: detection
    # ------------------------------------------------------------------ #
    def _run_detection(self, frame: np.ndarray) -> List[Detection]:
        if not self.config.enable_detection:
            return []
        return self.detector.detect(frame)

    # ------------------------------------------------------------------ #
    # Stage: tracking
    # ------------------------------------------------------------------ #
    def _run_tracking(
        self,
        camera_id: str,
        frame: np.ndarray,
        detections: List[Detection],
    ) -> List[Track]:
        if not self.config.enable_tracking:
            # Synthesise ephemeral tracks from raw detections.
            return [
                Track(
                    track_id=-i - 1,
                    bbox=d.bbox,
                    class_name=d.class_name,
                    confidence=d.confidence,
                    class_id=d.class_id,
                )
                for i, d in enumerate(detections)
            ]
        tracker = self._get_tracker(camera_id)
        return tracker.update(detections, frame=frame)

    # ------------------------------------------------------------------ #
    # Stage: face detection
    # ------------------------------------------------------------------ #
    def _run_face_detection(self, frame: np.ndarray) -> List[FaceDetection]:
        if not self.config.enable_face_detection:
            return []
        try:
            return self.face_detector.detect(frame)
        except Exception:
            logger.warning("Face detection failed", exc_info=True)
            return []

    # ------------------------------------------------------------------ #
    # Stage: attribute recognition
    # ------------------------------------------------------------------ #
    def _run_attributes(self, frame: np.ndarray, tracks: List[Track]) -> List[PersonAttributes]:
        if not self.config.enable_attributes:
            return []
        results: List[PersonAttributes] = []
        person_classes = self.config.person_classes
        for track in tracks:
            if track.class_name.lower() not in person_classes:
                continue
            crop = _crop(frame, track.bbox)
            if crop is None or crop.size == 0:
                continue
            try:
                attr = self.attribute_recognizer.recognize(crop)
            except Exception:
                logger.debug("Attribute recognition failed for track %s", track.track_id, exc_info=True)
                continue
            results.append(PersonAttributes(track_id=track.track_id, bbox=track.bbox, result=attr))
        return results

    # ------------------------------------------------------------------ #
    # Stage: zone detection
    # ------------------------------------------------------------------ #
    def _run_zones(
        self,
        camera_id: str,
        tracks: List[Track],
        zones: List[Zone],
        timestamp: float,
    ) -> List[ZoneEvent]:
        if not self.config.enable_zones or not zones:
            return []
        return self.zone_detector.check_zones(
            tracks, zones, timestamp=timestamp, camera_id=camera_id
        )

    # ------------------------------------------------------------------ #
    # Stage: activity recognition
    # ------------------------------------------------------------------ #
    def _run_activity(
        self,
        camera_id: str,
        history: Dict[int, List[Track]],
        timestamp: float,
    ) -> List[Activity]:
        if not self.config.enable_activity:
            return []
        return self.activity_recognizer.recognize(history, timestamp=timestamp)

    # ------------------------------------------------------------------ #
    # Stage: narrative
    # ------------------------------------------------------------------ #
    def _run_narrative(
        self,
        camera_id: str,
        zone_events: List[ZoneEvent],
        activities: List[Activity],
        tracks: List[Track],
        timestamp: float,
    ) -> str:
        if not self.config.enable_narrative:
            return ""
        events: List[Any] = list(zone_events) + list(activities)
        if not events:
            return ""
        context = NarrativeContext(
            camera_id=camera_id,
            timestamp=timestamp,
            nearby_objects=[
                t.class_name for t in tracks
                if t.class_name.lower() in self.config.vehicle_classes
            ][:3],
        )
        try:
            return self.narrative_generator.generate(events, context)
        except Exception:
            logger.warning("Narrative generation failed", exc_info=True)
            return ""

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #
    def process(
        self,
        frame: np.ndarray,
        camera_id: str = "default",
        zones: Optional[List[Zone]] = None,
        frame_index: Optional[int] = None,
    ) -> PipelineResult:
        """Process a single frame end-to-end and return a :class:`PipelineResult`."""
        if frame is None or frame.size == 0:
            return PipelineResult(
                camera_id=camera_id,
                frame_index=frame_index or 0,
                timestamp=time.time(),
                error="empty frame",
            )

        with self._lock:
            ts = time.time()
            idx = frame_index if frame_index is not None else self._frame_counters.get(camera_id, 0)
            self._frame_counters[camera_id] = idx + 1

            metrics: Dict[str, float] = {}
            result = PipelineResult(
                camera_id=camera_id,
                frame_index=idx,
                timestamp=ts,
            )

            try:
                t0 = time.perf_counter()
                detections = self._run_detection(frame)
                metrics["detect_ms"] = (time.perf_counter() - t0) * 1000.0
                result.detections = detections

                t0 = time.perf_counter()
                tracks = self._run_tracking(camera_id, frame, detections)
                metrics["track_ms"] = (time.perf_counter() - t0) * 1000.0
                result.tracks = tracks

                history = self._update_history(camera_id, tracks)

                if self.config.enable_face_detection:
                    t0 = time.perf_counter()
                    result.faces = self._run_face_detection(frame)
                    metrics["face_ms"] = (time.perf_counter() - t0) * 1000.0

                if self.config.enable_attributes:
                    t0 = time.perf_counter()
                    result.person_attributes = self._run_attributes(frame, tracks)
                    metrics["attr_ms"] = (time.perf_counter() - t0) * 1000.0

                if self.config.enable_zones:
                    t0 = time.perf_counter()
                    result.zone_events = self._run_zones(
                        camera_id, tracks, zones or [], ts
                    )
                    metrics["zone_ms"] = (time.perf_counter() - t0) * 1000.0

                if self.config.enable_activity:
                    t0 = time.perf_counter()
                    result.activities = self._run_activity(camera_id, history, ts)
                    metrics["activity_ms"] = (time.perf_counter() - t0) * 1000.0

                if self.config.enable_narrative:
                    t0 = time.perf_counter()
                    result.narrative = self._run_narrative(
                        camera_id,
                        result.zone_events,
                        result.activities,
                        tracks,
                        ts,
                    )
                    metrics["narrative_ms"] = (time.perf_counter() - t0) * 1000.0

                metrics["total_ms"] = sum(metrics.values())
                result.metrics = metrics

                # GPU maintenance.
                self._frame_count_since_cache += 1
                if self.config.empty_cache_every and (
                    self._frame_count_since_cache % self.config.empty_cache_every == 0
                ):
                    cleanup_gpu()

            except Exception as exc:  # pragma: no cover
                logger.exception("Pipeline error for camera %s", camera_id)
                result.error = str(exc)

            return result

    # ------------------------------------------------------------------ #
    # Maintenance
    # ------------------------------------------------------------------ #
    def reset_camera(self, camera_id: str) -> None:
        """Clear all per-camera state (trackers, history, counters)."""
        with self._lock:
            self._trackers.pop(camera_id, None)
            self._track_history.pop(camera_id, None)
            self._frame_counters.pop(camera_id, None)
            self.zone_detector.reset(camera_id)

    def reset_all(self) -> None:
        with self._lock:
            self._trackers.clear()
            self._track_history.clear()
            self._frame_counters.clear()
            self.zone_detector.reset()

    def release(self) -> None:
        """Release models and free GPU memory."""
        cleanup_gpu()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _crop(frame: np.ndarray, bbox: tuple) -> Optional[np.ndarray]:
    if frame is None or frame.size == 0:
        return None
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox
    x1 = max(0, min(int(x1), w))
    y1 = max(0, min(int(y1), h))
    x2 = max(0, min(int(x2), w))
    y2 = max(0, min(int(y2), h))
    if x2 <= x1 or y2 <= y1:
        return None
    return frame[y1:y2, x1:x2]
