"""FastAPI dependencies: DB session, current user, and RBAC enforcement.

Exposes:
* :func:`get_db` - re-exported async session dependency.
* :func:`get_current_user` - resolves the user from the access token.
* :func:`require_role` - dependency factory enforcing a minimum role.
"""
from __future__ import annotations

from typing import AsyncGenerator, Callable, Optional

import jwt
from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.rbac import Role, role_has_permission, role_at_least
from app.core.security import decode_token, token_blacklist
from app.database import get_db as _get_db
from app.models.user import User

# Re-export so routers can import all common deps from one place.
get_db = _get_db

bearer_scheme = HTTPBearer(auto_error=False)


async def get_token_payload(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    """Extract and verify the Bearer JWT, returning its decoded payload.

    Raises:
        HTTPException 401 when the header is missing, malformed, expired,
        revoked, or not an access token.
    """
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise credentials_error

    token = credentials.credentials
    try:
        payload = decode_token(token, expected_type="access")
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        ) from None
    except jwt.PyJWTError:
        raise credentials_error from None

    jti = payload.get("jti")
    if jti and await token_blacklist.is_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )

    return payload


async def get_current_user(
    payload: dict = Depends(get_token_payload),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the :class:`User` referenced by the access token.

    Raises:
        HTTPException 401/403 when the user is missing or inactive.
    """
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject",
        )
    result = await db.execute(select(User).where(User.id == user_id))
    user: Optional[User] = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )
    return user


def require_role(minimum_role: Role) -> Callable[..., object]:
    """Dependency factory enforcing a minimum hierarchical role.

    Usage::

        @router.delete("/{user_id}", dependencies=[Depends(require_role(Role.ADMIN))])
        async def delete_user(...): ...

    Args:
        minimum_role: The least-privileged role allowed to proceed.

    Returns:
        A FastAPI dependency that yields the authenticated user when
        authorized, otherwise raises ``403``.
    """

    async def _dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if not role_at_least(current_user.role_value, minimum_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role {minimum_role.name} or higher",
            )
        return current_user

    return _dependency


def require_permission(permission: str) -> Callable[..., object]:
    """Dependency factory enforcing a specific permission.

    Prefer :func:`require_role` for hierarchy checks and this helper for
    fine-grained permission checks.
    """

    async def _dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if not role_has_permission(current_user.role_value, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return current_user

    return _dependency


class PaginationParams:
    """Reusable pagination dependency injected via ``Depends``.

    Usage::

        async def list_items(pagination: PaginationParams = Depends()):
            offset = pagination.offset
    """

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
        page_size: int = Query(
            default=settings.DEFAULT_PAGE_SIZE,
            ge=1,
            le=settings.MAX_PAGE_SIZE,
            description="Items per page",
        ),
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        """Zero-based row offset for SQL ``LIMIT/OFFSET``."""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """Maximum number of rows to fetch."""
        return self.page_size


async def get_request_user(request: Request) -> Optional[User]:
    """Best-effort user resolution from the request state.

    Returns ``None`` (rather than raising) so endpoints that optionally
    authenticate (e.g. public dashboard views) can use it.
    """
    return getattr(request.state, "user", None)
