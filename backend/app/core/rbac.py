"""Role-Based Access Control (RBAC) primitives.

Defines the canonical role hierarchy for SentinelVision::

    SUPER_ADMIN > ADMIN > SECURITY_OFFICER > VIEWER

along with a permission matrix and a :func:`require_permission`
decorator / :func:`require_role` helper used by the API layer.
"""
from __future__ import annotations

from enum import IntEnum
from functools import wraps
from typing import Any, Callable, FrozenSet, TypeVar

from fastapi import HTTPException, status

F = TypeVar("F", bound=Callable[..., Any])


class Role(IntEnum):
    """Hierarchical role enum.

    Higher numeric values indicate greater privilege. Comparisons such
    as ``Role.ADMIN >= Role.SECURITY_OFFICER`` are valid and used by the
    permission checks.
    """

    VIEWER = 10
    SECURITY_OFFICER = 50
    ADMIN = 80
    SUPER_ADMIN = 100

    @classmethod
    def choices(cls) -> list[str]:
        """Return the string names of all roles."""
        return [role.name for role in cls]


# ---------------------------------------------------------------------------
# Permission catalogue
# ---------------------------------------------------------------------------
class Permission:
    """String constants for every granular permission in the system."""

    # Cameras
    CAMERA_VIEW = "camera:view"
    CAMERA_CREATE = "camera:create"
    CAMERA_UPDATE = "camera:update"
    CAMERA_DELETE = "camera:delete"
    CAMERA_TEST = "camera:test"
    CAMERA_CONTROL = "camera:control"  # start/stop streaming/recording

    # Events / incidents
    EVENT_VIEW = "event:view"
    EVENT_EXPORT = "event:export"
    INCIDENT_ACK = "incident:acknowledge"
    INCIDENT_MANAGE = "incident:manage"

    # Recordings
    RECORDING_VIEW = "recording:view"
    RECORDING_MANAGE = "recording:manage"

    # Users
    USER_VIEW = "user:view"
    USER_CREATE = "user:create"
    USER_UPDATE = "user:update"
    USER_DELETE = "user:delete"

    # Dashboard / system
    DASHBOARD_VIEW = "dashboard:view"
    SYSTEM_MANAGE = "system:manage"

    # Notifications
    NOTIFICATION_MANAGE = "notification:manage"


# ---------------------------------------------------------------------------
# Role -> permissions matrix
# ---------------------------------------------------------------------------
_PERMISSION_MATRIX: dict[Role, frozenset[str]] = {
    Role.VIEWER: frozenset(
        {
            Permission.CAMERA_VIEW,
            Permission.EVENT_VIEW,
            Permission.RECORDING_VIEW,
            Permission.DASHBOARD_VIEW,
            Permission.USER_VIEW,  # self / limited listing
        }
    ),
    Role.SECURITY_OFFICER: frozenset(
        {
            Permission.CAMERA_VIEW,
            Permission.CAMERA_TEST,
            Permission.EVENT_VIEW,
            Permission.EVENT_EXPORT,
            Permission.RECORDING_VIEW,
            Permission.INCIDENT_ACK,
            Permission.NOTIFICATION_MANAGE,
            Permission.DASHBOARD_VIEW,
            Permission.USER_VIEW,
        }
    ),
    Role.ADMIN: frozenset(
        {
            Permission.CAMERA_VIEW,
            Permission.CAMERA_CREATE,
            Permission.CAMERA_UPDATE,
            Permission.CAMERA_DELETE,
            Permission.CAMERA_TEST,
            Permission.CAMERA_CONTROL,
            Permission.EVENT_VIEW,
            Permission.EVENT_EXPORT,
            Permission.INCIDENT_ACK,
            Permission.INCIDENT_MANAGE,
            Permission.RECORDING_VIEW,
            Permission.RECORDING_MANAGE,
            Permission.USER_VIEW,
            Permission.USER_CREATE,
            Permission.USER_UPDATE,
            Permission.NOTIFICATION_MANAGE,
            Permission.DASHBOARD_VIEW,
        }
    ),
    Role.SUPER_ADMIN: frozenset(
        {
            # Super admin inherits everything admins have, plus destructive
            # / system-level privileges.
            Permission.CAMERA_VIEW,
            Permission.CAMERA_CREATE,
            Permission.CAMERA_UPDATE,
            Permission.CAMERA_DELETE,
            Permission.CAMERA_TEST,
            Permission.CAMERA_CONTROL,
            Permission.EVENT_VIEW,
            Permission.EVENT_EXPORT,
            Permission.INCIDENT_ACK,
            Permission.INCIDENT_MANAGE,
            Permission.RECORDING_VIEW,
            Permission.RECORDING_MANAGE,
            Permission.USER_VIEW,
            Permission.USER_CREATE,
            Permission.USER_UPDATE,
            Permission.USER_DELETE,
            Permission.NOTIFICATION_MANAGE,
            Permission.DASHBOARD_VIEW,
            Permission.SYSTEM_MANAGE,
        }
    ),
}


def permissions_for_role(role: Role) -> FrozenSet[str]:
    """Return the immutable set of permissions granted to ``role``."""
    return _PERMISSION_MATRIX.get(role, frozenset())


def role_has_permission(role: Role, permission: str) -> bool:
    """Check whether ``role`` grants ``permission``."""
    return permission in permissions_for_role(role)


def role_at_least(role: Role, minimum: Role) -> bool:
    """Return ``True`` if ``role`` is at or above ``minimum`` in hierarchy."""
    return role >= minimum


def require_permission(permission: str) -> Callable[[F], F]:
    """Decorator enforcing that the active user holds ``permission``.

    Intended for synchronous helper functions that receive an explicit
    ``user`` argument. For FastAPI dependency injection prefer
    :func:`app.api.deps.require_role`.
    """

    def decorator(func: F) -> F:
        @wraps(func)
        async def wrapper(*args: Any, current_user: Any = None, **kwargs: Any) -> Any:
            user = kwargs.get("current_user", current_user)
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )
            user_role = getattr(user, "role_value", None)
            if user_role is None or not role_has_permission(user_role, permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Missing required permission: {permission}",
                )
            return await func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
