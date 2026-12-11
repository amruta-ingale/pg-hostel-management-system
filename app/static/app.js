(() => {
  const TOKEN_KEY = "pg_hostel_token";

  const state = {
    token: localStorage.getItem(TOKEN_KEY) || "",
    user: null,
    rooms: [],
    users: [],
    allocations: [],
    records: [],
  };

  const els = {
    navbar: document.getElementById("app-navbar"),
    navUserBadge: document.getElementById("nav-user-badge"),
    refreshBtn: document.getElementById("refresh-btn"),
    logoutBtn: document.getElementById("logout-btn"),
    authView: document.getElementById("auth-view"),
    adminView: document.getElementById("admin-view"),
    tenantView: document.getElementById("tenant-view"),
    authAlert: document.getElementById("auth-alert"),
    loginForm: document.getElementById("login-form"),
    registerForm: document.getElementById("register-form"),
    reportMonth: document.getElementById("report-month"),
    exportCsvBtn: document.getElementById("export-csv-btn"),
    addRoomForm: document.getElementById("add-room-form"),
    editRoomForm: document.getElementById("edit-room-form"),
    addAllocationForm: document.getElementById("add-allocation-form"),
    adminAllocFilter: document.getElementById("admin-alloc-filter"),
    adminRecordTypeFilter: document.getElementById("admin-record-type-filter"),
    adminRecordStatusFilter: document.getElementById("admin-record-status-filter"),
    tenantRentForm: document.getElementById("tenant-rent-form"),
    tenantComplaintBtn: document.getElementById("tenant-complaint-btn"),
    tenantRecordFilter: document.getElementById("tenant-record-filter"),
  };

  const toastEl = document.getElementById("app-toast");
  const toastBodyEl = document.getElementById("app-toast-body");
  const toast = new bootstrap.Toast(toastEl, { delay: 3200 });
  const editRoomModal = new bootstrap.Modal(document.getElementById("editRoomModal"));

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showToast(message, variant = "success") {
    toastEl.className = `toast align-items-center text-bg-${variant} border-0`;
    toastBodyEl.textContent = message;
    toast.show();
  }

  function showAuthError(message) {
    els.authAlert.textContent = message;
    els.authAlert.classList.remove("d-none");
  }

  function clearAuthError() {
    els.authAlert.textContent = "";
    els.authAlert.classList.add("d-none");
  }

  async function apiFetch(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (state.token) {
      headers.Authorization = `Bearer ${state.token}`;
    }
    if (options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    const res = await fetch(path, { ...options, headers });
    if (res.status === 204) {
      return null;
    }

    const contentType = res.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await res.json()
      : await res.text();

    if (!res.ok) {
      let msg = "Request failed.";
      if (payload && typeof payload === "object") {
        if (Array.isArray(payload.detail)) {
          msg = payload.detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
        } else if (payload.detail) {
          msg = payload.detail;
        }
      } else if (typeof payload === "string" && payload) {
        msg = payload;
      }
      if (res.status === 401 && state.token && path !== "/auth/login") {
        logout();
      }
      throw new Error(msg);
    }
    return payload;
  }

  function setToken(token) {
    state.token = token;
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  }

  function logout() {
    setToken("");
    state.user = null;
    state.rooms = [];
    state.users = [];
    state.allocations = [];
    state.records = [];
    renderView();
  }

  function statusBadge(status) {
    const colors = {
      active: "success",
      vacated: "secondary",
      paid: "success",
      pending: "warning",
      open: "danger",
      in_progress: "info",
      resolved: "success",
    };
    const color = colors[status] || "secondary";
    return `<span class="badge text-bg-${color}">${escapeHtml(status)}</span>`;
  }

  function formatDateTime(iso) {
    if (!iso) return "-";
    const dt = new Date(iso);
    return Number.isNaN(dt.getTime()) ? escapeHtml(iso) : dt.toLocaleString();
  }

  function formatCurrency(amount) {
    if (amount === null || amount === undefined) return "—";
    return `₹${Number(amount).toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }

  function renderView() {
    if (!state.user) {
      els.navbar.classList.add("d-none");
      els.adminView.classList.add("d-none");
      els.tenantView.classList.add("d-none");
      els.authView.classList.remove("d-none");
      return;
    }

    els.authView.classList.add("d-none");
    els.navbar.classList.remove("d-none");
    els.navUserBadge.textContent = `${state.user.name} (${state.user.role.toUpperCase()})`;

    if (state.user.role === "admin") {
      els.tenantView.classList.add("d-none");
      els.adminView.classList.remove("d-none");
    } else {
      els.adminView.classList.add("d-none");
      els.tenantView.classList.remove("d-none");
    }
  }

  async function loadDashboardData() {
    if (!state.user) return;
    if (state.user.role === "admin") {
      const [rooms, users, allocations, records] = await Promise.all([
        apiFetch("/rooms"),
        apiFetch("/auth/users"),
        apiFetch("/allocations"),
        apiFetch("/payments-complaints"),
      ]);
      state.rooms = rooms;
      state.users = users;
      state.allocations = allocations;
      state.records = records;
      renderAdminDashboard();
    } else {
      const [rooms, allocations, records] = await Promise.all([
        apiFetch("/rooms"),
        apiFetch("/allocations"),
        apiFetch("/payments-complaints"),
      ]);
      state.rooms = rooms;
      state.allocations = allocations;
      state.records = records;
      renderTenantDashboard();
    }
  }

  function renderAdminDashboard() {
    const totalRooms = state.rooms.length;
    const totalCapacity = state.rooms.reduce((acc, r) => acc + r.capacity, 0);
    const totalOccupied = state.rooms.reduce((acc, r) => acc + r.occupied_count, 0);
    const activeAllocCount = state.allocations.filter((a) => a.status === "active").length;
    const pendingRentCount = state.records.filter(
      (r) => r.type === "rent" && r.status === "pending"
    ).length;
    const openComplaintsCount = state.records.filter(
      (r) => r.type === "complaint" && r.status !== "resolved"
    ).length;

    document.getElementById("kpi-rooms").textContent = String(totalRooms);
    document.getElementById("kpi-occupancy").textContent = `${totalOccupied} / ${totalCapacity}`;
    document.getElementById("kpi-allocations").textContent = String(activeAllocCount);
    document.getElementById("kpi-pending").textContent = `${pendingRentCount} / ${openComplaintsCount}`;

    renderAdminRooms();
    renderAdminAllocationForm();
    renderAdminAllocations();
    renderAdminRecords();
  }

  function renderAdminRooms() {
    const tbody = document.getElementById("admin-rooms-tbody");
    if (state.rooms.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-4">No rooms found.</td></tr>`;
      return;
    }

    tbody.innerHTML = state.rooms
      .map((room) => {
        const pct = room.capacity > 0 ? Math.round((room.occupied_count / room.capacity) * 100) : 0;
        const barColor = pct >= 100 ? "bg-danger" : pct > 0 ? "bg-success" : "bg-secondary";
        return `
          <tr>
            <td class="fw-semibold">Room ${escapeHtml(room.room_number)}</td>
            <td style="min-width: 150px;">
              <div class="d-flex justify-content-between small mb-1">
                <span>${room.occupied_count} / ${room.capacity} occupied</span>
                <span>${pct}%</span>
              </div>
              <div class="progress">
                <div class="progress-bar ${barColor}" style="width: ${pct}%"></div>
              </div>
            </td>
            <td>${formatCurrency(room.monthly_rent)}</td>
            <td class="text-end text-nowrap">
              <button class="btn btn-outline-primary btn-sm me-1" data-action="edit-room" data-id="${room.id}">
                <i class="bi bi-pencil"></i>
              </button>
              <button class="btn btn-outline-danger btn-sm" data-action="delete-room" data-id="${room.id}">
                <i class="bi bi-trash"></i>
              </button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  function renderAdminAllocationForm() {
    const userSelect = document.getElementById("alloc-user-select");
    const roomSelect = document.getElementById("alloc-room-select");
    const activeUserIds = new Set(
      state.allocations.filter((a) => a.status === "active").map((a) => a.user_id)
    );
    const availableTenants = state.users.filter(
      (u) => u.role === "tenant" && !activeUserIds.has(u.id)
    );
    const availableRooms = state.rooms.filter((r) => r.occupied_count < r.capacity);

    userSelect.innerHTML =
      availableTenants.length > 0
        ? availableTenants
            .map(
              (u) =>
                `<option value="${u.id}">${escapeHtml(u.name)} (${escapeHtml(u.email)})</option>`
            )
            .join("")
        : `<option value="">No unallocated tenants available</option>`;

    roomSelect.innerHTML =
      availableRooms.length > 0
        ? availableRooms
            .map(
              (r) =>
                `<option value="${r.id}">Room ${escapeHtml(r.room_number)} (${r.occupied_count}/${r.capacity} beds · ${formatCurrency(r.monthly_rent)})</option>`
            )
            .join("")
        : `<option value="">No rooms with vacant beds</option>`;
  }

  function renderAdminAllocations() {
    const tbody = document.getElementById("admin-allocations-tbody");
    const usersById = Object.fromEntries(state.users.map((u) => [u.id, u]));
    const roomsById = Object.fromEntries(state.rooms.map((r) => [r.id, r]));
    const filter = els.adminAllocFilter.value;
    const rows = filter
      ? state.allocations.filter((a) => a.status === filter)
      : state.allocations;

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">No allocations found.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map((a) => {
        const user = usersById[a.user_id];
        const room = roomsById[a.room_id];
        const vacateBtn =
          a.status === "active"
            ? `<button class="btn btn-outline-warning btn-sm fw-medium" data-action="vacate-alloc" data-id="${a.id}">Vacate</button>`
            : `<span class="text-muted small">—</span>`;
        return `
          <tr>
            <td>#${a.id}</td>
            <td>
              <div class="fw-medium">${escapeHtml(user ? user.name : `User #${a.user_id}`)}</div>
              <div class="small text-muted">${escapeHtml(user ? user.email : "")}</div>
            </td>
            <td>Room ${escapeHtml(room ? room.room_number : `#${a.room_id}`)}</td>
            <td>${escapeHtml(a.join_date)}</td>
            <td>${statusBadge(a.status)}</td>
            <td class="text-end">${vacateBtn}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderAdminRecords() {
    const tbody = document.getElementById("admin-records-tbody");
    const usersById = Object.fromEntries(state.users.map((u) => [u.id, u]));
    const typeFilter = els.adminRecordTypeFilter.value;
    const statusFilter = els.adminRecordStatusFilter.value;

    const rows = state.records.filter((rec) => {
      if (typeFilter && rec.type !== typeFilter) return false;
      if (statusFilter && rec.status !== statusFilter) return false;
      return true;
    });

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-4">No records match the selected filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map((rec) => {
        const user = usersById[rec.user_id];
        let actions = `<span class="text-muted small">Completed</span>`;
        if (rec.type === "rent" && rec.status === "pending") {
          actions = `<button class="btn btn-outline-success btn-sm fw-medium" data-action="update-record" data-id="${rec.id}" data-status="paid">Mark Paid</button>`;
        } else if (rec.type === "complaint" && rec.status === "open") {
          actions = `
            <button class="btn btn-outline-info btn-sm me-1" data-action="update-record" data-id="${rec.id}" data-status="in_progress">In Progress</button>
            <button class="btn btn-outline-success btn-sm" data-action="update-record" data-id="${rec.id}" data-status="resolved">Resolve</button>
          `;
        } else if (rec.type === "complaint" && rec.status === "in_progress") {
          actions = `<button class="btn btn-outline-success btn-sm" data-action="update-record" data-id="${rec.id}" data-status="resolved">Resolve</button>`;
        }

        const typeBadge =
          rec.type === "rent"
            ? `<span class="badge text-bg-primary">rent</span>`
            : `<span class="badge text-bg-dark">complaint</span>`;

        return `
          <tr>
            <td>#${rec.id}</td>
            <td>
              <div class="fw-medium">${escapeHtml(user ? user.name : `User #${rec.user_id}`)}</div>
              <div class="small text-muted">${escapeHtml(user ? user.email : "")}</div>
            </td>
            <td>${typeBadge}</td>
            <td>${formatCurrency(rec.amount)}</td>
            <td>${statusBadge(rec.status)}</td>
            <td class="small text-muted">${formatDateTime(rec.created_at)}</td>
            <td class="text-end text-nowrap">${actions}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderTenantDashboard() {
    const roomContainer = document.getElementById("tenant-room-details");
    const activeAlloc = state.allocations.find((a) => a.status === "active");
    const roomsById = Object.fromEntries(state.rooms.map((r) => [r.id, r]));

    if (activeAlloc) {
      const room = roomsById[activeAlloc.room_id];
      const rentInput = document.getElementById("tenant-rent-amount");
      if (room && !rentInput.value) {
        rentInput.value = room.monthly_rent;
      }
      roomContainer.innerHTML = room
        ? `
          <div class="d-flex justify-content-between align-items-center mb-3">
            <span class="fs-4 fw-bold text-primary">Room ${escapeHtml(room.room_number)}</span>
            ${statusBadge(activeAlloc.status)}
          </div>
          <ul class="list-group list-group-flush small">
            <li class="list-group-item px-0 d-flex justify-content-between">
              <span class="text-muted">Monthly Rent</span>
              <span class="fw-semibold">${formatCurrency(room.monthly_rent)}</span>
            </li>
            <li class="list-group-item px-0 d-flex justify-content-between">
              <span class="text-muted">Occupancy</span>
              <span class="fw-semibold">${room.occupied_count} / ${room.capacity} beds</span>
            </li>
            <li class="list-group-item px-0 d-flex justify-content-between">
              <span class="text-muted">Join Date</span>
              <span class="fw-semibold">${escapeHtml(activeAlloc.join_date)}</span>
            </li>
          </ul>
        `
        : `<p class="text-muted mb-0">Allocated to Room #${activeAlloc.room_id}</p>`;
    } else {
      roomContainer.innerHTML = `
        <div class="alert alert-info mb-0 small">
          <i class="bi bi-info-circle me-1"></i>You do not have an active room allocation yet. Please contact the hostel admin.
        </div>
      `;
    }

    const tbody = document.getElementById("tenant-records-tbody");
    const filter = els.tenantRecordFilter.value;
    const rows = filter
      ? state.records.filter((r) => r.type === filter)
      : state.records;

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No payments or complaints recorded yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map((rec) => {
        const typeBadge =
          rec.type === "rent"
            ? `<span class="badge text-bg-primary">rent</span>`
            : `<span class="badge text-bg-dark">complaint</span>`;
        return `
          <tr>
            <td>#${rec.id}</td>
            <td>${typeBadge}</td>
            <td>${formatCurrency(rec.amount)}</td>
            <td>${statusBadge(rec.status)}</td>
            <td class="small text-muted">${formatDateTime(rec.created_at)}</td>
          </tr>
        `;
      })
      .join("");
  }

  // --- Event Listeners ---
  els.loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAuthError();
    try {
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      const data = await apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(data.access_token);
      state.user = data.user;
      renderView();
      await loadDashboardData();
      showToast(`Welcome back, ${data.user.name}!`);
    } catch (err) {
      showAuthError(err.message);
    }
  });

  els.registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAuthError();
    try {
      const name = document.getElementById("reg-name").value.trim();
      const email = document.getElementById("reg-email").value.trim();
      const password = document.getElementById("reg-password").value;
      await apiFetch("/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password }),
      });
      const loginData = await apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(loginData.access_token);
      state.user = loginData.user;
      els.registerForm.reset();
      renderView();
      await loadDashboardData();
      showToast("Account created and signed in!");
    } catch (err) {
      showAuthError(err.message);
    }
  });

  els.logoutBtn.addEventListener("click", () => {
    logout();
    showToast("Signed out.", "secondary");
  });

  els.refreshBtn.addEventListener("click", async () => {
    try {
      await loadDashboardData();
      showToast("Dashboard refreshed.", "info");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.exportCsvBtn.addEventListener("click", async () => {
    try {
      const month = els.reportMonth.value;
      const query = month ? `?month=${encodeURIComponent(month)}` : "";
      const res = await fetch(`/reports/monthly-csv${query}`, {
        headers: { Authorization: `Bearer ${state.token}` },
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "CSV export failed.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `monthly_revenue_pending_dues_${month || "current"}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast("Monthly CSV report downloaded!");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.addRoomForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const room_number = document.getElementById("new-room-number").value.trim();
      const capacity = Number(document.getElementById("new-room-capacity").value);
      const monthly_rent = Number(document.getElementById("new-room-rent").value);
      await apiFetch("/rooms", {
        method: "POST",
        body: JSON.stringify({ room_number, capacity, monthly_rent }),
      });
      els.addRoomForm.reset();
      await loadDashboardData();
      showToast(`Room ${room_number} created.`);
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.editRoomForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const id = document.getElementById("edit-room-id").value;
      const room_number = document.getElementById("edit-room-number").value.trim();
      const capacity = Number(document.getElementById("edit-room-capacity").value);
      const monthly_rent = Number(document.getElementById("edit-room-rent").value);
      await apiFetch(`/rooms/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ room_number, capacity, monthly_rent }),
      });
      editRoomModal.hide();
      await loadDashboardData();
      showToast(`Room ${room_number} updated.`);
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.addAllocationForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const user_id = Number(document.getElementById("alloc-user-select").value);
      const room_id = Number(document.getElementById("alloc-room-select").value);
      const join_date = document.getElementById("alloc-join-date").value || null;
      if (!user_id || !room_id) {
        throw new Error("Please select both an available tenant and room.");
      }
      await apiFetch("/allocations", {
        method: "POST",
        body: JSON.stringify({ user_id, room_id, join_date }),
      });
      els.addAllocationForm.reset();
      await loadDashboardData();
      showToast("Tenant allocated to room.");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  document.getElementById("admin-view").addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = btn.dataset.id;

    try {
      if (action === "edit-room") {
        const room = state.rooms.find((r) => String(r.id) === String(id));
        if (!room) return;
        document.getElementById("edit-room-id").value = room.id;
        document.getElementById("edit-room-number").value = room.room_number;
        document.getElementById("edit-room-capacity").value = room.capacity;
        document.getElementById("edit-room-rent").value = room.monthly_rent;
        editRoomModal.show();
      } else if (action === "delete-room") {
        await apiFetch(`/rooms/${id}`, { method: "DELETE" });
        await loadDashboardData();
        showToast("Room deleted.");
      } else if (action === "vacate-alloc") {
        await apiFetch(`/allocations/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "vacated" }),
        });
        await loadDashboardData();
        showToast("Allocation vacated.");
      } else if (action === "update-record") {
        const status = btn.dataset.status;
        await apiFetch(`/payments-complaints/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status }),
        });
        await loadDashboardData();
        showToast(`Record #${id} marked as ${status}.`);
      }
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.adminAllocFilter.addEventListener("change", renderAdminAllocations);
  els.adminRecordTypeFilter.addEventListener("change", renderAdminRecords);
  els.adminRecordStatusFilter.addEventListener("change", renderAdminRecords);
  els.tenantRecordFilter.addEventListener("change", renderTenantDashboard);

  els.tenantRentForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const amount = Number(document.getElementById("tenant-rent-amount").value);
      await apiFetch("/payments-complaints", {
        method: "POST",
        body: JSON.stringify({ type: "rent", amount }),
      });
      await loadDashboardData();
      showToast("Rent payment submitted (pending admin verification).");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  els.tenantComplaintBtn.addEventListener("click", async () => {
    try {
      await apiFetch("/payments-complaints", {
        method: "POST",
        body: JSON.stringify({ type: "complaint" }),
      });
      await loadDashboardData();
      showToast("Complaint submitted! Admin will review it shortly.");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });

  async function bootstrapApp() {
    const now = new Date();
    els.reportMonth.value = `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, "0")}`;

    if (state.token) {
      try {
        state.user = await apiFetch("/auth/me");
        renderView();
        await loadDashboardData();
        return;
      } catch (_err) {
        setToken("");
        state.user = null;
      }
    }
    renderView();
  }

  bootstrapApp();
})();
