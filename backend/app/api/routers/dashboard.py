"""Dashboard router: aggregate stats and system health."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.core.rbac import Role
from app.models.camera import Camera
from app.models.event import Event, Incident, IncidentStatus
from app.models.recording import Recording

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "/stats",
    response_model=Dict[str, Any],
    dependencies=[Depends(require_role(Role.VIEWER))],
    summary="Aggregate dashboard statistics",
)
async def get_stats(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Return high-level metrics for the operations dashboard.

    Includes camera counts by status, recent detection/incident counts,
    active recording count, and a simple system-health summary.
    """
    now = datetime.now(timezone.utc)
    last_24h = now - timedelta(hours=24)

    # --- Camera counts by status ---
    camera_status_rows = (
        await db.execute(
            select(Camera.status, func.count(Camera.id)).group_by(Camera.status)
        )
    ).all()
    camera_status: Dict[str, int] = {row[0]: int(row[1]) for row in camera_status_rows}
    total_cameras = sum(camera_status.values())
    active_cameras = camera_status.get("online", 0) + camera_status.get("recording", 0)
    offline_cameras = camera_status.get("offline", 0) + camera_status.get("error", 0)
    maintenance_cameras = camera_status.get("maintenance", 0)

    # --- Detection count in the last 24h ---
    detections_24h = int(
        (
            await db.execute(
                select(func.count(Event.id)).where(
                    Event.event_type == "ai_detection",
                    Event.occurred_at >= last_24h,
                )
            )
        ).scalar_one()
    )

    # --- Incidents ---
    open_incidents = int(
        (
            await db.execute(
                select(func.count(Incident.id)).where(
                    Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED])
                )
            )
        ).scalar_one()
    )
    incidents_24h = int(
        (
            await db.execute(
                select(func.count(Incident.id)).where(Incident.created_at >= last_24h)
            )
        ).scalar_one()
    )

    # --- Active recordings ---
    active_recordings = int(
        (
            await db.execute(
                select(func.count(Recording.id)).where(Recording.status == "recording")
            )
        ).scalar_one()
    )

    # --- Disk / retention heuristic (placeholder for real metrics) ---
    total_recordings = int(
        (
            await db.execute(select(func.count(Recording.id)))
        ).scalar_one()
    )

    # --- System health ---
    db_ok = True
    try:
        await db.execute(select(1))
    except Exception:  # noqa: BLE001
        db_ok = False

    system_health: Dict[str, Any] = {
        "database": "ok" if db_ok else "degraded",
        "overall": "ok" if db_ok and offline_cameras < max(1, total_cameras) else "degraded",
    }

    return {
        "generated_at": now.isoformat(),
        "cameras": {
            "total": total_cameras,
            "active": active_cameras,
            "offline": offline_cameras,
            "maintenance": maintenance_cameras,
            "by_status": camera_status,
        },
        "detections_24h": detections_24h,
        "incidents": {
            "open": open_incidents,
            "last_24h": incidents_24h,
        },
        "recordings": {
            "active": active_recordings,
            "total": total_recordings,
        },
        "system_health": system_health,
    }


@router.get(
    "/health",
    summary="Lightweight liveness probe",
)
async def health() -> Dict[str, str]:
    """Minimal health check used by load balancers (no DB access)."""
    return {"status": "ok"}
