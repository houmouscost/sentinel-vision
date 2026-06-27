"""Activity / action recognition from track trajectories.

Activities are recognised from object kinematics and spatial reasoning -
no video-classification model is required. The set currently supported:

* ``walking``      - moderate velocity, consistent direction.
* ``running``      - high velocity.
* ``standing``     - very low velocity over a window.
* ``loitering``    - low velocity + long dwell + erratic direction.
* ``gathering``    - N+ people within a small radius.
* ``fighting``     - close proximity + high relative velocity (proxy).
* ``falling``      - sharp vertical drop of a person's centroid.

The implementation is intentionally pluggable: subclass
:class:`BaseActivityRecognizer` to swap in a learned model later.
"""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np

from .config import ActivityConfig, DEFAULT_CONFIG, PipelineConfig
from .tracker import Track

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
class ActivityType(str, Enum):
    WALKING = "walking"
    RUNNING = "running"
    STANDING = "standing"
    LOITERING = "loitering"
    GATHERING = "gathering"
    FIGHTING = "fighting"
    FALLING = "falling"
    UNKNOWN = "unknown"


@dataclass
class Activity:
    """A recognised activity for one or more tracks."""

    activity_type: ActivityType
    track_ids: List[int]
    confidence: float
    description: str = ""
    timestamp: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{self.activity_type.value}({self.track_ids}, {self.confidence:.2f})"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _track_speed(track: Track) -> float:
    return track.speed


def _trajectory_length(history: List[Tuple[float, float]]) -> float:
    if len(history) < 2:
        return 0.0
    pts = np.asarray(history, dtype=np.float32)
    diffs = np.diff(pts, axis=0)
    return float(np.hypot(diffs[:, 0], diffs[:, 1]).sum())


def _displacement(history: List[Tuple[float, float]]) -> Tuple[float, float]:
    if len(history) < 2:
        return (0.0, 0.0)
    return (history[-1][0] - history[0][0], history[-1][1] - history[0][1])


def _direction_changes(history: List[Tuple[float, float]]) -> int:
    """Count sign flips in the velocity direction (proxy for erratic motion)."""
    if len(history) < 4:
        return 0
    pts = np.asarray(history, dtype=np.float32)
    vel = np.diff(pts, axis=0)
    # Direction angles per step.
    angles = np.arctan2(vel[:, 1], vel[:, 0])
    changes = 0
    for i in range(1, len(angles)):
        diff = abs(angles[i] - angles[i - 1])
        diff = min(diff, 2 * math.pi - diff)
        if diff > math.pi / 2:  # >90 degrees counts as a reversal
            changes += 1
    return changes


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------
class BaseActivityRecognizer(ABC):
    """Abstract base class for activity recognizers."""

    @abstractmethod
    def recognize(
        self,
        tracks_history: Dict[int, List[Track]],
        timestamp: Optional[float] = None,
    ) -> List[Activity]:
        ...


