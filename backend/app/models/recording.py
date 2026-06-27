"""Recording model representing stored video segments per camera."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.camera import Camera


class Recording(Base):
    """A persisted video segment recorded from a camera.

    Recordings are typically written in fixed-length segments (e.g. 5
    minutes) by the recording workers and later garbage-collected based
    on :attr:`retention_days`.
    """

    __tablename__ = "recordings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Storage location
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    storage_backend: Mapped[str] = mapped_column(
        String(16), default="local", nullable=False
    )  # local|s3
    bucket: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    object_key: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Media attributes
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    format: Mapped[str] = mapped_column(String(16), default="mp4", nullable=False)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    codec: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Lifecycle
    status: Mapped[str] = mapped_column(
        String(24), default="recording", nullable=False
    )  # recording|completed|failed|archived|deleted
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    camera: Mapped["Camera"] = relationship("Camera", back_populates="recordings")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<Recording cam={self.camera_id} "
            f"{self.duration_seconds:.0f}s {self.status}>"
        )
