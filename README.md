# PG/Hostel Management System (FastAPI + SQLite)

A clean REST API for managing a PG/Hostel built with **FastAPI**, **SQLAlchemy 2.0**, and **SQLite** (with `PRAGMA foreign_keys=ON` enforced).

## Normalized Database Schema

1. **`users`**: `id`, `name`, `email`, `password_hash`, `role` (`admin` / `tenant`)
2. **`rooms`**: `id`, `room_number`, `capacity`, `occupied_count`, `monthly_rent`
3. **`allocations`**: `id`, `user_id` (FK -> `users.id`), `room_id` (FK -> `rooms.id`), `join_date`, `status` (`active` / `vacated`)
4. **`payments_complaints`**: `id`, `user_id` (FK -> `users.id`), `type` (`rent` / `complaint`), `amount`, `status`, `created_at`

## Default Seed Data

On application startup, `app.seed.seed_data` idempotently seeds:
- **1 Admin Account**:
  - Email: `admin@pghostel.local`
  - Password: `Admin@123`
- **5 Dummy Rooms**:
  - `101` (capacity `1`, rent `12000.0`)
  - `102` (capacity `2`, rent `8500.0`)
  - `103` (capacity `2`, rent `8500.0`)
  - `201` (capacity `3`, rent `6500.0`)
  - `202` (capacity `4`, rent `5500.0`)

## Running Locally

```powershell
# Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# Start the API server & Bootstrap dashboard
uvicorn app.main:app --reload
```

- **Dashboard UI**: `http://127.0.0.1:8000/`
- **Interactive Swagger docs**: `http://127.0.0.1:8000/docs`
- **Admin Monthly CSV Report**: `GET /reports/monthly-csv` (or click **Export Monthly CSV** in the Admin dashboard)

## Running Tests

```powershell
pytest -v
```
