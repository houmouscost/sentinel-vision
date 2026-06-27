"""ORM model package.

Importing :mod:`app.models` ensures every model class is registered on
the shared :class:`app.database.Base` metadata so that Alembic and
``Base.metadata.create_all`` can discover them.
"""
from __future__ import annotations

from app.models.camera import Camera, CameraGroup
from app.models.event import (
    AIDetection,
    Event,
    EventSeverity,
    Incident,
    IncidentStatus,
)
from app.models.notification import (
    Notification,
    NotificationPriority,
    NotificationType,
)
from app.models.recording import Recording
from app.models.user import Role, User, UserRole

__all__ = [
    # Users / RBAC
    "User",
    "Role",
    "UserRole",
    # Cameras
    "Camera",
    "CameraGroup",
    # Events
    "Event",
    "AIDetection",
    "Incident",
    "EventSeverity",
    "IncidentStatus",
    # Recordings
    "Recording",
    # Notifications
    "Notification",
    "NotificationType",
    "NotificationPriority",
]
