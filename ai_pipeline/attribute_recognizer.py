"""Person attribute recognition.

Recognises soft biometric attributes from a person crop:

* **Clothing color** - dominant hue via K-means clustering in HSV space.
* **Gender** - a simple classifier stub (swap in a real model via the
  abstract :class:`BaseAttributeRecognizer` interface).

All CPU-only and dependency-light so the pipeline runs without a GPU when
necessary.
"""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config import DEFAULT_CONFIG, AttributeConfig, PipelineConfig

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class AttributeResult:
    """Result of recognising attributes from a person crop."""

    clothing_color: str = "unknown"
    clothing_color_rgb: Tuple[int, int, int] = (0, 0, 0)
    clothing_color_hex: str = "#000000"
    secondary_color: Optional[str] = None
    gender: str = "unknown"
    gender_confidence: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Color naming utilities
# ---------------------------------------------------------------------------
# Hue ranges (OpenCV scale 0-179) -> human-readable color name.
_HUE_RANGES: List[Tuple[int, int, str]] = [
    (0, 10, "red"),
    (10, 25, "orange"),
    (25, 35, "yellow"),
    (35, 50, "green-yellow"),
    (50, 75, "green"),
    (75, 100, "cyan"),
    (100, 130, "blue"),
    (130, 160, "purple"),
    (160, 180, "magenta"),
]


