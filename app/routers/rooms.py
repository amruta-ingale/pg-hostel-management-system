"""Room management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Allocation, Room, User
from app.schemas import RoomCreate, RoomResponse, RoomUpdate
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/rooms", tags=["Rooms"])


@router.get("", response_model=list[RoomResponse])
def list_rooms(
    available_only: bool = Query(default=False),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Room]:
    """List rooms, optionally filtering to rooms with vacant beds."""
    stmt = select(Room).order_by(Room.room_number)
    if available_only:
        stmt = stmt.where(Room.occupied_count < Room.capacity)
    return list(db.scalars(stmt))


@router.get("/{room_id}", response_model=RoomResponse)
def get_room(
    room_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Room:
    """Fetch a single room by ID."""
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    return room


@router.post("", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Room:
    """Create a new hostel room (admin only)."""
    room_number = payload.room_number.strip()
    existing = db.scalar(select(Room).where(Room.room_number == room_number))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Room {room_number} already exists.",
        )

    room = Room(
        room_number=room_number,
        capacity=payload.capacity,
        occupied_count=0,
        monthly_rent=payload.monthly_rent,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.patch("/{room_id}", response_model=RoomResponse)
def update_room(
    room_id: int,
    payload: RoomUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Room:
    """Update room details while preserving occupancy bounds (admin only)."""
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    if payload.room_number is not None:
        new_number = payload.room_number.strip()
        conflict = db.scalar(
            select(Room).where(Room.room_number == new_number, Room.id != room_id)
        )
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Room {new_number} already exists.",
            )
        room.room_number = new_number

    if payload.capacity is not None:
        if payload.capacity < room.occupied_count:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Capacity cannot be lower than current occupied_count.",
            )
        room.capacity = payload.capacity

    if payload.monthly_rent is not None:
        room.monthly_rent = payload.monthly_rent

    db.commit()
    db.refresh(room)
    return room


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(
    room_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    """Delete a room that has no occupancy or allocation history (admin only)."""
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    if room.occupied_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete an occupied room.",
        )

    allocation_refs = (
        db.scalar(select(func.count(Allocation.id)).where(Allocation.room_id == room_id))
        or 0
    )
    if allocation_refs > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a room with existing allocation records.",
        )

    db.delete(room)
    db.commit()
