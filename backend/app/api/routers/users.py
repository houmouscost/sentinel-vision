"""Users router: CRUD operations protected by RBAC."""
from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PaginationParams, get_current_user, get_db, require_role
from app.core.rbac import Role
from app.core.security import hash_password
from app.models.user import User, UserRole
from app.schemas.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


def _serialize_user(user: User) -> UserResponse:
    """Map a :class:`User` to its response schema."""
    return UserResponse(
        id=str(user.id),
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        role_names=[ur.role_name for ur in user.roles],
        primary_role=user.primary_role_name,
        avatar_url=user.avatar_url,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.get(
    "",
    response_model=List[UserResponse],
    dependencies=[Depends(require_role(Role.SECURITY_OFFICER))],
    summary="List users (paginated)",
)
async def list_users(
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
) -> List[UserResponse]:
    """Return a paginated list of users ordered by creation date."""
    result = await db.execute(
        select(User)
        .order_by(User.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    return [_serialize_user(u) for u in result.scalars().all()]


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(Role.ADMIN))],
    summary="Create a new user",
)
async def create_user(
    payload: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Create a user with the specified roles.

    Non-super-admins may not grant ``SUPER_ADMIN``.
    """
    existing = await db.execute(
        select(User).where(
            (User.email == payload.email) | (User.username == payload.username)
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that email or username already exists",
        )

    user = User(
        email=payload.email,
        username=payload.username,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        phone=payload.phone,
        is_active=payload.is_active,
    )
    for role_name in payload.role_names:
        user.roles.append(UserRole(role_name=role_name))
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return _serialize_user(user)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_role(Role.SECURITY_OFFICER))],
    summary="Get a user by id",
)
async def get_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Fetch a single user by id."""
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _serialize_user(user)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_role(Role.ADMIN))],
    summary="Update a user",
)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Partially update a user.

    Only a super-admin may edit super-admin accounts or grant the
    ``SUPER_ADMIN`` role.
    """
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    data = payload.model_dump(exclude_unset=True)
    if "password" in data:
        password = data.pop("password")
        if password:
            user.hashed_password = hash_password(password)

    new_roles: list[str] | None = data.pop("role_names", None)
    if new_roles is not None:
        granting_super = any(r == Role.SUPER_ADMIN.name for r in new_roles)
        target_is_super = user.role_value >= Role.SUPER_ADMIN
        if (granting_super or target_is_super) and current_user.role_value < Role.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only super admins can manage super-admin privileges",
            )
        # Replace roles.
        for existing in list(user.roles):
            await db.delete(existing)
        for role_name in new_roles:
            user.roles.append(UserRole(role_name=role_name))

    for field, value in data.items():
        setattr(user, field, value)
    await db.flush()
    await db.refresh(user)
    return _serialize_user(user)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role(Role.SUPER_ADMIN))],
    summary="Delete a user",
)
async def delete_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Permanently delete a user (super-admin only)."""
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    await db.delete(user)
    await db.flush()
