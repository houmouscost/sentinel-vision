"""Notifications router: list and mark-as-read."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.notification import Notification
from app.models.user import User

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    """Public representation of a notification."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    priority: str
    title: str
    message: Optional[str] = None
    action_url: Optional[str] = None
    is_read: bool
    read_at: Optional[datetime] = None
    event_id: Optional[str] = None
    incident_id: Optional[str] = None
    created_at: datetime


class UnreadCount(BaseModel):
    """Count of unread notifications for the current user."""

    unread: int
    total: int


def _serialize(notification: Notification) -> NotificationResponse:
    """Map a :class:`Notification` to its response schema."""
    return NotificationResponse(
        id=str(notification.id),
        type=str(notification.type),
        priority=str(notification.priority),
        title=notification.title,
        message=notification.message,
        action_url=notification.action_url,
        is_read=notification.is_read,
        read_at=notification.read_at,
        event_id=str(notification.event_id) if notification.event_id else None,
        incident_id=str(notification.incident_id) if notification.incident_id else None,
        created_at=notification.created_at,
    )


@router.get(
    "",
    response_model=List[NotificationResponse],
    summary="List the current user's notifications",
)
async def list_notifications(
    unread_only: bool = False,
    type_filter: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[NotificationResponse]:
    """Return the authenticated user's notifications, newest first."""
    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    if type_filter:
        stmt = stmt.where(Notification.type == type_filter)
    stmt = (
        stmt.order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    return [_serialize(n) for n in result.scalars().all()]


@router.get(
    "/unread-count",
    response_model=UnreadCount,
    summary="Count of unread notifications",
)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCount:
    """Return unread and total notification counts for the user."""
    unread = int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == current_user.id,
                    Notification.is_read.is_(False),
                )
            )
        ).scalar_one()
    )
    total = int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == current_user.id
                )
            )
        ).scalar_one()
    )
    return UnreadCount(unread=unread, total=total)


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    summary="Mark a notification as read",
)
async def mark_as_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    """Mark a single notification as read."""
    notification = await db.get(Notification, notification_id)
    if notification is None or notification.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    notification.is_read = True
    notification.read_at = datetime.now(timezone.utc)
    await db.flush()
    return _serialize(notification)


@router.post(
    "/mark-all-read",
    response_model=UnreadCount,
    summary="Mark all of the user's notifications as read",
)
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCount:
    """Bulk-mark every notification for the current user as read."""
    stmt = select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.is_read.is_(False),
    )
    result = await db.execute(stmt)
    now = datetime.now(timezone.utc)
    for notification in result.scalars().all():
        notification.is_read = True
        notification.read_at = now
    await db.flush()
    return UnreadCount(unread=0, total=0)
