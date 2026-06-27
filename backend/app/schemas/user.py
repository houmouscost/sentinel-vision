"""User management schemas (create / update / response)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.rbac import Role


class UserCreate(BaseModel):
    """Payload to register/create a new user."""

    email: EmailStr
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=32)
    role_names: List[str] = Field(
        default_factory=lambda: [Role.VIEWER.name],
        description="List of role names to assign (must exist in Role enum)",
    )
    is_active: bool = True

    @field_validator("role_names")
    @classmethod
    def _validate_roles(cls, v: List[str]) -> List[str]:
        """Ensure every supplied role name is a valid :class:`Role`."""
        valid = set(Role.__members__)
        invalid = [r for r in v if r not in valid]
        if invalid:
            raise ValueError(f"Unknown role(s): {invalid}. Valid: {sorted(valid)}")
        if not v:
            raise ValueError("At least one role is required")
        return v


class UserUpdate(BaseModel):
    """Payload for partially updating an existing user."""

    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=32)
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    role_names: Optional[List[str]] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None
    avatar_url: Optional[str] = Field(default=None, max_length=512)

    @field_validator("role_names")
    @classmethod
    def _validate_roles(cls, v):
        if v is None:
            return v
        valid = set(Role.__members__)
        invalid = [r for r in v if r not in valid]
        if invalid:
            raise ValueError(f"Unknown role(s): {invalid}. Valid: {sorted(valid)}")
        return v


class UserResponse(BaseModel):
    """Public representation of a user (no secrets)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    username: str
    full_name: str
    phone: Optional[str] = None
    is_active: bool
    is_verified: bool
    role_names: List[str] = Field(default_factory=list)
    primary_role: str
    avatar_url: Optional[str] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