# ---------------------------------------------------------------------------
# Default implementation
# ---------------------------------------------------------------------------
class ActivityRecognizer(BaseActivityRecognizer):
    """Trajectory + spatial-reasoning based activity recognizer.

    ``tracks_history`` is expected to be ``{track_id: [Track, Track, ...]}``
    ordered from oldest to newest. The :class:`SurveillancePipeline`
    maintains this history per camera.
    """

    def __init__(
        self,
        config: Optional[ActivityConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.activity
        self._window: Dict[int, Deque[Track]] = {}

    # ------------------------------------------------------------------ #
    def update_history(self, tracks: List[Track]) -> None:
        """Record the current frame's tracks into the rolling window."""
        max_len = max(1, self.config.history_length)
        for track in tracks:
            buf = self._window.setdefault(track.track_id, deque(maxlen=max_len))
            buf.append(track)
        # Prune disappeared tracks occasionally.
        live = {t.track_id for t in tracks}
        for tid in list(self._window.keys()):
            if tid not in live and len(self._window[tid]) == 0:
                self._window.pop(tid, None)

    # ------------------------------------------------------------------ #
    def recognize(
        self,
        tracks_history: Optional[Dict[int, List[Track]]] = None,
        timestamp: Optional[float] = None,
    ) -> List[Activity]:
        history = tracks_history or {tid: list(buf) for tid, buf in self._window.items()}
        if not history:
            return []

        import time

        ts = timestamp if timestamp is not None else time.time()
        activities: List[Activity] = []

        # 1. Per-track kinematic activities.
        for track_id, traj in history.items():
            if not traj:
                continue
            latest = traj[-1]
            activity = self._classify_single(track_id, traj, latest, ts)
            if activity is not None:
                activities.append(activity)

        # 2. Multi-track spatial activities (gathering / fighting).
        activities.extend(self._classify_group(history, ts))

        return activities

    # ------------------------------------------------------------------ #
    def _classify_single(
        self,
        track_id: int,
        traj: List[Track],
        latest: Track,
        ts: float,
    ) -> Optional[Activity]:
        speed = latest.speed
        history_points = [t.center for t in traj]
        dwell = len(traj)
        direction_changes = _direction_changes(history_points)

        # Falling: sharp downward centroid drop.
        if self._is_falling(traj):
            return Activity(
                activity_type=ActivityType.FALLING,
                track_ids=[track_id],
                confidence=0.6,
                description=f"Track #{track_id} appears to have fallen.",
                timestamp=ts,
            )

        # Loitering: low velocity + erratic direction over a window.
        if (
            dwell >= max(10, self.config.history_length // 2)
            and speed < self.config.walk_speed * 0.5
            and direction_changes >= 3
        ):
            return Activity(
                activity_type=ActivityType.LOITERING,
                track_ids=[track_id],
                confidence=min(0.95, 0.5 + direction_changes * 0.1),
                description=f"Track #{track_id} is loitering near ({latest.center[0]:.0f}, {latest.center[1]:.0f}).",
                timestamp=ts,
            )

        # Running.
        if speed >= self.config.run_speed:
            return Activity(
                activity_type=ActivityType.RUNNING,
                track_ids=[track_id],
                confidence=min(0.95, 0.5 + speed / 100.0),
                description=f"Track #{track_id} is running (speed={speed:.1f}px/f).",
                timestamp=ts,
            )

        # Walking.
        if speed >= self.config.walk_speed:
            return Activity(
                activity_type=ActivityType.WALKING,
                track_ids=[track_id],
                confidence=min(0.9, 0.5 + speed / 40.0),
                description=f"Track #{track_id} is walking (speed={speed:.1f}px/f).",
                timestamp=ts,
            )

        # Standing (low velocity + short dwell).
        if speed < self.config.walk_speed * 0.3 and dwell >= 3:
            return Activity(
                activity_type=ActivityType.STANDING,
                track_ids=[track_id],
                confidence=0.7,
                description=f"Track #{track_id} is standing still.",
                timestamp=ts,
            )

        return None

    # ------------------------------------------------------------------ #
    def _is_falling(self, traj: List[Track]) -> bool:
        if len(traj) < 5:
            return False
        recent = traj[-5:]
        ys = [t.center[1] for t in recent]
        # Significant downward motion (>40px) over a short window with
        # limited horizontal motion.
        dy = ys[-1] - ys[0]
        xs = [t.center[0] for t in recent]
        dx = abs(xs[-1] - xs[0])
        return dy > 40 and dx < 25

    # ------------------------------------------------------------------ #
    def _classify_group(
        self,
        history: Dict[int, List[Track]],
        ts: float,
    ) -> List[Activity]:
        activities: List[Activity] = []
        # Only consider tracks with a recent sample.
        live: List[Tuple[int, Track]] = []
        for tid, traj in history.items():
            if traj:
                live.append((tid, traj[-1]))
        if len(live) < 2:
            return activities

        for i in range(len(live)):
            for j in range(i + 1, len(live)):
                t1_id, t1 = live[i]
                t2_id, t2 = live[j]
                d = _pair_distance(t1, t2)
                rel_v = _pair_relative_speed(t1, t2)

                # Fighting: close proximity + high relative velocity.
                if (
                    d <= self.config.fighting_distance
                    and rel_v >= self.config.fighting_velocity
                ):
                    activities.append(Activity(
                        activity_type=ActivityType.FIGHTING,
                        track_ids=[t1_id, t2_id],
                        confidence=min(0.95, 0.5 + rel_v / 40.0),
                        description=(
                            f"Tracks #{t1_id} and #{t2_id} are in close, "
                            f"aggressive contact (d={d:.0f}px, v={rel_v:.1f}px/f)."
                        ),
                        timestamp=ts,
                    ))

        # Gathering: a cluster of people within radius.
        gathering = self._find_gatherings(live, ts)
        activities.extend(gathering)
        return activities

    # ------------------------------------------------------------------ #
    def _find_gatherings(
        self,
        live: List[Tuple[int, Track]],
        ts: float,
    ) -> List[Activity]:
        activities: List[Activity] = []
        if len(live) < self.config.gathering_min_people:
            return activities
        # Greedy clustering by proximity.
        clusters: List[List[int]] = []
        assigned: set = set()
        for i, (tid_i, t_i) in enumerate(live):
            if i in assigned:
                continue
            cluster = [tid_i]
            assigned.add(i)
            for j in range(i + 1, len(live)):
                if j in assigned:
                    continue
                tid_j, t_j = live[j]
                if _pair_distance(t_i, t_j) <= self.config.gathering_distance:
                    cluster.append(tid_j)
                    assigned.add(j)
            clusters.append(cluster)

        for cluster in clusters:
            if len(cluster) >= self.config.gathering_min_people:
                activities.append(Activity(
                    activity_type=ActivityType.GATHERING,
                    track_ids=cluster,
                    confidence=min(0.9, 0.5 + 0.1 * len(cluster)),
                    description=f"A group of {len(cluster)} people has gathered (tracks {cluster}).",
                    timestamp=ts,
                ))
        return activities


def _pair_distance(a: Track, b: Track) -> float:
    return float(np.hypot(a.center[0] - b.center[0], a.center[1] - b.center[1]))


def _pair_relative_speed(a: Track, b: Track) -> float:
    return float(np.hypot(a.velocity[0] - b.velocity[0], a.velocity[1] - b.velocity[1]))
