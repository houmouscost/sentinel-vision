"""Authentication request/response schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Credentials submitted by the user to obtain tokens."""

    username: str = Field(..., min_length=1, max_length=64, description="Username or email")
    password: str = Field(..., min_length=1, max_length=128)


class TokenPayload(BaseModel):
    """Decoded JWT payload surfaced to the application layer."""

    sub: str
    role: Optional[str] = None
    role_value: Optional[int] = None
    type: str
    iss: Optional[str] = None
    aud: Optional[str] = None
    iat: Optional[datetime] = None
    exp: Optional[datetime] = None
    jti: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class TokenResponse(BaseModel):
    """Access + refresh token pair returned after login/refresh."""

    model_config = ConfigDict(from_attributes=True)

    access_token: str = Field(..., description="Short-lived JWT access token")
    refresh_token: str = Field(..., description="Long-lived JWT refresh token")
    token_type: str = Field(default="bearer")
    expires_in: int = Field(..., description="Access-token lifetime in seconds")
    refresh_expires_in: int = Field(..., description="Refresh-token lifetime in seconds")


class RefreshTokenRequest(BaseModel):
    """Body for the ``POST /auth/refresh`` endpoint."""

    refresh_token: str = Field(..., min_length=1)


class LogoutRequest(BaseModel):
    """Body for the ``POST /auth/logout`` endpoint (optional token revocation)."""

    refresh_token: Optional[str] = Field(
        default=None, description="Refresh token to revoke"
    )
