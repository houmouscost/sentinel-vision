"""Database seed script — creates initial roles, super admin, sample cameras, and demo data.

Usage:
    docker compose exec backend python -m scripts.seed_db
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import AsyncSessionLocal, engine
from app.models.user import User, Role, UserRole
from app.models.camera import Camera, CameraGroup
from app.core.security import hash_password


ROLES = [
    (UserRole.SUPER_ADMIN, "Super Admin", "Full system access including user management and system config"),
    (UserRole.ADMIN, "Admin", "Manage cameras, users (except super admin), view all data"),
    (UserRole.SECURITY_OFFICER, "Security Officer", "Monitor live feeds, manage incidents, view events"),
    (UserRole.VIEWER, "Viewer", "Read-only access to dashboard and events"),
]

SAMPLE_CAMERAS = [
    {
        "name": "Front Entrance",
        "location": "Building A - Main Entrance",
        "rtsp_url": "rtsp://camera1.local:554/stream1",
        "rtsp_transport": "tcp",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "recording_enabled": True,
        "ai_processing_enabled": True,
    },
    {
        "name": "Parking Lot North",
        "location": "Parking Area - North Side",
        "rtsp_url": "rtsp://camera2.local:554/stream1",
        "rtsp_transport": "tcp",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "recording_enabled": True,
        "ai_processing_enabled": True,
    },
    {
        "name": "Loading Dock",
        "location": "Warehouse - Loading Dock",
        "rtsp_url": "rtsp://camera3.local:554/stream1",
        "rtsp_transport": "udp",
        "width": 1280,
        "height": 720,
        "fps": 25,
        "recording_enabled": False,
        "ai_processing_enabled": True,
    },
    {
        "name": "Lobby Reception",
        "location": "Building A - Lobby",
        "rtsp_url": "rtsp://camera4.local:554/stream1",
        "rtsp_transport": "tcp",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "recording_enabled": True,
        "ai_processing_enabled": True,
    },
]


async def seed():
    """Seed the database with initial data."""
    async with AsyncSessionLocal() as session:
        # ─── Create Roles ────────────────────────────────────────────────
        for role_id, name, description in ROLES:
            exists = await session.execute(
                select(Role).where(Role.id == role_id)
            )
            if not exists.scalar_one_or_none():
                session.add(Role(id=role_id, name=name, description=description))
                print(f"  + Created role: {name}")
        await session.flush()

        # ─── Create Super Admin ──────────────────────────────────────────
        admin_email = "admin@sentinelvision.local"
        exists = await session.execute(
            select(User).where(User.email == admin_email)
        )
        if not exists.scalar_one_or_none():
            admin = User(
                email=admin_email,
                username="superadmin",
                full_name="System Administrator",
                hashed_password=hash_password("ChangeMe!2024"),
                role_id=UserRole.SUPER_ADMIN,
                is_active=True,
                is_verified=True,
            )
            session.add(admin)
            print(f"  + Created super admin: {admin_email} (password: ChangeMe!2024)")

        # ─── Create Security Officer Demo ────────────────────────────────
        officer_email = "security@sentinelvision.local"
        exists = await session.execute(
            select(User).where(User.email == officer_email)
        )
        if not exists.scalar_one_or_none():
            officer = User(
                email=officer_email,
                username="security",
                full_name="Security Officer",
                hashed_password=hash_password("Security!2024"),
                role_id=UserRole.SECURITY_OFFICER,
                is_active=True,
                is_verified=True,
            )
            session.add(officer)
            print(f"  + Created security officer: {officer_email} (password: Security!2024)")

        # ─── Create Camera Group ─────────────────────────────────────────
        group_name = "Building A"
        exists = await session.execute(
            select(CameraGroup).where(CameraGroup.name == group_name)
        )
        group = exists.scalar_one_or_none()
        if not group:
            group = CameraGroup(name=group_name, description="Building A cameras")
            session.add(group)
            await session.flush()
            print(f"  + Created camera group: {group_name}")

        # ─── Create Sample Cameras ───────────────────────────────────────
        for cam_data in SAMPLE_CAMERAS:
            exists = await session.execute(
                select(Camera).where(Camera.name == cam_data["name"])
            )
            if not exists.scalar_one_or_none():
                camera = Camera(
                    **cam_data,
                    group_id=group.id,
                    status="online" if cam_data["name"] != "Loading Dock" else "offline",
                )
                session.add(camera)
                print(f"  + Created camera: {cam_data['name']}")

        await session.commit()
        print("\n✓ Database seeded successfully!")
        print("  Login: admin@sentinelvision.local / ChangeMe!2024")
        print("  Login: security@sentinelvision.local / Security!2024")


if __name__ == "__main__":
    print("Seeding SentinelVision database...")
    asyncio.run(seed())
