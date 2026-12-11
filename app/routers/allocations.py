"""Room allocation endpoints with atomic occupancy tracking."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Allocation, Room, User
from app.schemas import AllocationCreate, AllocationResponse, AllocationStatusUpdate
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/allocations", tags=["Allocations"])


@router.get("", response_model=list[AllocationResponse])
def list_allocations(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Allocation]:
    """List allocations (admins see all; tenants see only their own)."""
    stmt = select(Allocation).order_by(Allocation.id.desc())
    if current_user.role != "admin":
        stmt = stmt.where(Allocation.user_id == current_user.id)
    if status_filter is not None:
        stmt = stmt.where(Allocation.status == status_filter)
    return list(db.scalars(stmt))


@router.post("", response_model=AllocationResponse, status_code=status.HTTP_201_CREATED)
def create_allocation(
    payload: AllocationCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Allocation:
    """Allocate a tenant to a room and increment room occupancy (admin only)."""
    tenant = db.get(User, payload.user_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if tenant.role != "tenant":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only tenant accounts can be allocated to rooms.",
        )

    existing_active = db.scalar(
        select(Allocation).where(
            Allocation.user_id == payload.user_id,
            Allocation.status == "active",
        )
    )
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant already has an active room allocation.",
        )

    room = db.get(Room, payload.room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    if room.occupied_count >= room.capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Room {room.room_number} is already at full capacity.",
        )

    allocation = Allocation(
        user_id=payload.user_id,
        room_id=payload.room_id,
        join_date=payload.join_date or date.today(),
        status="active",
    )
    room.occupied_count += 1
    db.add(allocation)
    db.commit()
    db.refresh(allocation)
    return allocation


@router.patch("/{allocation_id}", response_model=AllocationResponse)
def update_allocation_status(
    allocation_id: int,
    payload: AllocationStatusUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Allocation:
    """Vacate an active allocation and decrement room occupancy (admin only)."""
    allocation = db.get(Allocation, allocation_id)
    if allocation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Allocation not found.",
        )

    if allocation.status == payload.status:
        return allocation

    if allocation.status == "vacated" and payload.status == "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reactivate a vacated allocation; create a new allocation instead.",
        )

    room = db.get(Room, allocation.room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    if allocation.status == "active" and payload.status == "vacated":
        allocation.status = "vacated"
        if room.occupied_count > 0:
            room.occupied_count -= 1

    db.commit()
    db.refresh(allocation)
    return allocation
