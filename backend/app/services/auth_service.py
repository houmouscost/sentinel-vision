"""Authentication service: login, refresh, and logout orchestration."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.rbac import Role
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_blacklist,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import TokenResponse


class AuthError(Exception):
    """Base error for authentication failures."""


class InvalidCredentialsError(AuthError):
    """Raised when username/password do not match."""


class InactiveUserError(AuthError):
    """Raised when the authenticated user is disabled."""


class InvalidTokenError(AuthError):
    """Raised when a refresh token is invalid/expired/revoked."""


async def authenticate_user(
    db: AsyncSession, username: str, password: str
) -> User:
    """Validate credentials and return the active user.

    Args:
        db: Async database session.
        username: Username or email supplied by the client.
        password: Plaintext password.

    Returns:
        The authenticated :class:`User`.

    Raises:
        InvalidCredentialsError: If no user matches or password is wrong.
        InactiveUserError: If the user account is disabled.
    """
    stmt = select(User).where(
        (User.username == username) | (User.email == username)
    )
    result = await db.execute(stmt)
    user: Optional[User] = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError("Incorrect username or password")
    if not user.is_active:
        raise InactiveUserError("User account is disabled")
    return user


def _build_token_pair(user: User) -> TokenResponse:
    """Create an access+refresh token pair for ``user``."""
    role = user.role_value
    access = create_access_token(subject=user.id, role=role)
    refresh = create_refresh_token(subject=user.id)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
    )


async def login(
    db: AsyncSession, username: str, password: str
) -> Tuple[User, TokenResponse]:
    """Authenticate a user and issue a fresh token pair.

    Also records :attr:`User.last_login_at`.

    Returns:
        A tuple of ``(user, tokens)``.
    """
    user = await authenticate_user(db, username, password)
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    tokens = _build_token_pair(user)
    return user, tokens


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenResponse:
    """Exchange a valid refresh token for a new token pair (rotation).

    The supplied refresh token is revoked immediately after use to
    mitigate replay attacks.
    """
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except Exception as exc:  # noqa: BLE001
        raise InvalidTokenError("Invalid or expired refresh token") from exc

    jti = payload.get("jti")
    if jti and await token_blacklist.is_revoked(jti):
        raise InvalidTokenError("Refresh token has been revoked")

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == user_id))
    user: Optional[User] = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise InvalidTokenError("User not found or inactive")

    # Rotate: revoke the consumed refresh token before issuing new ones.
    if jti:
        await token_blacklist.revoke(jti, token_type="refresh")

    return _build_token_pair(user)


async def logout(access_token: str, refresh_token: Optional[str] = None) -> None:
    """Revoke the supplied access (and optional refresh) tokens.

    Accepts tokens that have already been decoded by the caller; this
    function only enforces revocation and never raises on malformed input.
    """
    for token, expected_type in (
        (access_token, "access"),
        (refresh_token, "refresh"),
    ):
        if not token:
            continue
        try:
            payload = decode_token(token, expected_type=expected_type)
        except Exception:  # noqa: BLE001
            continue
        jti = payload.get("jti")
        if jti:
            await token_blacklist.revoke(jti, token_type=expected_type)


async def create_user_with_password(
    db: AsyncSession,
    *,
    email: str,
    username: str,
    full_name: str,
    password: str,
    role_names: Optional[list[str]] = None,
    phone: Optional[str] = None,
) -> User:
    """Convenience helper to hash a password and persist a user.

    Note: this is used by seeders; normal user creation flows through
    the user service which assigns roles via :class:`UserRole`.
    """
    from app.models.user import UserRole

    user = User(
        email=email,
        username=username,
        full_name=full_name,
        hashed_password=hash_password(password),
        phone=phone,
        is_active=True,
        is_verified=False,
    )
    roles = role_names or [Role.VIEWER.name]
    for role_name in roles:
        user.roles.append(UserRole(role_name=role_name))
    db.add(user)
    await db.flush()
    return user


__all__ = [
    "AuthError",
    "InvalidCredentialsError",
    "InactiveUserError",
    "InvalidTokenError",
    "authenticate_user",
    "login",
    "refresh_tokens",
    "logout",
    "create_user_with_password",
]
