"""Multi-object tracking wrapper around ByteTrack.

Exposes:

* :class:`Track` - dataclass describing one tracked object.
* :class:`BaseTracker` - abstract tracker interface.
* :class:`MultiObjectTracker` - concrete ByteTrack-backed implementation.

The tracker keeps internal state and is therefore **not** thread-safe; one
instance should be created per camera stream.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np

from .config import DEFAULT_CONFIG, PipelineConfig, TrackerConfig
from .detector import Detection

logger = logging.getLogger(__name__)


@dataclass
class Track:
    """A tracked object with a persistent ID."""

    track_id: int
    bbox: Tuple[int, int, int, int]
    class_name: str
    confidence: float
    class_id: int = -1
    velocity: Tuple[float, float] = (0.0, 0.0)
    age: int = 0                                  # frames alive
    hit_streak: int = 0
    time_since_update: int = 0
    history: List[Tuple[int, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.bbox = tuple(int(round(v)) for v in self.bbox)  # type: ignore[assignment]

    @property
    def center(self) -> Tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def speed(self) -> float:
        return float(np.hypot(*self.velocity))


class BaseTracker(ABC):
    """Abstract base class for multi-object trackers."""

    @abstractmethod
    def update(self, detections: List[Detection], frame: Optional[np.ndarray] = None) -> List[Track]:
        """Advance the tracker one frame and return active tracks."""

    @abstractmethod
    def reset(self) -> None:
        """Clear all tracker state."""

    @property
    @abstractmethod
    def active_tracks(self) -> List[Track]:
        ...


class MultiObjectTracker(BaseTracker):
    """ByteTrack-backed multi-object tracker.

    Uses ``ultralytics``'s built-in ByteTrack integration when available
    (it ships a fast, NumPy-based implementation). If ultralytics is not
    installed, a lightweight, self-contained IoU + velocity tracker kicks
    in so the pipeline remains usable in minimal environments.
    """

    def __init__(
        self,
        config: Optional[TrackerConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
        history_length: int = 30,
    ) -> None:
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.tracker
        self._history_length = history_length
        self._active: List[Track] = []
        self._next_id = 1
        self._centroids: Dict[int, Tuple[float, float]] = {}
        self._frame_index = 0
        self._track_history: Dict[int, Deque[Tuple[float, float]]] = {}
        self._bytetrack = self._load_bytetrack()

    # ------------------------------------------------------------------ #
    # Backend loading
    # ------------------------------------------------------------------ #
    def _load_bytetrack(self) -> Any:
        """Try to load ultralytics' ByteTrack implementation."""
        try:
            from ultralytics.trackers.bot_sort import Botsort  # noqa: F401
        except Exception:  # pragma: no cover
            pass
        try:
            from ultralytics.tracker import track  # noqa: F401
        except Exception:  # pragma: no cover
            pass
        try:
            # Newer ultralytics layouts
            from ultralytics.trackers.byte_tracker import BYTETrackerArgs  # type: ignore
            from ultralytics.trackers.byte_tracker import BYTETracker as _BT  # type: ignore

            args = BYTETrackerArgs()
            args.match_thresh = self.config.match_threshold
            args.track_thresh = self.config.high_confidence_threshold
            args.new_track_thresh = self.config.high_confidence_threshold
            args.track_buffer = self.config.max_time_lost
            return _BT(args)
        except Exception:
            logger.info(
                "ultralytics ByteTrack unavailable; using fallback IoU tracker"
            )
            return None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def update(self, detections: List[Detection], frame: Optional[np.ndarray] = None) -> List[Track]:
        self._frame_index += 1

        # Filter weak/tiny detections up front.
        detections = [
            d for d in detections
            if d.confidence >= self.config.low_confidence_threshold
            and (d.bbox[2] - d.bbox[0]) * (d.bbox[3] - d.bbox[1]) >= self.config.min_box_area
        ]

        if self._bytetrack is not None and frame is not None:
            tracks = self._update_bytetrack(detections, frame)
        else:
            tracks = self._update_fallback(detections)

        self._active = tracks
        return tracks

    def reset(self) -> None:
        self._active = []
        self._centroids = {}
        self._next_id = 1
        self._frame_index = 0

    @property
    def active_tracks(self) -> List[Track]:
        return list(self._active)

    # ------------------------------------------------------------------ #
    # ByteTrack path
    # ------------------------------------------------------------------ #
    def _update_bytetrack(self, detections: List[Detection], frame: np.ndarray) -> List[Track]:
        """Drive ultralytics ByteTrack directly with a detection array."""
        import numpy as np

        if not detections:
            det_arr = np.zeros((0, 6), dtype=np.float32)
        else:
            det_arr = np.array(
                [
                    [d.bbox[0], d.bbox[1], d.bbox[2], d.bbox[3], d.confidence, d.class_id]
                    for d in detections
                ],
                dtype=np.float32,
            )

        try:
            raw = self._bytetrack.update(det_arr, [frame])
        except Exception:  # pragma: no cover
            logger.debug("ByteTrack update failed, falling back", exc_info=True)
            return self._update_fallback(detections)

        tracks: List[Track] = []
        for t in raw:
            tid = int(t[4]) if len(t) > 4 else -1
            cls_id = int(t[5]) if len(t) > 5 else -1
            bbox = (t[0], t[1], t[2], t[3])
            cname = self._class_name(cls_id, detections)
            conf = float(t[6]) if len(t) > 6 else 0.0
            vx, vy = self._update_velocity(tid, bbox)
            tracks.append(self._make_track(tid, bbox, cname, conf, cls_id, vx, vy))
        return tracks

    # ------------------------------------------------------------------ #
    # Fallback IoU + velocity tracker (always available)
    # ------------------------------------------------------------------ #
    def _update_fallback(self, detections: List[Detection]) -> List[Track]:
        high = [d for d in detections if d.confidence >= self.config.high_confidence_threshold]
        low = [d for d in detections if d.confidence < self.config.high_confidence_threshold]

        # Greedy IoU matching against existing tracks.
        matched, unmatched_tracks, _ = self._associate(self._active, high)

        new_tracks: List[Track] = []
        for track, det in matched:
            prev_center = self._centroids.get(track.track_id, det.center)
            cx, cy = det.center
            vx = cx - prev_center[0]
            vy = cy - prev_center[1]
            self._centroids[track.track_id] = (cx, cy)
            history = track.history[-self._history_length + 1:] + [det.center]
            new_tracks.append(Track(
                track_id=track.track_id,
                bbox=det.bbox,
                class_name=det.class_name,
                confidence=det.confidence,
                class_id=det.class_id,
                velocity=(vx, vy),
                age=track.age + 1,
                hit_streak=track.hit_streak + 1,
                time_since_update=0,
                history=history,
            ))

        # Second-pass association for low-confidence detections.
        if low:
            second_matched, _, unmatched_low = self._associate(
                [t for t in self._active if any(t.track_id == n.track_id for n in new_tracks) is False],
                low,
            )
            for track, det in second_matched:
                cx, cy = det.center
                prev_center = self._centroids.get(track.track_id, det.center)
                vx = cx - prev_center[0]
                vy = cy - prev_center[1]
                self._centroids[track.track_id] = (cx, cy)
                new_tracks.append(Track(
                    track_id=track.track_id,
                    bbox=det.bbox,
                    class_name=det.class_name,
                    confidence=det.confidence,
                    class_id=det.class_id,
                    velocity=(vx, vy),
                    age=track.age + 1,
                    hit_streak=1,
                    time_since_update=0,
                ))

        # Unmatched detections become new tracks.
        seen_ids = {t.track_id for t in new_tracks}
        for det in high:
            if any(det is d for _, d in matched):
                continue
            tid = self._next_id
            self._next_id += 1
            self._centroids[tid] = det.center
            new_tracks.append(Track(
                track_id=tid,
                bbox=det.bbox,
                class_name=det.class_name,
                confidence=det.confidence,
                class_id=det.class_id,
                velocity=(0.0, 0.0),
                age=1,
                hit_streak=1,
                history=[det.center],
            ))

        # Age out tracks that disappeared.
        max_lost = self.config.max_time_lost
        for old in self._active:
            if old.track_id in seen_ids:
                continue
            if old.time_since_update + 1 <= max_lost:
                new_tracks.append(Track(
                    track_id=old.track_id,
                    bbox=old.bbox,
                    class_name=old.class_name,
                    confidence=old.confidence,
                    class_id=old.class_id,
                    velocity=old.velocity,
                    age=old.age + 1,
                    hit_streak=0,
                    time_since_update=old.time_since_update + 1,
                    history=old.history,
                ))
            else:
                self._centroids.pop(old.track_id, None)

        return new_tracks

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _associate(
        self,
        tracks: List[Track],
        detections: List[Detection],
    ) -> Tuple[List[Tuple[Track, Detection]], List[Track], List[Detection]]:
        matched: List[Tuple[Track, Detection]] = []
        if not tracks or not detections:
            return matched, list(tracks), list(detections)

        pairs = []
        for t in tracks:
            for d in detections:
                iou = _iou(t.bbox, d.bbox)
                if iou >= 0.3:
                    pairs.append((iou, t, d))
        pairs.sort(key=lambda p: p[0], reverse=True)

        used_tracks: set = set()
        used_dets: set = set()
        for iou, t, d in pairs:
            if id(t) in used_tracks or id(d) in used_dets:
                continue
            matched.append((t, d))
            used_tracks.add(id(t))
            used_dets.add(id(d))

        unmatched_tracks = [t for t in tracks if id(t) not in used_tracks]
        unmatched_dets = [d for d in detections if id(d) not in used_dets]
        return matched, unmatched_tracks, unmatched_dets

    def _update_velocity(self, tid: int, bbox: Tuple[int, int, int, int]) -> Tuple[float, float]:
        x1, y1, x2, y2 = bbox
        center = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        prev = self._centroids.get(tid)
        self._centroids[tid] = center
        if prev is None:
            return (0.0, 0.0)
        return (center[0] - prev[0], center[1] - prev[1])

    def _make_track(
        self,
        tid: int,
        bbox: Tuple[int, int, int, int],
        cname: str,
        conf: float,
        cls_id: int,
        vx: float,
        vy: float,
    ) -> Track:
        history = self._track_history.setdefault(tid, deque(maxlen=self._history_length))
        x1, y1, x2, y2 = bbox
        history.append(((x1 + x2) / 2.0, (y1 + y2) / 2.0))
        return Track(
            track_id=tid,
            bbox=bbox,
            class_name=cname,
            confidence=conf,
            class_id=cls_id,
            velocity=(vx, vy),
            history=list(history),
        )

    def _class_name(self, cls_id: int, detections: List[Detection]) -> str:
        for d in detections:
            if d.class_id == cls_id:
                return d.class_name
        names = self.pipeline_config.class_names
        return names[cls_id] if 0 <= cls_id < len(names) else str(cls_id)


def _iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    iw = max(0, inter_x2 - inter_x1)
    ih = max(0, inter_y2 - inter_y1)
    inter = iw * ih
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0