def _name_hsv_color(h: float, s: float, v: float) -> str:
    """Map a single HSV pixel (OpenCV scale) to a color name."""
    if v < 40:
        return "black"
    if s < 25 and v > 200:
        return "white"
    if s < 25:
        if v < 90:
            return "dark-gray"
        return "gray"
    for lo, hi, name in _HUE_RANGES:
        if lo <= h < hi:
            return name
    return "unknown"


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def dominant_colors_hsv(
    crop: np.ndarray,
    n_clusters: int = 1,
    sample_ratio: float = 0.6,
) -> List[Tuple[Tuple[int, int, int], str]]:
    """Return the dominant colors of ``crop`` as ``(rgb, name)`` tuples.

    The clustering is performed in HSV space so that perceptually similar
    colors group together. The central ``sample_ratio`` portion of the crop
    is used to avoid background pixels near the bounding-box edges.
    """
    import cv2

    if crop is None or crop.size == 0:
        return []
    h, w = crop.shape[:2]
    if h < 4 or w < 4:
        return []

    # Central crop.
    ch = int(h * sample_ratio)
    cw = int(w * sample_ratio)
    y0 = max(0, (h - ch) // 2)
    x0 = max(0, (w - cw) // 2)
    central = crop[y0 : y0 + ch, x0 : x0 + cw]
    if central.size == 0:
        central = crop

    hsv = cv2.cvtColor(central, cv2.COLOR_BGR2HSV)
    pixels = hsv.reshape(-1, 3).astype(np.float32)

    # Discard near-black/near-white pixels so the dominant hue isn't washed
    # out by shadows or specular highlights.
    s = pixels[:, 1]
    v = pixels[:, 2]
    mask = (v > 30) & (v < 245) | (s > 25)
    sample = pixels[mask]
    if len(sample) < max(10, n_clusters):
        sample = pixels

    n_clusters = max(1, min(n_clusters, len(sample) or 1))
    try:
        from sklearn.cluster import KMeans

        km = KMeans(n_clusters=n_clusters, n_init=3, random_state=0)
        km.fit(sample)
    except Exception:  # pragma: no cover - sklearn optional fallback
        # Crude fallback: histogram bin.
        hist = np.zeros((180,), dtype=np.int64)
        for h_val in sample[:, 0].astype(int):
            if 0 <= h_val < 180:
                hist[h_val] += 1
        order = np.argsort(hist)[::-1]
        centers_hsv = []
        for idx in order[:n_clusters]:
            if hist[idx] == 0:
                break
            centers_hsv.append((float(idx), float(np.mean(sample[:, 1])), float(np.mean(sample[:, 2]))))
    else:
        centers_hsv = km.cluster_centers_

    # Order by cluster size when available.
    counts: List[int] = []
    if "km" in locals() and hasattr(km, "labels_"):
        for c in range(len(centers_hsv)):
            counts.append(int(np.sum(km.labels_ == c)))
    else:
        counts = [1] * len(centers_hsv)

    order = np.argsort(counts)[::-1] if counts else range(len(centers_hsv))
    results: List[Tuple[Tuple[int, int, int], str]] = []
    for idx in order:
        if idx >= len(centers_hsv):
            continue
        hh, ss, vv = centers_hsv[idx]
        name = _name_hsv_color(hh, ss, vv)
        # Convert HSV -> BGR -> RGB for reporting.
        bgr = cv2.cvtColor(
            np.array([[[hh, ss, vv]]], dtype=np.uint8), cv2.COLOR_HSV2BGR
        )[0, 0]
        rgb = (int(bgr[2]), int(bgr[1]), int(bgr[0]))
        results.append((rgb, name))

    return results


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------
class BaseAttributeRecognizer(ABC):
    """Abstract base class for attribute recognizers."""

    @abstractmethod
    def recognize(self, person_crop: np.ndarray) -> AttributeResult:
        ...


# ---------------------------------------------------------------------------
# Default implementation
# ---------------------------------------------------------------------------
class AttributeRecognizer(BaseAttributeRecognizer):
    """Default attribute recognizer (color + heuristic gender)."""

    def __init__(
        self,
        config: Optional[AttributeConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
    ) -> None:
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.config = config or self.pipeline_config.attributes
        self._gender_model = None
        self._lock = threading.RLock()
        self._load_gender_model()

    # ------------------------------------------------------------------ #
    def _load_gender_model(self) -> None:
        """Optionally load a gender classifier model."""
        path = self.config.gender_model_path
        if not path:
            return
        try:
            import cv2

            self._gender_model = cv2.dnn.readNetFromCaffe(path + ".prototxt", path + ".caffemodel")
            logger.info("Loaded gender model from %s", path)
        except Exception:  # pragma: no cover
            logger.warning("Failed to load gender model %s; using heuristic", path, exc_info=True)
            self._gender_model = None

    # ------------------------------------------------------------------ #
    def recognize(self, person_crop: np.ndarray) -> AttributeResult:
        if person_crop is None or person_crop.size == 0:
            return AttributeResult()

        with self._lock:
            colors = dominant_colors_hsv(
                person_crop,
                n_clusters=max(1, self.config.n_color_clusters),
                sample_ratio=self.config.color_sample_ratio,
            )

        result = AttributeResult()
        if colors:
            (r, g, b), name = colors[0]
            result.clothing_color = name
            result.clothing_color_rgb = (r, g, b)
            result.clothing_color_hex = _rgb_to_hex((r, g, b))
            if len(colors) > 1:
                result.secondary_color = colors[1][1]

        gender, conf = self._estimate_gender(person_crop)
        result.gender = gender
        result.gender_confidence = conf
        return result

    # ------------------------------------------------------------------ #
    def _estimate_gender(self, crop: np.ndarray) -> Tuple[str, float]:
        """Estimate gender.

        If a real model was loaded, use it. Otherwise return ``"unknown"``
        with confidence 0 - downstream code should not rely on the
        heuristic. A trivial shoulder-width based stub is provided as a
        placeholder that can be replaced without changing the API.
        """
        if self._gender_model is not None:
            try:
                import cv2

                blob = cv2.dnn.blobFromImage(
                    cv2.resize(crop, (227, 227)),
                    1.0,
                    (227, 227),
                    (104.0, 177.0, 123.0),
                    swapRB=False,
                )
                self._gender_model.setInput(blob)
                preds = self._gender_model.forward().flatten()
                idx = int(np.argmax(preds))
                label = "male" if idx == 0 else "female"
                return label, float(preds[idx])
            except Exception:  # pragma: no cover
                logger.debug("Gender model inference failed", exc_info=True)

        # Heuristic placeholder (intentionally weak).
        return "unknown", 0.0


def recognize_attributes(
    crop: np.ndarray,
    recognizer: Optional[AttributeRecognizer] = None,
) -> AttributeResult:
    """Convenience function for ad-hoc attribute recognition."""
    recognizer = recognizer or AttributeRecognizer()
    return recognizer.recognize(crop)
