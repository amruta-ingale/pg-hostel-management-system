"""FastAPI application entry point for the PG/Hostel Management System."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.routers import allocations, auth, payments_complaints, reports, rooms
from app.seed import seed_data

STATIC_DIR = Path(__file__).resolve().parent / "static"


def ensure_indexes() -> None:
    """Create expected SQL indexes if tables were initialized prior to index additions."""
    index_statements = (
        "CREATE INDEX IF NOT EXISTS ix_allocations_user_id ON allocations (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_allocations_status ON allocations (status)",
        "CREATE INDEX IF NOT EXISTS ix_payments_complaints_user_id ON payments_complaints (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_payments_complaints_status ON payments_complaints (status)",
    )
    with engine.begin() as conn:
        for stmt in index_statements:
            conn.execute(text(stmt))


def init_db() -> None:
    """Create tables, ensure indexes, and run idempotent seed data."""
    Base.metadata.create_all(bind=engine)
    ensure_indexes()
    with SessionLocal() as db:
        seed_data(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="REST API & Bootstrap dashboard for managing PG/Hostel users, rooms, allocations, rent payments, and complaints.",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(auth.router)
app.include_router(rooms.router)
app.include_router(allocations.router)
app.include_router(payments_complaints.router)
app.include_router(reports.router)


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    """Serve the responsive Bootstrap frontend dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Basic service health check."""
    return {"status": "ok"}
