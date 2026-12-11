"""Normalized SQLAlchemy ORM models for the PG/Hostel Management System."""

from datetime import date, datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    """Registered users (admins and tenants)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'tenant')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="tenant")

    allocations: Mapped[list["Allocation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    payments_complaints: Mapped[list["PaymentComplaint"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Room(Base):
    """Hostel/PG rooms and their occupancy/rent metadata."""

    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_rooms_capacity_positive"),
        CheckConstraint(
            "occupied_count >= 0 AND occupied_count <= capacity",
            name="ck_rooms_occupied_bounds",
        ),
        CheckConstraint("monthly_rent >= 0", name="ck_rooms_rent_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_number: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    occupied_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    monthly_rent: Mapped[float] = mapped_column(Float, nullable=False)

    allocations: Mapped[list["Allocation"]] = relationship(back_populates="room")


class Allocation(Base):
    """Links a tenant user to a room with join date and occupancy status."""

    __tablename__ = "allocations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'vacated')", name="ck_allocations_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    room_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    join_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False, default="active")

    user: Mapped["User"] = relationship(back_populates="allocations")
    room: Mapped["Room"] = relationship(back_populates="allocations")


class PaymentComplaint(Base):
    """Unified ledger for tenant rent payments and maintenance complaints."""

    __tablename__ = "payments_complaints"
    __table_args__ = (
        CheckConstraint("type IN ('rent', 'complaint')", name="ck_pc_type"),
        CheckConstraint(
            "status IN ('pending', 'paid', 'open', 'in_progress', 'resolved')",
            name="ck_pc_status",
        ),
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_pc_amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship(back_populates="payments_complaints")
