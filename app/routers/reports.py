"""Admin reporting endpoints (CSV exports)."""

import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Allocation, PaymentComplaint, Room, User
from app.security import require_admin

router = APIRouter(prefix="/reports", tags=["Reports"])


def _safe_csv_cell(value: object) -> str:
    """Prevent CSV spreadsheet formula injection on string cells."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


def _month_bounds_utc(month: str) -> tuple[datetime, datetime]:
    year_str, month_str = month.split("-")
    year, month_num = int(year_str), int(month_str)
    start = datetime(year, month_num, 1, tzinfo=timezone.utc)
    if month_num == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month_num + 1, 1, tzinfo=timezone.utc)
    return start, end


@router.get("/monthly-csv")
def export_monthly_revenue_and_dues_csv(
    month: str | None = Query(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Target month in YYYY-MM format (defaults to current UTC month).",
    ),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Export monthly rent revenue and pending dues as a downloadable CSV report."""
    target_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    start_dt, end_dt = _month_bounds_utc(target_month)

    rent_records = list(
        db.scalars(
            select(PaymentComplaint)
            .where(
                PaymentComplaint.type == "rent",
                PaymentComplaint.created_at >= start_dt,
                PaymentComplaint.created_at < end_dt,
            )
            .order_by(PaymentComplaint.created_at.asc(), PaymentComplaint.id.asc())
        )
    )

    users_by_id = {u.id: u for u in db.scalars(select(User))}
    rooms_by_id = {r.id: r for r in db.scalars(select(Room))}
    active_room_by_user: dict[int, Room] = {}
    for alloc in db.scalars(select(Allocation).where(Allocation.status == "active")):
        room = rooms_by_id.get(alloc.room_id)
        if room is not None:
            active_room_by_user[alloc.user_id] = room

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "month",
            "record_id",
            "user_id",
            "tenant_name",
            "tenant_email",
            "room_number",
            "amount",
            "status",
            "created_at",
        ]
    )

    collected_revenue = 0.0
    pending_dues = 0.0
    paid_count = 0
    pending_count = 0

    for rec in rent_records:
        user = users_by_id.get(rec.user_id)
        room = active_room_by_user.get(rec.user_id)
        amount = float(rec.amount or 0.0)
        if rec.status == "paid":
            collected_revenue += amount
            paid_count += 1
        elif rec.status == "pending":
            pending_dues += amount
            pending_count += 1

        writer.writerow(
            [
                target_month,
                rec.id,
                rec.user_id,
                _safe_csv_cell(user.name if user else "Unknown"),
                _safe_csv_cell(user.email if user else ""),
                _safe_csv_cell(room.room_number if room else "N/A"),
                f"{amount:.2f}",
                rec.status,
                rec.created_at.isoformat(),
            ]
        )

    writer.writerow([])
    writer.writerow(["Summary Metric", "Count", "Total Amount"])
    writer.writerow(["Collected Revenue (paid)", paid_count, f"{collected_revenue:.2f}"])
    writer.writerow(["Pending Dues (pending)", pending_count, f"{pending_dues:.2f}"])
    writer.writerow(
        [
            "Total Billed (paid + pending)",
            paid_count + pending_count,
            f"{(collected_revenue + pending_dues):.2f}",
        ]
    )

    filename = f"monthly_revenue_pending_dues_{target_month}.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
