"""Polygonal geofence / zone detection.

A :class:`Zone` is a named polygon (in image pixel space). The
:class:`ZoneDetector` (a.k.a. :class:`GeofenceManager`) tracks which
``Track`` objects are inside each zone and emits :class:`ZoneEvent`s for
entry, exit, and loitering.

Polygons are manipulated with Shapely when available; a minimal
point-in-polygon ray-casting implementation is used as a fallback so the
module imports cleanly even if Shapely is missing.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config import DEFAULT_CONFIG, PipelineConfig, ZoneConfig
from .tracker import Track

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def _point_in_polygon(point: Tuple[float, float], polygon: List[Tuple[float, float]]) -> bool:
    """Ray-casting point-in-polygon test (Shapely fallback)."""
    x, y = point
    inside = False
    n = len(polygon)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


try:  # pragma: no cover - import guard
    from shapely.geometry import Point, Polygon  # type: ignore

    _HAS_SHAPELY = True
except Exception:  # pragma: no cover
    _HAS_SHAPELY = False


def point_in_polygon(point: Tuple[float, float], polygon: List[Tuple[float, float]]) -> bool:
    """Point-in-polygon test, Shapely-accelerated when available."""
    if _HAS_SHAPELY:
        return bool(Polygon(polygon).contains(Point(point)))
    return _point_in_polygon(point, polygon)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
class ZoneType(str, Enum):
    RESTRICTED = "restricted"
    WARNING = "warning"
    SAFE = "safe"
    COUNTING = "counting"
    CUSTOM = "custom"


class ZoneEventType(str, Enum):
    ENTRY = "entry"
    EXIT = "exit"
    LOITER = "loiter"
    PRESENT = "present"


@dataclass
class Zone:
    """A named polygonal zone in image-pixel coordinates."""

    zone_id: str
    name: str
    polygon: List[Tuple[float, float]]
    zone_type: ZoneType = ZoneType.WARNING
    camera_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if len(self.polygon) < 3:
            raise ValueError(f"Zone {self.zone_id!r} needs >=3 polygon points")
        if _HAS_SHAPELY:
            self._shape = Polygon(self.polygon)
        else:
            self._shape = None

    def contains(self, point: Tuple[float, float]) -> bool:
        if self._shape is not None:
            return bool(self._shape.contains(Point(point)))
        return _point_in_polygon(point, self.polygon)


@dataclass
class ZoneEvent:
    """An event produced when a track interacts with a zone."""

    zone_id: str
    zone_name: str
    zone_type: ZoneType
    event_type: ZoneEventType
    track_id: int
    class_name: str
    confidence: float
    timestamp: float = field(default_factory=time.time)
    dwell_seconds: float = 0.0
    bbox: Tuple[int, int, int, int] = (0, 0, 0, 0)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def severity(self) -> str:
        """Human-readable severity label used by the narrative engine."""
        if self.event_type == ZoneEventType.LOITER and self.zone_type == ZoneType.RESTRICTED:
            return "critical"
        if self.zone_type == ZoneType.RESTRICTED:
            return "high"
        if self.event_type == ZoneEventType.LOITER:
            return "medium"
        return "low"


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------
class BaseZoneDetector(ABC):
    """Abstract base class for zone detectors."""

    @abstractmethod
    def check_zones(
        self,
        tracks: List[Track],
        zones: List[Zone],
        timestamp: Optional[float] = None,
    ) -> List[ZoneEvent]:
        ...


class ZoneDetector(BaseZoneDetector):
    """Stateful zone / geofence manager.

    Maintains per-camera state of which tracks are inside each zone and for
    how long, so it can detect entry, exit, and loitering.
    """

    #: alias for backward compatibility / common naming.
    GeofenceManager = None  # populated below the class definition

    def __init__(
        self,
        config: Optional[ZoneConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.zone
        # Per-camera state:
        #   {camera_id: {zone_id: {track_id: {"entered_at": ts, "center": xy}}}}
        self._state: Dict[str, Dict[str, Dict[int, Dict[str, Any]]]] = {}
        # Tracks already flagged as loitering to avoid repeating the event.
        self._loiter_flagged: Dict[str, Dict[str, set]] = {}
        self._last_timestamp: float = time.time()

    # ------------------------------------------------------------------ #
    def reset(self, camera_id: Optional[str] = None) -> None:
        if camera_id is None:
            self._state.clear()
            self._loiter_flagged.clear()
        else:
            self._state.pop(camera_id, None)
            self._loiter_flagged.pop(camera_id, None)

    # ------------------------------------------------------------------ #
    def check_zones(
        self,
        tracks: List[Track],
        zones: List[Zone],
        timestamp: Optional[float] = None,
        camera_id: str = "default",
    ) -> List[ZoneEvent]:
        if not zones:
            return []

        ts = timestamp if timestamp is not None else time.time()
        state = self._state.setdefault(camera_id, {})
        flagged = self._loiter_flagged.setdefault(camera_id, {})
        events: List[ZoneEvent] = []

        # Index active tracks for fast membership lookups.
        active_track_ids = {t.track_id for t in tracks}

        for zone in zones:
            zone_state = state.setdefault(zone.zone_id, {})
            zone_flagged = flagged.setdefault(zone.zone_id, set())

            # Check each track against this zone.
            for track in tracks:
                inside = zone.contains(track.center)
                was_inside = track.track_id in zone_state

                if inside and not was_inside:
                    # ENTRY
                    zone_state[track.track_id] = {
                        "entered_at": ts,
                        "center": track.center,
                    }
                    events.append(self._make_event(
                        zone, ZoneEventType.ENTRY, track, ts, dwell=0.0
                    ))
                    zone_flagged.discard(track.track_id)
                elif inside and was_inside:
                    # PRESENT / LOITER
                    entry_info = zone_state[track.track_id]
                    dwell = ts - entry_info.get("entered_at", ts)
                    # Movement check (loitering = low motion + long dwell).
                    moved = _distance(entry_info.get("center", track.center), track.center)
                    if (
                        dwell >= self.config.loiter_time_seconds
                        and moved <= self.config.loiter_movement_threshold
                        and track.track_id not in zone_flagged
                    ):
                        zone_flagged.add(track.track_id)
                        events.append(self._make_event(
                            zone, ZoneEventType.LOITER, track, ts, dwell=dwell
                        ))
                    entry_info["center"] = track.center
                elif not inside and was_inside:
                    # EXIT
                    entry_info = zone_state.pop(track.track_id)
                    dwell = ts - entry_info.get("entered_at", ts)
                    events.append(self._make_event(
                        zone, ZoneEventType.EXIT, track, ts, dwell=dwell
                    ))
                    zone_flagged.discard(track.track_id)

            # Purge state for tracks that disappeared entirely.
            for tid in list(zone_state.keys()):
                if tid not in active_track_ids:
                    entry_info = zone_state.pop(tid, {})
                    dwell = ts - entry_info.get("entered_at", ts)
                    events.append(self._make_event(
                        zone,
                        ZoneEventType.EXIT,
                        Track(
                            track_id=tid,
                            bbox=(0, 0, 0, 0),
                            class_name="unknown",
                            confidence=0.0,
                        ),
                        ts,
                        dwell=dwell,
                    ))
                    zone_flagged.discard(tid)

        self._last_timestamp = ts
        return events

    # ------------------------------------------------------------------ #
    def _make_event(
        self,
        zone: Zone,
        event_type: ZoneEventType,
        track: Track,
        timestamp: float,
        dwell: float,
    ) -> ZoneEvent:
        return ZoneEvent(
            zone_id=zone.zone_id,
            zone_name=zone.name,
            zone_type=zone.zone_type,
            event_type=event_type,
            track_id=track.track_id,
            class_name=track.class_name,
            confidence=track.confidence,
            timestamp=timestamp,
            dwell_seconds=dwell,
            bbox=track.bbox,
        )

    # ------------------------------------------------------------------ #
    def occupancy(self, camera_id: str = "default") -> Dict[str, List[int]]:
        """Return ``{zone_id: [track_ids currently inside]}`` for a camera."""
        out: Dict[str, List[int]] = {}
        for zone_id, tracks in self._state.get(camera_id, {}).items():
            out[zone_id] = list(tracks.keys())
        return out


def _distance(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


# Alias requested by the spec.
GeofenceManager = ZoneDetector
ZoneDetector.GeofenceManager = GeofenceManager  # type: ignore[attr-defined]
