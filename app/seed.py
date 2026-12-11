"""Idempotent database seeding for initial admin user and dummy rooms."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Room, User
from app.security import hash_password

DEFAULT_ROOMS: list[dict] = [
    {"room_number": "101", "capacity": 1, "occupied_count": 0, "monthly_rent": 12000.0},
    {"room_number": "102", "capacity": 2, "occupied_count": 0, "monthly_rent": 8500.0},
    {"room_number": "103", "capacity": 2, "occupied_count": 0, "monthly_rent": 8500.0},
    {"room_number": "201", "capacity": 3, "occupied_count": 0, "monthly_rent": 6500.0},
    {"room_number": "202", "capacity": 4, "occupied_count": 0, "monthly_rent": 5500.0},
]


def seed_data(db: Session) -> None:
    """Seed 1 admin account and 5 dummy rooms if not already present."""
    admin_exists = db.scalar(
        select(User).where(User.email == settings.default_admin_email)
    )
    if admin_exists is None:
        admin = User(
            name=settings.default_admin_name,
            email=settings.default_admin_email,
            password_hash=hash_password(settings.default_admin_password),
            role="admin",
        )
        db.add(admin)

    room_count = db.scalar(select(func.count(Room.id))) or 0
    if room_count == 0:
        for room_spec in DEFAULT_ROOMS:
            db.add(Room(**room_spec))

    db.commit()
