"""Event / incident schemas (response, filtering)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AIDetectionResponse(BaseModel):
    """A single object detection associated with an event."""

    model_config = ConfigDict(from_attributes=True)

    label: str
    label_class_id: Optional[int] = None
    confidence: float
    bbox_x_min: float
    bbox_y_min: float
    bbox_x_max: float
    bbox_y_max: float
    detected_at: datetime


class EventResponse(BaseModel):
    """Public representation of a surveillance event."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    camera_id: str
    camera_name: Optional[str] = None
    event_type: str
    severity: str
    title: str
    description: Optional[str] = None
    snapshot_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    video_clip_url: Optional[str] = None
    detections: List[AIDetectionResponse] = Field(default_factory=list)
    occurred_at: datetime
    created_at: datetime
    has_incident: bool = False


class EventFilter(BaseModel):
    """Filtering / query parameters for the events list endpoint."""

    camera_id: Optional[str] = None
    event_type: Optional[str] = None
    severity: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    label: Optional[str] = Field(
        default=None, description="Filter by AI detection label"
    )
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    has_incident: Optional[bool] = None
    search: Optional[str] = Field(default=None, description="Full-text search on title")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)
    sort_by: str = Field(default="occurred_at")
    sort_order: str = Field(default="desc")

    @field_validator("sort_order")
    @classmethod
    def _validate_sort_order(cls, v: str) -> str:
        v = v.lower()
        if v not in {"asc", "desc"}:
            raise ValueError("sort_order must be 'asc' or 'desc'")
        return v


class IncidentResponse(BaseModel):
    """Public representation of an incident."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    event_id: str
    reference: str
    status: str
    severity: str
    title: str
    description: Optional[str] = None
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    resolution_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class EventListResponse(BaseModel):
    """Paginated container for event responses."""

    items: List[EventResponse]
    total: int
    page: int
    page_size: int
    pages: int


class ExportRequest(BaseModel):
    """Request to export a filtered event set to CSV/JSON."""

    filter: EventFilter = Field(default_factory=EventFilter)
    format: str = Field(default="csv", description="csv|json")

    @field_validator("format")
    @classmethod
    def _validate_format(cls, v: str) -> str:
        v = v.lower()
        if v not in {"csv", "json"}:
            raise ValueError("format must be 'csv' or 'json'")
        return v


class ExportResponse(BaseModel):
    """Reference to a generated export artifact."""

    task_id: str
    status: str
    download_url: Optional[str] = None
    format: str
    requested_at: datetime
