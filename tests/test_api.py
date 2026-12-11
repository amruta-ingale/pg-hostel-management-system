"""End-to-end API and database schema tests."""

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.config import settings
from app.seed import seed_data


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _register_and_login(
    client: TestClient, name: str, email: str, password: str = "Tenant@123"
) -> tuple[dict, str]:
    reg = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    login_data = _login(client, email, password)
    return reg.json(), login_data["access_token"]


def test_schema_columns_and_foreign_keys(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    tables = set(inspector.get_table_names())
    assert {"users", "rooms", "allocations", "payments_complaints"}.issubset(tables)

    assert {c["name"] for c in inspector.get_columns("users")} == {
        "id",
        "name",
        "email",
        "password_hash",
        "role",
    }
    assert {c["name"] for c in inspector.get_columns("rooms")} == {
        "id",
        "room_number",
        "capacity",
        "occupied_count",
        "monthly_rent",
    }
    assert {c["name"] for c in inspector.get_columns("allocations")} == {
        "id",
        "user_id",
        "room_id",
        "join_date",
        "status",
    }
    assert {c["name"] for c in inspector.get_columns("payments_complaints")} == {
        "id",
        "user_id",
        "type",
        "amount",
        "status",
        "created_at",
    }

    fk_enabled = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert fk_enabled == 1

    alloc_indexed_cols = {
        col for idx in inspector.get_indexes("allocations") for col in idx["column_names"]
    }
    assert {"user_id", "status"}.issubset(alloc_indexed_cols)

    pc_indexed_cols = {
        col
        for idx in inspector.get_indexes("payments_complaints")
        for col in idx["column_names"]
    }
    assert {"user_id", "status"}.issubset(pc_indexed_cols)


def test_seed_is_idempotent(client: TestClient, db_session: Session) -> None:
    seed_data(db_session)

    admin_login = _login(
        client, settings.default_admin_email, settings.default_admin_password
    )
    assert admin_login["user"]["role"] == "admin"

    users_resp = client.get(
        "/auth/users", headers=_auth_header(admin_login["access_token"])
    )
    assert users_resp.status_code == 200
    assert len(users_resp.json()) == 1

    rooms_resp = client.get(
        "/rooms", headers=_auth_header(admin_login["access_token"])
    )
    assert rooms_resp.status_code == 200
    assert len(rooms_resp.json()) == 5


def test_auth_and_rbac(client: TestClient) -> None:
    assert client.get("/rooms").status_code == 401

    tenant, tenant_token = _register_and_login(client, "Alice", "alice@example.com")
    assert tenant["role"] == "tenant"

    dup = client.post(
        "/auth/register",
        json={"name": "Alice2", "email": "alice@example.com", "password": "Password1"},
    )
    assert dup.status_code == 409

    me_resp = client.get("/auth/me", headers=_auth_header(tenant_token))
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"

    # Tenant cannot perform admin actions
    forbidden = client.post(
        "/rooms",
        json={"room_number": "301", "capacity": 2, "monthly_rent": 9000},
        headers=_auth_header(tenant_token),
    )
    assert forbidden.status_code == 403


def test_room_crud_and_allocations_lifecycle(client: TestClient) -> None:
    admin_token = _login(
        client, settings.default_admin_email, settings.default_admin_password
    )["access_token"]

    # Create a single-bed room
    room_resp = client.post(
        "/rooms",
        json={"room_number": "301", "capacity": 1, "monthly_rent": 11000},
        headers=_auth_header(admin_token),
    )
    assert room_resp.status_code == 201
    room_id = room_resp.json()["id"]

    t1, t1_token = _register_and_login(client, "Bob", "bob@example.com")
    t2, _ = _register_and_login(client, "Carol", "carol@example.com")

    # Allocate Bob to Room 301
    alloc_resp = client.post(
        "/allocations",
        json={"user_id": t1["id"], "room_id": room_id},
        headers=_auth_header(admin_token),
    )
    assert alloc_resp.status_code == 201
    alloc_id = alloc_resp.json()["id"]
    assert alloc_resp.json()["status"] == "active"

    # Occupancy updated to 1/1
    room_after = client.get(f"/rooms/{room_id}", headers=_auth_header(admin_token)).json()
    assert room_after["occupied_count"] == 1

    # Room is now full -> Carol cannot be allocated
    full_resp = client.post(
        "/allocations",
        json={"user_id": t2["id"], "room_id": room_id},
        headers=_auth_header(admin_token),
    )
    assert full_resp.status_code == 409

    # Cannot delete occupied room
    del_occupied = client.delete(f"/rooms/{room_id}", headers=_auth_header(admin_token))
    assert del_occupied.status_code == 409

    # Tenant sees only own allocations
    bob_allocs = client.get("/allocations", headers=_auth_header(t1_token)).json()
    assert len(bob_allocs) == 1
    assert bob_allocs[0]["id"] == alloc_id

    # Vacate allocation -> occupied_count drops back to 0
    vacate_resp = client.patch(
        f"/allocations/{alloc_id}",
        json={"status": "vacated"},
        headers=_auth_header(admin_token),
    )
    assert vacate_resp.status_code == 200
    assert vacate_resp.json()["status"] == "vacated"

    room_vacated = client.get(f"/rooms/{room_id}", headers=_auth_header(admin_token)).json()
    assert room_vacated["occupied_count"] == 0

    # Carol can now be allocated to Room 301
    realloc_resp = client.post(
        "/allocations",
        json={"user_id": t2["id"], "room_id": room_id},
        headers=_auth_header(admin_token),
    )
    assert realloc_resp.status_code == 201


def test_payments_and_complaints_workflow(client: TestClient) -> None:
    admin_token = _login(
        client, settings.default_admin_email, settings.default_admin_password
    )["access_token"]
    _, alice_token = _register_and_login(client, "Alice", "alice2@example.com")
    bob, bob_token = _register_and_login(client, "Bob", "bob2@example.com")

    # Rent requires amount > 0
    bad_rent = client.post(
        "/payments-complaints",
        json={"type": "rent"},
        headers=_auth_header(alice_token),
    )
    assert bad_rent.status_code == 422

    # Valid rent payment & complaint
    rent_resp = client.post(
        "/payments-complaints",
        json={"type": "rent", "amount": 8500},
        headers=_auth_header(alice_token),
    )
    assert rent_resp.status_code == 201
    rent_id = rent_resp.json()["id"]
    assert rent_resp.json()["status"] == "pending"

    complaint_resp = client.post(
        "/payments-complaints",
        json={"type": "complaint"},
        headers=_auth_header(bob_token),
    )
    assert complaint_resp.status_code == 201
    complaint_id = complaint_resp.json()["id"]
    assert complaint_resp.json()["status"] == "open"
    assert complaint_resp.json()["amount"] is None

    # Tenant cannot create record for another user
    spoof = client.post(
        "/payments-complaints",
        json={"user_id": bob["id"], "type": "complaint"},
        headers=_auth_header(alice_token),
    )
    assert spoof.status_code == 403

    # Tenants only see their own records; admin sees both
    assert len(client.get("/payments-complaints", headers=_auth_header(alice_token)).json()) == 1
    assert len(client.get("/payments-complaints", headers=_auth_header(admin_token)).json()) == 2

    # Admin updates status; invalid cross-type status rejected
    bad_status = client.patch(
        f"/payments-complaints/{rent_id}",
        json={"status": "resolved"},
        headers=_auth_header(admin_token),
    )
    assert bad_status.status_code == 400

    paid_resp = client.patch(
        f"/payments-complaints/{rent_id}",
        json={"status": "paid"},
        headers=_auth_header(admin_token),
    )
    assert paid_resp.status_code == 200
    assert paid_resp.json()["status"] == "paid"

    resolved_resp = client.patch(
        f"/payments-complaints/{complaint_id}",
        json={"status": "resolved"},
        headers=_auth_header(admin_token),
    )
    assert resolved_resp.status_code == 200
    assert resolved_resp.json()["status"] == "resolved"


def test_monthly_csv_report_and_dashboard_routes(client: TestClient) -> None:
    admin_token = _login(
        client, settings.default_admin_email, settings.default_admin_password
    )["access_token"]
    _, tenant_token = _register_and_login(client, "Diana", "diana@example.com")

    # Tenants cannot export CSV report
    forbidden = client.get("/reports/monthly-csv", headers=_auth_header(tenant_token))
    assert forbidden.status_code == 403

    # Create one paid rent, one pending rent, and one complaint
    paid_rent = client.post(
        "/payments-complaints",
        json={"type": "rent", "amount": 8500},
        headers=_auth_header(tenant_token),
    ).json()
    client.patch(
        f"/payments-complaints/{paid_rent['id']}",
        json={"status": "paid"},
        headers=_auth_header(admin_token),
    )
    client.post(
        "/payments-complaints",
        json={"type": "rent", "amount": 6500},
        headers=_auth_header(tenant_token),
    )
    client.post(
        "/payments-complaints",
        json={"type": "complaint"},
        headers=_auth_header(tenant_token),
    )

    csv_resp = client.get("/reports/monthly-csv", headers=_auth_header(admin_token))
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=" in csv_resp.headers["content-disposition"]

    csv_text = csv_resp.text
    assert "diana@example.com" in csv_text
    assert "Collected Revenue (paid),1,8500.00" in csv_text
    assert "Pending Dues (pending),1,6500.00" in csv_text
    assert "Total Billed (paid + pending),2,15000.00" in csv_text

    # Dashboard HTML and static assets serve cleanly
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert "PG / Hostel Management" in home_resp.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
