"""Camera and CameraGroup models.

Each :class:`Camera` stores its RTSP connection string (optionally
encrypted at the application layer), operational status, geographic
location, and streaming configuration. Cameras are organized into
:class:`CameraGroup` collections for bulk management.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.recording import Recording


class CameraGroup(Base):
    """Logical grouping of cameras (e.g. per building / zone)."""

    __tablename__ = "camera_groups"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    cameras: Mapped[List["Camera"]] = relationship(
        "Camera", back_populates="group", lazy="selectin"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CameraGroup {self.name!r}>"


class Camera(Base):
    """An individual IP/RTSP camera under surveillance."""

    __tablename__ = "cameras"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    code: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # RTSP / connection configuration
    rtsp_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    rtsp_username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    rtsp_password_enc: Mapped[Optional[str]] = mapped_column(
        String(1024), nullable=True, comment="Encrypted RTSP password"
    )
    protocol: Mapped[str] = mapped_column(String(16), default="rtsp", nullable=False)
    transport: Mapped[str] = mapped_column(
        String(16), default="tcp", nullable=False, comment="tcp|udp"
    )

    # Stream metadata
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fps: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    codec: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Operational state
    status: Mapped[str] = mapped_column(
        String(24), default="offline", nullable=False, index=True
    )  # online|offline|error|maintenance|recording
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_recording: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_detection_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    last_online_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Location
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    location_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Arbitrary configuration / metadata
    metadata_: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSONB, nullable=True, default=dict
    )

    group_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("camera_groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    group: Mapped[Optional["CameraGroup"]] = relationship(
        "CameraGroup", back_populates="cameras"
    )
    events: Mapped[List["Event"]] = relationship(
        "Event", back_populates="camera", lazy="selectin"
    )
    recordings: Mapped[List["Recording"]] = relationship(
        "Recording", back_populates="camera", lazy="selectin"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Camera {self.name!r} ({self.status})>"
