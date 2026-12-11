"""Rent payment and complaint management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PaymentComplaint, User
from app.schemas import (
    PaymentComplaintCreate,
    PaymentComplaintResponse,
    PaymentComplaintStatusUpdate,
    RecordType,
)
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/payments-complaints", tags=["Payments & Complaints"])

VALID_STATUSES_BY_TYPE: dict[str, set[str]] = {
    "rent": {"pending", "paid"},
    "complaint": {"open", "in_progress", "resolved"},
}

DEFAULT_STATUS_BY_TYPE: dict[str, str] = {
    "rent": "pending",
    "complaint": "open",
}


@router.get("", response_model=list[PaymentComplaintResponse])
def list_payments_complaints(
    record_type: RecordType | None = Query(default=None, alias="type"),
    status_filter: str | None = Query(default=None, alias="status"),
    user_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentComplaint]:
    """List rent payments and complaints (admins see all; tenants see only their own)."""
    stmt = select(PaymentComplaint).order_by(PaymentComplaint.id.desc())
    if current_user.role != "admin":
        stmt = stmt.where(PaymentComplaint.user_id == current_user.id)
    elif user_id is not None:
        stmt = stmt.where(PaymentComplaint.user_id == user_id)

    if record_type is not None:
        stmt = stmt.where(PaymentComplaint.type == record_type)
    if status_filter is not None:
        stmt = stmt.where(PaymentComplaint.status == status_filter)

    return list(db.scalars(stmt))


@router.post(
    "",
    response_model=PaymentComplaintResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment_or_complaint(
    payload: PaymentComplaintCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentComplaint:
    """Create a rent payment or complaint record."""
    if current_user.role == "tenant":
        if payload.user_id is not None and payload.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tenants can only create records for themselves.",
            )
        target_user_id = current_user.id
    else:
        target_user_id = payload.user_id if payload.user_id is not None else current_user.id
        target_user = db.get(User, target_user_id)
        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user not found.",
            )

    record = PaymentComplaint(
        user_id=target_user_id,
        type=payload.type,
        amount=payload.amount,
        status=DEFAULT_STATUS_BY_TYPE[payload.type],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.patch("/{record_id}", response_model=PaymentComplaintResponse)
def update_payment_complaint_status(
    record_id: int,
    payload: PaymentComplaintStatusUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaymentComplaint:
    """Update the status of a rent payment or complaint (admin only)."""
    record = db.get(PaymentComplaint, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record not found.",
        )

    allowed = VALID_STATUSES_BY_TYPE[record.type]
    if payload.status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{payload.status}' for type '{record.type}'. Allowed: {sorted(allowed)}.",
        )

    record.status = payload.status
    db.commit()
    db.refresh(record)
    return record
