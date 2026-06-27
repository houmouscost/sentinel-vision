"""Event, Incident, and AIDetection models.

An :class:`Event` is the central timeline record for anything noteworthy
captured by a camera (motion, AI detection, system message). When an
event represents a security-relevant occurrence that needs follow-up,
it is promoted into an :class:`Incident` with acknowledgement workflow.
:class:`AIDetection` stores per-frame inference results (bounding boxes,
labels, confidence) produced by the YOLOv8 pipeline.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.camera import Camera
    from app.models.user import User


class EventSeverity(StrEnum):
    """Severity buckets for events/incidents."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(StrEnum):
    """Lifecycle states for an incident."""

    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"


class Event(Base):
    """A discrete timeline event originating from a camera or the system."""

    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # e.g. "ai_detection", "motion", "offline", "tamper"
    severity: Mapped[EventSeverity] = mapped_column(
        SAEnum(EventSeverity, name="event_severity", values_callable=lambda e: [s.value for s in e]),
        default=EventSeverity.INFO,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Snapshot / media
    snapshot_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    video_clip_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Structured payload (bounding boxes, extra metadata)
    metadata_: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSONB, nullable=True, default=dict
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    camera: Mapped["Camera"] = relationship("Camera", back_populates="events")
    detections: Mapped[List["AIDetection"]] = relationship(
        "AIDetection",
        back_populates="event",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    incident: Mapped[Optional["Incident"]] = relationship(
        "Incident", back_populates="event", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_events_camera_occurred", "camera_id", "occurred_at"),
        Index("ix_events_type_severity", "event_type", "severity"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Event {self.event_type!r} cam={self.camera_id}>"


class AIDetection(Base):
    """A single object detection produced by the inference pipeline."""

    __tablename__ = "ai_detections"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label_class_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # Normalized [0,1] bounding box: x_min, y_min, x_max, y_max
    bbox_x_min: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y_min: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x_max: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y_max: Mapped[float] = mapped_column(Float, nullable=False)
    attributes: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True, default=dict)

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    event: Mapped["Event"] = relationship("Event", back_populates="detections")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AIDetection {self.label!r} conf={self.confidence:.2f}>"


class Incident(Base):
    """A tracked, actionable security incident derived from an event."""

    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    reference: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )  # human-friendly id, e.g. INC-2026-0001
    status: Mapped[IncidentStatus] = mapped_column(
        SAEnum(IncidentStatus, name="incident_status", values_callable=lambda e: [s.value for s in e]),
        default=IncidentStatus.OPEN,
        nullable=False,
        index=True,
    )
    severity: Mapped[EventSeverity] = mapped_column(
        SAEnum(EventSeverity, name="incident_severity", values_callable=lambda e: [s.value for s in e]),
        default=EventSeverity.MEDIUM,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolution_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    event: Mapped["Event"] = relationship("Event", back_populates="incident")
    ack_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[acknowledged_by])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Incident {self.reference!r} {self.status}>"
