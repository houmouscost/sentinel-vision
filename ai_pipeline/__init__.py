"""AI inference pipeline for the SentinelVision surveillance platform.

This package provides a modular, swappable set of components that together
form a real-time video analytics pipeline:

    detect -> track -> face -> attributes -> zone -> activity -> narrative

Every stage implements an abstract base interface so that the underlying
model can be swapped without touching the orchestration logic.
"""

__all__ = [
    "config",
    "detector",
    "tracker",
    "face_detector",
    "attribute_recognizer",
    "zone_detector",
    "activity_recognizer",
    "narrative_generator",
    "pipeline",
    "stream_processor",
]

__version__ = "0.1.0"
