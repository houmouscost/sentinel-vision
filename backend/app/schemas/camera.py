"""Camera management schemas (create / update / response / test)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class CameraBase(BaseModel):
    """Shared camera fields."""

    name: str = Field(..., min_length=1, max_length=128)
    code: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None
    rtsp_url: str = Field(..., min_length=1, max_length=1024)
    rtsp_username: Optional[str] = Field(default=None, max_length=128)
    rtsp_password: Optional[str] = Field(default=None, max_length=256)
    protocol: str = Field(default="rtsp", max_length=16)
    transport: str = Field(default="tcp", max_length=16)
    fps: int = Field(default=15, ge=1, le=120)
    width: Optional[int] = Field(default=None, ge=1, le=7680)
    height: Optional[int] = Field(default=None, ge=1, le=4320)
    codec: Optional[str] = Field(default=None, max_length=32)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    location_name: Optional[str] = Field(default=None, max_length=255)
    group_id: Optional[str] = None
    ai_detection_enabled: bool = True

    @field_validator("transport")
    @classmethod
    def _validate_transport(cls, v: str) -> str:
        v = v.lower()
        if v not in {"tcp", "udp"}:
            raise ValueError("transport must be 'tcp' or 'udp'")
        return v

    @field_validator("protocol")
    @classmethod
    def _validate_protocol(cls, v: str) -> str:
        v = v.lower()
        if v not in {"rtsp", "rtmp", "http"}:
            raise ValueError("protocol must be 'rtsp', 'rtmp', or 'http'")
        return v


class CameraCreate(CameraBase):
    """Payload to register a new camera."""

    is_active: bool = True


class CameraUpdate(BaseModel):
    """Partial update for a camera (all fields optional)."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    code: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None
    rtsp_url: Optional[str] = Field(default=None, min_length=1, max_length=1024)
    rtsp_username: Optional[str] = Field(default=None, max_length=128)
    rtsp_password: Optional[str] = Field(default=None, max_length=256)
    protocol: Optional[str] = Field(default=None, max_length=16)
    transport: Optional[str] = Field(default=None, max_length=16)
    fps: Optional[int] = Field(default=None, ge=1, le=120)
    width: Optional[int] = Field(default=None, ge=1, le=7680)
    height: Optional[int] = Field(default=None, ge=1, le=4320)
    codec: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    location_name: Optional[str] = None
    group_id: Optional[str] = None
    ai_detection_enabled: Optional[bool] = None
    is_active: Optional[bool] = None


class CameraResponse(BaseModel):
    """Public representation of a camera."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    code: Optional[str] = None
    description: Optional[str] = None
    rtsp_url: str
    rtsp_username: Optional[str] = None
    protocol: str
    transport: str
    width: Optional[int] = None
    height: Optional[int] = None
    fps: int
    codec: Optional[str] = None
    status: str
    is_active: bool
    is_recording: bool
    ai_detection_enabled: bool
    last_online_at: Optional[datetime] = None
    last_error: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_name: Optional[str] = None
    group_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CameraTest(BaseModel):
    """Request body for testing camera connectivity."""

    rtsp_url: str = Field(..., min_length=1, max_length=1024)
    rtsp_username: Optional[str] = Field(default=None, max_length=128)
    rtsp_password: Optional[str] = Field(default=None, max_length=256)
    protocol: str = Field(default="rtsp", max_length=16)
    transport: str = Field(default="tcp", max_length=16)
    timeout_sec: int = Field(default=10, ge=1, le=60)


class CameraTestResult(BaseModel):
    """Outcome of a camera connection test."""

    success: bool
    reachable: bool
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[int] = None
    codec: Optional[str] = None
    latency_ms: Optional[int] = None
    snapshot_base64: Optional[str] = None
    error: Optional[str] = None
    tested_at: datetime


class CameraStatusUpdate(BaseModel):
    """Payload for updating a camera's operational status."""

    status: str = Field(..., description="online|offline|error|maintenance|recording")
    last_error: Optional[str] = None
    is_recording: Optional[bool] = None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str) -> str:
        v = v.lower()
        if v not in {"online", "offline", "error", "maintenance", "recording"}:
            raise ValueError("invalid camera status")
        return v


class CameraGroupCreate(BaseModel):
    """Payload to create a camera group."""

    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=255)


class CameraGroupResponse(BaseModel):
    """Public representation of a camera group."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    location: Optional[str] = None
    camera_count: int = 0
    created_at: datetime
    updated_at: datetime
