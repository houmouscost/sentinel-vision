"""Security utilities: JWT issuance/verification and password hashing.

Provides:
* :func:`hash_password` / :func:`verify_password` - bcrypt hashing.
* :func:`create_access_token` / :func:`create_refresh_token` - JWT minting.
* :func:`decode_token` - JWT verification with audience/issuer checks.
* :class:`TokenBlacklist` - async Redis-backed token revocation store.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt
from passlib.context import CryptContext

from app.config import settings
from app.core.rbac import Role

# ---------------------------------------------------------------------------
# Password hashing (bcrypt)
# ---------------------------------------------------------------------------
pwd_context: CryptContext = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=settings.BCRYPT_ROUNDS,
)


def hash_password(raw_password: str) -> str:
    """Hash a plaintext password using bcrypt.

    Args:
        raw_password: The plaintext password supplied by the user.

    Returns:
        A bcrypt hash string suitable for persistent storage.
    """
    return pwd_context.hash(raw_password)


def verify_password(raw_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash.

    Args:
        raw_password: The plaintext candidate password.
        hashed_password: The previously computed bcrypt hash.

    Returns:
        ``True`` when the password matches the hash.
    """
    return pwd_context.verify(raw_password, hashed_password)


# ---------------------------------------------------------------------------
# JWT helpers
# ---------------------------------------------------------------------------
def _utcnow() -> datetime:
    """Return the current UTC time as a timezone-aware datetime."""
    return datetime.now(timezone.utc)


def create_access_token(
    subject: str | int,
    role: Role,
    extra_claims: Optional[dict[str, Any]] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a short-lived JWT access token.

    Args:
        subject: Unique identifier of the user (typically user id / email).
        role: The :class:`Role` to embed for RBAC checks.
        extra_claims: Additional claims merged into the payload.
        expires_delta: Override the default access-token lifetime.

    Returns:
        A signed compact JWT string.
    """
    now = _utcnow()
    expire = now + (
        expires_delta
        or timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role.name,
        "role_value": int(role),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "nbf": now,
        "exp": expire,
        "type": "access",
        "jti": uuid.uuid4().hex,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    subject: str | int,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a long-lived JWT refresh token.

    Refresh tokens intentionally carry a minimal payload (no role) and a
    distinct ``type`` claim so they cannot be confused with access tokens.
    """
    now = _utcnow()
    expire = now + (
        expires_delta or timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "nbf": now,
        "exp": expire,
        "type": "refresh",
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected_type: Optional[str] = None) -> dict[str, Any]:
    """Decode and verify a JWT, enforcing issuer/audience and type.

    Args:
        token: The compact JWT to verify.
        expected_type: If provided, the token ``type`` claim must match.

    Returns:
        The decoded claim payload.

    Raises:
        jwt.PyJWTError: If the token is invalid, expired, or malformed.
    """
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        options={"require": ["exp", "iat", "sub", "type"]},
    )
    if expected_type and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(
            f"Expected token type '{expected_type}', got '{payload.get('type')}'"
        )
    return payload


# ---------------------------------------------------------------------------
# Token blacklist (Redis-backed)
# ---------------------------------------------------------------------------
class TokenBlacklist:
    """Async Redis-backed set of revoked token IDs (``jti``).

    Used to support stateless logout and refresh-token rotation revocation.
    Falls back to an in-process ``set`` when Redis is unavailable so that
    the application remains bootable.
    """

    _PREFIX = "revoked:"
    _ACCESS_TTL = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 60
    _REFRESH_TTL = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600 + 3600

    def __init__(self) -> None:
        self._fallback: set[str] = set()
        self._redis = None  # Lazily attached at runtime.

    async def _get_redis(self):  # type: ignore[no-untyped-def]
        """Lazily obtain a Redis client, returning ``None`` if unavailable."""
        if self._redis is not None:
            return self._redis
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(
                settings.redis_url, decode_responses=True
            )
        except Exception:
            self._redis = None
        return self._redis

    async def revoke(self, jti: str, token_type: str = "access") -> None:
        """Add a token id to the revocation set with an appropriate TTL."""
        key = f"{self._PREFIX}{jti}"
        ttl = self._REFRESH_TTL if token_type == "refresh" else self._ACCESS_TTL
        redis = await self._get_redis()
        if redis is not None:
            await redis.set(key, "1", ex=ttl)
        else:
            self._fallback.add(jti)

    async def is_revoked(self, jti: str) -> bool:
        """Return ``True`` if the token id has been revoked."""
        key = f"{self._PREFIX}{jti}"
        redis = await self._get_redis()
        if redis is not None:
            return bool(await redis.get(key))
        return jti in self._fallback


token_blacklist: TokenBlacklist = TokenBlacklist()
