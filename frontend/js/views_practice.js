/**
 * Practice Management Views: Clients, Court Calendar, Document Management, Tasks & Reminders
 */
window.NyayViewsPractice = (() => {
  const { esc, renderMarkdownLite, statusBadge, toast, openModal, closeModal, renderPreviewModal } = window.NyayUI;

  // ==================== CLIENTS ====================
  async function renderClients(el, navigate) {
    el.innerHTML = `<div class="card">Loading clients...</div>`;
    let selectedClientId = null;

    async function load(q = "") {
      const clients = await NyayAPI.get(`/api/clients?search=${encodeURIComponent(q)}`);
      el.innerHTML = `
        <div class="grid grid-2" style="grid-template-columns:1.1fr 1fr;">
          <div class="card">
            <div class="card-header">
              <div>
                <h2 style="margin:0;">Clients Directory</h2>
                <div style="font-size:12px;color:#52627a;">Sensitive IDs &amp; notes encrypted at rest (Fernet AES)</div>
              </div>
              <button class="btn btn-gold btn-sm" id="new-client-btn">+ Add Client</button>
            </div>
            <div style="display:flex;gap:8px;margin-bottom:12px;">
              <input class="input" id="client-search-in" value="${esc(q)}" placeholder="Search client name, phone, or email..." />
              <button class="btn btn-primary btn-sm" id="client-search-btn">Search</button>
            </div>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Client</th><th>Cases</th><th>Fee Status</th><th>Action</th></tr></thead>
                <tbody>
                  ${clients
                    .map(
                      (cl) => `
                    <tr>
                      <td><strong>${esc(cl.full_name)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(cl.mobile)} • ID: ${esc(cl.id_number || "—")}</span></td>
                      <td><span class="badge badge-navy">${cl.case_count}</span></td>
                      <td>
                        <div style="font-size:12px;">Paid: ₹${cl.fee_paid.toLocaleString("en-IN")}</div>
                        <div style="font-size:12px;color:${cl.outstanding_fee > 0 ? "#b91c1c" : "#0f766e"};">Due: ₹${cl.outstanding_fee.toLocaleString("en-IN")}</div>
                      </td>
                      <td><button class="btn btn-outline btn-sm" data-open-client="${cl.id}">View</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" id="client-detail-pane">
            <div style="color:#52627a;padding:30px;text-align:center;">Select a client to inspect encrypted details, associated cases, meetings, and fee balance.</div>
          </div>
        </div>`;

      document.getElementById("client-search-btn").onclick = () => load(document.getElementById("client-search-in").value);
      document.getElementById("new-client-btn").onclick = () => openClientModal(null, () => load());
      el.querySelectorAll("[data-open-client]").forEach((b) => {
        b.onclick = () => openClientDetail(b.dataset.openClient);
      });
      if (selectedClientId) openClientDetail(selectedClientId);
    }

    async function openClientDetail(id) {
      selectedClientId = id;
      const pane = document.getElementById("client-detail-pane");
      if (!pane) return;
      const data = await NyayAPI.get(`/api/clients/${id}`);
      const cl = data.client;
      pane.innerHTML = `
        <div class="card-header">
          <h3 style="margin:0;">${esc(cl.full_name)}</h3>
          <button class="btn btn-outline btn-sm" id="edit-cl-btn">✎ Edit Client</button>
        </div>
        <div style="font-size:13px;display:grid;gap:6px;">
          <div><strong>Mobile:</strong> ${esc(cl.mobile)} | <strong>Email:</strong> ${esc(cl.email || "—")}</div>
          <div><strong>Address:</strong> ${esc(cl.address || "—")}</div>
          <div><strong>ID (${esc(cl.id_type || "ID")}):</strong> <code>${esc(cl.id_number || "Not provided")}</code> <span class="badge badge-success">Encrypted</span></div>
          <div><strong>Fee Summary:</strong> Agreed ₹${cl.total_fee_agreed.toLocaleString("en-IN")} | Paid ₹${cl.fee_paid.toLocaleString("en-IN")} | <strong style="color:#b91c1c;">Outstanding ₹${cl.outstanding_fee.toLocaleString("en-IN")}</strong></div>
          <div><strong>Payment Notes:</strong> ${esc(cl.payment_notes || "—")}</div>
          <div><strong>Confidential Notes:</strong> ${esc(cl.notes || "—")}</div>
        </div>
        <h4 style="margin-top:14px;">Associated Cases (${data.cases.length})</h4>
        ${data.cases.map((c) => `<div style="padding:6px 0;border-bottom:1px solid #edf1f7;cursor:pointer;" data-jump-case="${c.id}"><strong>${esc(c.case_number)}</strong> — ${esc(c.case_title)} ${statusBadge(c.case_status)}</div>`).join("") || "<div style='color:#52627a;'>No cases linked yet.</div>"}
        <h4 style="margin-top:14px;">Meeting History</h4>
        <form id="add-meeting-form" style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
          <input class="input" type="date" name="meeting_date" required style="width:140px;" />
          <input class="input" name="summary" placeholder="Meeting summary..." required style="flex:1;" />
          <button class="btn btn-primary btn-sm" type="submit">+ Log</button>
        </form>
        ${data.meetings.map((m) => `<div style="padding:6px 0;font-size:12.5px;border-bottom:1px solid #edf1f7;"><strong>${esc(m.meeting_date)}:</strong> ${esc(m.summary)}</div>`).join("")}`;

      document.getElementById("edit-cl-btn").onclick = () => openClientModal(cl, () => load());
      pane.querySelectorAll("[data-jump-case]").forEach((x) => {
        x.onclick = () => navigate("case-detail", { caseId: x.dataset.jumpCase });
      });
      document.getElementById("add-meeting-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        await NyayAPI.post(`/api/clients/${cl.id}/meetings`, Object.fromEntries(fd.entries()));
        toast("Meeting logged.");
        openClientDetail(cl.id);
      };
    }

    function openClientModal(existing, onDone) {
      openModal(
        existing ? "Edit Client" : "Add New Client",
        `<form id="client-modal-form" class="form-grid">
          <div class="form-group"><label>Full Name *</label><input class="input" name="full_name" value="${esc(existing?.full_name || "")}" required /></div>
          <div class="form-group"><label>Mobile *</label><input class="input" name="mobile" value="${esc(existing?.mobile || "")}" required /></div>
          <div class="form-group"><label>Email</label><input class="input" type="email" name="email" value="${esc(existing?.email || "")}" /></div>
          <div class="form-group"><label>ID Type (PAN/Aadhaar/Passport)</label><input class="input" name="id_type" value="${esc(existing?.id_type || "PAN")}" /></div>
          <div class="form-group"><label>ID Number (Encrypted at Rest)</label><input class="input" name="id_number" value="${esc(existing?.id_number || "")}" /></div>
          <div class="form-group"><label>Address</label><input class="input" name="address" value="${esc(existing?.address || "")}" /></div>
          <div class="form-group"><label>Total Fee Agreed (₹)</label><input class="input" type="number" step="0.01" name="total_fee_agreed" value="${existing?.total_fee_agreed ?? 0}" /></div>
          <div class="form-group"><label>Fee Paid (₹)</label><input class="input" type="number" step="0.01" name="fee_paid" value="${existing?.fee_paid ?? 0}" /></div>
          <div class="form-group full"><label>Payment Notes</label><input class="input" name="payment_notes" value="${esc(existing?.payment_notes || "")}" /></div>
          <div class="form-group full"><label>Confidential Notes (Encrypted)</label><textarea name="notes" rows="3">${esc(existing?.notes || "")}</textarea></div>
          <div class="form-group full"><button class="btn btn-primary" type="submit">Save Client</button></div>
        </form>`
      );
      document.getElementById("client-modal-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const payload = Object.fromEntries(fd.entries());
        payload.total_fee_agreed = parseFloat(payload.total_fee_agreed || "0");
        payload.fee_paid = parseFloat(payload.fee_paid || "0");
        if (existing) await NyayAPI.put(`/api/clients/${existing.id}`, payload);
        else await NyayAPI.post("/api/clients", payload);
        closeModal();
        toast("Client saved securely.");
        onDone();
      };
    }

    await load();
  }

  // ==================== COURT CALENDAR ====================
  async function renderCalendar(el, navigate) {
    let viewMode = "month"; // month | week | day
    const now = new Date();
    let curYear = now.getFullYear();
    let curMonth = now.getMonth(); // 0-indexed

    async function load() {
      const [events, cases] = await Promise.all([NyayAPI.get("/api/calendar/events"), NyayAPI.get("/api/cases")]);
      const monthNames = ["January","February","March","April","May","June","July","August","September","October","November","December"];
      const todayIso = new Date().toISOString().slice(0, 10);

      let calendarHtml = "";
      if (viewMode === "month") {
        const firstDay = new Date(curYear, curMonth, 1).getDay();
        const daysInMonth = new Date(curYear, curMonth + 1, 0).getDate();
        const cells = [];
        for (let i = 0; i < firstDay; i++) cells.push(`<div class="cal-cell empty"></div>`);
        for (let d = 1; d <= daysInMonth; d++) {
          const iso = `${curYear}-${String(curMonth + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
          const dayEvs = events.filter((ev) => ev.hearing_date === iso);
          cells.push(`
            <div class="cal-cell ${iso === todayIso ? "today" : ""}">
              <div style="font-weight:700;color:#0b1528;">${d}</div>
              ${dayEvs.map((ev) => `<div class="cal-ev" title="${esc(ev.title)}" data-ev-case="${ev.case_id || ""}">${esc(ev.case_number || ev.title)}</div>`).join("")}
            </div>`);
        }
        calendarHtml = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <button class="btn btn-outline btn-sm" id="cal-prev">◀ Prev</button>
            <strong>${monthNames[curMonth]} ${curYear}</strong>
            <button class="btn btn-outline btn-sm" id="cal-next">Next ▶</button>
          </div>
          <div class="cal-grid">
            ${["Sun","Mon","Tue","Wed","Thu","Fri","Sat"].map((w) => `<div class="cal-day-head">${w}</div>`).join("")}
            ${cells.join("")}
          </div>`;
      } else {
        const filtered = viewMode === "day"
          ? events.filter((ev) => ev.hearing_date === todayIso)
          : events.filter((ev) => {
              const diff = (new Date(ev.hearing_date) - new Date(todayIso)) / 86400000;
              return diff >= -1 && diff <= 7;
            });
        calendarHtml = `
          <table>
            <thead><tr><th>Date &amp; Time</th><th>Event</th><th>Court / Location</th><th>Google Calendar</th></tr></thead>
            <tbody>
              ${filtered.map((ev) => `
                <tr>
                  <td><strong>${esc(ev.hearing_date)}</strong><br/><span style="font-size:11.5px;">${esc(ev.hearing_time || "")}</span></td>
                  <td><span class="badge badge-navy">${esc(ev.event_type)}</span> <strong>${esc(ev.title)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(ev.purpose || "")}</span></td>
                  <td>${esc(ev.court_room || "—")}</td>
                  <td><a class="btn btn-outline btn-sm" href="${esc(ev.google_calendar_url)}" target="_blank" rel="noopener">+ Google Cal</a></td>
                </tr>`).join("") || `<tr><td colspan="4" style="text-align:center;color:#52627a;">No events in this ${viewMode} view.</td></tr>`}
            </tbody>
          </table>`;
      }

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header">
            <div>
              <h2 style="margin:0;">Court Calendar &amp; Schedule</h2>
              <div style="font-size:12px;color:#52627a;">Automated 7, 3, 1 &amp; 0-day reminders • ICS &amp; Google Calendar sync</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <div class="tabs" style="margin:0;border:none;">
                <button class="tab-btn ${viewMode === "month" ? "active" : ""}" data-cal-view="month">Monthly</button>
                <button class="tab-btn ${viewMode === "week" ? "active" : ""}" data-cal-view="week">Weekly</button>
                <button class="tab-btn ${viewMode === "day" ? "active" : ""}" data-cal-view="day">Daily</button>
              </div>
              <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl("/api/calendar/export.ics")}">📅 Export .ICS</a>
              <button class="btn btn-gold btn-sm" id="cal-add-btn">+ Add Hearing / Event</button>
            </div>
          </div>
          ${calendarHtml}
        </div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">All Upcoming Hearings &amp; Deadlines</h3></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>Case / Event</th><th>Type</th><th>Court Room</th><th>Sync</th></tr></thead>
              <tbody>
                ${events.map((ev) => `
                  <tr>
                    <td><strong>${esc(ev.hearing_date)}</strong> ${ev.hearing_time ? "• " + esc(ev.hearing_time) : ""}</td>
                    <td><strong>${esc(ev.title)}</strong>${ev.case_number ? ` <span class="badge badge-gold">${esc(ev.case_number)}</span>` : ""}</td>
                    <td>${esc(ev.event_type)}</td>
                    <td>${esc(ev.court_room || "—")}</td>
                    <td><a href="${esc(ev.google_calendar_url)}" target="_blank" rel="noopener">Add to Google Cal ↗</a></td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>`;

      el.querySelectorAll("[data-cal-view]").forEach((b) => {
        b.onclick = () => { viewMode = b.dataset.calView; load(); };
      });
      if (document.getElementById("cal-prev")) {
        document.getElementById("cal-prev").onclick = () => { curMonth--; if (curMonth < 0) { curMonth = 11; curYear--; } load(); };
        document.getElementById("cal-next").onclick = () => { curMonth++; if (curMonth > 11) { curMonth = 0; curYear++; } load(); };
      }
      el.querySelectorAll("[data-ev-case]").forEach((node) => {
        if (node.dataset.evCase) node.onclick = () => navigate("case-detail", { caseId: node.dataset.evCase });
      });
      document.getElementById("cal-add-btn").onclick = () => {
        openModal(
          "Add Court Hearing / Deadline / Meeting",
          `<form id="cal-ev-form" class="form-grid">
            <div class="form-group"><label>Event Type</label>
              <select name="event_type"><option value="court_hearing">Court Hearing</option><option value="filing_deadline">Filing Deadline</option><option value="client_meeting">Client Meeting</option><option value="personal_task">Personal Task</option></select>
            </div>
            <div class="form-group"><label>Link Case (Optional)</label>
              <select name="case_id"><option value="">-- General / No Case --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
            </div>
            <div class="form-group full"><label>Title *</label><input class="input" name="title" required /></div>
            <div class="form-group"><label>Date *</label><input class="input" type="date" name="hearing_date" required /></div>
            <div class="form-group"><label>Time</label><input class="input" name="hearing_time" placeholder="10:30 AM" /></div>
            <div class="form-group full"><label>Court Room / Location</label><input class="input" name="court_room" /></div>
            <div class="form-group full"><label>Purpose / Notes</label><textarea name="purpose" rows="2"></textarea></div>
            <div class="form-group full"><button class="btn btn-primary" type="submit">Save Event</button></div>
          </form>`
        );
        document.getElementById("cal-ev-form").onsubmit = async (e) => {
          e.preventDefault();
          const payload = Object.fromEntries(new FormData(e.target).entries());
          if (!payload.case_id) payload.case_id = null;
          await NyayAPI.post("/api/calendar/events", payload);
          closeModal();
          toast("Calendar event saved.");
          load();
        };
      };
    }
    await load();
  }

  // ==================== DOCUMENT MANAGEMENT ====================
  async function renderDocuments(el) {
    const cases = await NyayAPI.get("/api/cases");
    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header"><h2 style="margin:0;">Upload Legal Document (OCR &amp; AI Summarization)</h2></div>
        <form id="doc-upload-form" class="form-grid">
          <div class="form-group"><label>Select Document (PDF, DOCX, TXT, Image) *</label><input class="input" type="file" name="file" required /></div>
          <div class="form-group"><label>Category</label>
            <select name="category">
              <option>FIR Document</option><option>Court Order</option><option>Notice</option>
              <option>Petition</option><option>Written Statement</option><option>Evidence</option>
              <option>Judgment</option><option>Other</option>
            </select>
          </div>
          <div class="form-group"><label>Associate with Case</label>
            <select name="case_id"><option value="">-- Unassigned --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
          </div>
          <div class="form-group"><label>Document Notes</label><input class="input" name="notes" placeholder="Index ref / chamber remarks" /></div>
          <div class="form-group full"><button class="btn btn-gold" type="submit">⬆ Upload, Extract Entities &amp; Summarize</button></div>
        </form>
      </div>
      <div class="card">
        <div class="card-header">
          <h3 style="margin:0;">Centralized Document Repository</h3>
          <div style="display:flex;gap:8px;">
            <input class="input" id="doc-search-q" placeholder="Search filename, OCR text, sections..." style="width:240px;" />
            <button class="btn btn-primary btn-sm" id="doc-search-btn">Search</button>
          </div>
        </div>
        <div class="table-wrap" id="docs-table-wrap">Loading...</div>
      </div>`;

    async function loadDocs() {
      const q = document.getElementById("doc-search-q").value;
      const docs = await NyayAPI.get(`/api/documents?search=${encodeURIComponent(q)}`);
      const wrap = document.getElementById("docs-table-wrap");
      if (!docs.length) {
        wrap.innerHTML = `<div style="padding:20px;text-align:center;color:#52627a;">No documents uploaded yet. Upload a PDF, DOCX, TXT, or Image above to test OCR &amp; AI extraction.</div>`;
        return;
      }
      wrap.innerHTML = `
        <table>
          <thead><tr><th>Document</th><th>Case</th><th>Category</th><th>AI Summary &amp; Extracted Entities</th><th>Actions</th></tr></thead>
          <tbody>
            ${docs.map((d) => `
              <tr>
                <td><strong>${esc(d.filename)}</strong><br/><span style="font-size:11.5px;color:#52627a;">${(d.file_size_bytes / 1024).toFixed(1)} KB</span></td>
                <td>${esc(d.case_number || "General")}</td>
                <td><span class="badge badge-navy">${esc(d.category)}</span></td>
                <td style="font-size:12px;max-width:380px;">${renderMarkdownLite(d.ai_summary || "")}</td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-primary btn-sm" data-prev-doc="${d.id}">Preview</button>
                    <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/documents/${d.id}/download`)}">Download</a>
                  </div>
                </td>
              </tr>`).join("")}
          </tbody>
        </table>`;
      wrap.querySelectorAll("[data-prev-doc]").forEach((b) => {
        b.onclick = () => {
          const found = docs.find((x) => x.id === b.dataset.prevDoc);
          if (found) renderPreviewModal(found);
        };
      });
    }

    document.getElementById("doc-upload-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await NyayAPI.post("/api/documents/upload", new FormData(e.target));
        e.target.reset();
        toast("Document uploaded & indexed.");
        await loadDocs();
      } catch (err) {
        toast(err.message, true);
      }
    };
    document.getElementById("doc-search-btn").onclick = loadDocs;
    await loadDocs();
  }

  // ==================== TASKS & REMINDERS ====================
  async function renderTasks(el) {
    const cases = await NyayAPI.get("/api/cases");
    async function load() {
      const tasks = await NyayAPI.get("/api/calendar/tasks");
      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header"><h2 style="margin:0;">Tasks &amp; Court Reminders (7 / 3 / 1 / 0-Day Engine)</h2></div>
          <form id="task-add-form" class="form-grid">
            <div class="form-group"><label>Task Title *</label><input class="input" name="title" placeholder="File Vakalatnama / Serve Notice" required /></div>
            <div class="form-group"><label>Due Date *</label><input class="input" type="date" name="due_date" required /></div>
            <div class="form-group"><label>Priority</label><select name="priority"><option>High</option><option selected>Medium</option><option>Low</option></select></div>
            <div class="form-group"><label>Linked Case</label>
              <select name="case_id"><option value="">-- General --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)}</option>`).join("")}</select>
            </div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">+ Add Task / Reminder</button></div>
          </form>
        </div>
        <div class="card">
          <table>
            <thead><tr><th>Status</th><th>Task / Reminder</th><th>Case</th><th>Due Date</th><th>Priority</th><th>Action</th></tr></thead>
            <tbody>
              ${tasks.map((t) => `
                <tr>
                  <td>${t.status === "Completed" ? '<span class="badge badge-success">Done</span>' : t.is_overdue ? '<span class="badge badge-danger">Overdue</span>' : '<span class="badge badge-warning">Pending</span>'}</td>
                  <td><strong>${esc(t.title)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(t.description || "")}</span></td>
                  <td>${esc(t.case_number || "—")}</td>
                  <td>${esc(t.due_date)}</td>
                  <td>${esc(t.priority)}</td>
                  <td><button class="btn btn-outline btn-sm" data-toggle-task="${t.id}">${t.status === "Completed" ? "Reopen" : "Mark Done"}</button></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;

      document.getElementById("task-add-form").onsubmit = async (e) => {
        e.preventDefault();
        const payload = Object.fromEntries(new FormData(e.target).entries());
        if (!payload.case_id) payload.case_id = null;
        await NyayAPI.post("/api/calendar/tasks", payload);
        toast("Task added.");
        load();
      };
      el.querySelectorAll("[data-toggle-task]").forEach((b) => {
        b.onclick = async () => {
          await NyayAPI.patch(`/api/calendar/tasks/${b.dataset.toggleTask}/toggle`, {});
          load();
        };
      });
    }
    await load();
  }

  return { renderClients, renderCalendar, renderDocuments, renderTasks };
})();
