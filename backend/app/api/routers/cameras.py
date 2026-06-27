"""Cameras router: CRUD, connection testing, and status updates."""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PaginationParams, get_db, require_role
from app.core.rbac import Role
from app.models.camera import Camera
from app.schemas.camera import (
    CameraCreate,
    CameraGroupCreate,
    CameraResponse,
    CameraStatusUpdate,
    CameraTest,
    CameraTestResult,
    CameraUpdate,
)
from app.services import camera_service
from app.services.camera_service import CameraNotFoundError

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _serialize(camera: Camera) -> CameraResponse:
    """Map a :class:`Camera` to its response schema."""
    return CameraResponse(
        id=str(camera.id),
        name=camera.name,
        code=camera.code,
        description=camera.description,
        rtsp_url=camera.rtsp_url,
        rtsp_username=camera.rtsp_username,
        protocol=camera.protocol,
        transport=camera.transport,
        width=camera.width,
        height=camera.height,
        fps=camera.fps,
        codec=camera.codec,
        status=camera.status,
        is_active=camera.is_active,
        is_recording=camera.is_recording,
        ai_detection_enabled=camera.ai_detection_enabled,
        last_online_at=camera.last_online_at,
        last_error=camera.last_error,
        latitude=camera.latitude,
        longitude=camera.longitude,
        location_name=camera.location_name,
        group_id=str(camera.group_id) if camera.group_id else None,
        created_at=camera.created_at,
        updated_at=camera.updated_at,
    )


@router.get(
    "",
    response_model=List[CameraResponse],
    summary="List cameras (paginated, filterable)",
)
async def list_cameras(
    status_filter: Optional[str] = None,
    group_id: Optional[uuid.UUID] = None,
    is_active: Optional[bool] = None,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
) -> List[CameraResponse]:
    """Return a paginated list of cameras with optional filters."""
    cameras = await camera_service.list_cameras(
        db,
        status=status_filter,
        group_id=group_id,
        is_active=is_active,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return [_serialize(c) for c in cameras]


@router.post(
    "",
    response_model=CameraResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(Role.ADMIN))],
    summary="Register a new camera",
)
async def create_camera(
    payload: CameraCreate,
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Create a new camera record."""
    camera = await camera_service.create_camera(db, payload)
    await db.refresh(camera)
    return _serialize(camera)


@router.get(
    "/{camera_id}",
    response_model=CameraResponse,
    summary="Get a camera by id",
)
async def get_camera(
    camera_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Fetch a single camera by id."""
    try:
        camera = await camera_service.get_camera(db, camera_id)
    except CameraNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _serialize(camera)


@router.patch(
    "/{camera_id}",
    response_model=CameraResponse,
    dependencies=[Depends(require_role(Role.ADMIN))],
    summary="Update a camera",
)
async def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdate,
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Partially update a camera's configuration."""
    try:
        camera = await camera_service.update_camera(db, camera_id, payload)
    except CameraNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    await db.refresh(camera)
    return _serialize(camera)


@router.delete(
    "/{camera_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role(Role.ADMIN))],
    summary="Delete a camera",
)
async def delete_camera(
    camera_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a camera and its dependent records."""
    try:
        await camera_service.delete_camera(db, camera_id)
    except CameraNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/test-connection",
    response_model=CameraTestResult,
    dependencies=[Depends(require_role(Role.SECURITY_OFFICER))],
    summary="Test RTSP connectivity without persisting",
)
async def test_connection(payload: CameraTest) -> CameraTestResult:
    """Probe an RTSP stream and report reachability + metadata."""
    return await camera_service.test_connection(payload)


@router.patch(
    "/{camera_id}/status",
    response_model=CameraResponse,
    dependencies=[Depends(require_role(Role.SECURITY_OFFICER))],
    summary="Update a camera's operational status",
)
async def update_status(
    camera_id: uuid.UUID,
    payload: CameraStatusUpdate,
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Set a camera's status (e.g. online/offline/maintenance)."""
    try:
        camera = await camera_service.update_camera_status(db, camera_id, payload)
    except CameraNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    await db.refresh(camera)
    return _serialize(camera)
