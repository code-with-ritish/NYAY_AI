/**
 * Core Views: Authentication, Main Dashboard, My Cases, Add/Edit Case, and Detailed Case Profile
 */
window.NyayViewsCore = (() => {
  const { esc, renderMarkdownLite, logoSVG, statusBadge, toast, openModal, renderBarChart, renderDonutChart } = window.NyayUI;

  // ==================== 1. AUTHENTICATION SCREEN ====================
  function renderAuth(container, onSuccess) {
    let mode = "login"; // login | register | forgot
    function draw() {
      const t = window.NyayI18n.t;
      container.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-container">
            <div class="auth-hero">
              <div>
                <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:22px;">
                  <div style="display:flex;align-items:center;gap:12px;">
                    ${logoSVG(46)}
                    <div>
                      <div style="font-size:20px;font-weight:800;letter-spacing:0.02em;">NyayAI</div>
                      <div style="font-size:11px;color:#dfb93e;text-transform:uppercase;letter-spacing:0.1em;">${esc(t("brand_sub"))}</div>
                    </div>
                  </div>
                  <select id="auth-lang-sel" style="width:auto;background:#13223e;color:#fff;border-color:rgba(201,162,39,0.5);font-size:12px;">
                    ${window.NyayI18n.renderLangOptions()}
                  </select>
                </div>
                <h1 class="serif-title">${esc(t("auth_hero_title"))}</h1>
                <p style="font-size:13.5px;line-height:1.6;margin-top:12px;">
                  Centralize cases, CNR court retrieval, hearing reminders, BNS/BNSS/BSA &amp; IPC/CrPC/IEA research,
                  encrypted client records, and court-ready legal drafting in one isolated workspace.
                </p>
              </div>
              <div style="border-top:1px solid rgba(255,255,255,0.14);padding-top:16px;font-size:12px;color:#cbd5e1;">
                <strong style="color:#dfb93e;">Demo Credentials [SAMPLE DATA]:</strong><br/>
                Primary Chamber: <code>advocate@nyayai.in</code> / <code>NyayAI@2026</code><br/>
                Isolated Chamber 2: <code>advocate2@nyayai.in</code> / <code>NyayAI@2026</code>
                <div style="margin-top:8px;opacity:0.85;">
                  🔒 Workspace-isolated • Encrypted client IDs • DPDP Act 2023 aligned
                </div>
              </div>
            </div>
            <div class="auth-panel">
              <div class="tabs">
                <button class="tab-btn ${mode === "login" ? "active" : ""}" data-auth-tab="login">${esc(t("auth_login_tab"))}</button>
                <button class="tab-btn ${mode === "register" ? "active" : ""}" data-auth-tab="register">${esc(t("auth_register_tab"))}</button>
                <button class="tab-btn ${mode === "forgot" ? "active" : ""}" data-auth-tab="forgot">${esc(t("auth_forgot_tab"))}</button>
              </div>
              <div id="auth-form-body"></div>
            </div>
          </div>
        </div>`;

      document.getElementById("auth-lang-sel").onchange = (e) => {
        window.NyayI18n.setLang(e.target.value);
        draw();
      };

      container.querySelectorAll("[data-auth-tab]").forEach((btn) => {
        btn.onclick = () => {
          mode = btn.dataset.authTab;
          draw();
        };
      });

      const body = document.getElementById("auth-form-body");
      if (mode === "login") {
        body.innerHTML = `
          <form id="login-form" class="grid" style="gap:14px;">
            <div class="form-group">
              <label>Registered Email</label>
              <input class="input" type="email" name="email" value="advocate@nyayai.in" required />
            </div>
            <div class="form-group">
              <label>Password</label>
              <input class="input" type="password" name="password" value="NyayAI@2026" required />
            </div>
            <button class="btn btn-primary" type="submit">${esc(t("auth_signin_btn"))}</button>
            <button class="btn btn-outline btn-sm" type="button" id="demo-fill-2">Try Isolated Chamber 2 (advocate2@nyayai.in)</button>
          </form>`;
        document.getElementById("demo-fill-2").onclick = () => {
          body.querySelector('[name="email"]').value = "advocate2@nyayai.in";
          body.querySelector('[name="password"]').value = "NyayAI@2026";
        };
        document.getElementById("login-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await NyayAPI.post("/api/auth/login", {
              email: fd.get("email"),
              password: fd.get("password"),
            });
            NyayAPI.setSession(res.access_token, res.user);
            toast(`Welcome back, ${res.user.full_name}`);
            onSuccess(res.user);
          } catch (err) {
            toast(err.message, true);
          }
        };
      } else if (mode === "register") {
        body.innerHTML = `
          <form id="register-form" class="form-grid">
            <div class="form-group"><label>Full Name *</label><input class="input" name="full_name" placeholder="Adv. Priya Nair" required /></div>
            <div class="form-group"><label>Email *</label><input class="input" type="email" name="email" required /></div>
            <div class="form-group"><label>Mobile Number *</label><input class="input" name="mobile" placeholder="+91-98XXXXXXXX" required /></div>
            <div class="form-group"><label>Password (min 8 chars) *</label><input class="input" type="password" name="password" minlength="8" required /></div>
            <div class="form-group"><label>Profile Type</label>
              <select name="workspace_type"><option value="individual">Individual Advocate</option><option value="law_firm">Law Firm / Chamber</option></select>
            </div>
            <div class="form-group"><label>Role</label>
              <select name="role"><option value="advocate">Advocate</option><option value="admin">Firm Administrator</option><option value="associate">Associate</option><option value="clerk">Court Clerk</option></select>
            </div>
            <div class="form-group full"><label>Chamber / Law Firm Name *</label><input class="input" name="workspace_name" placeholder="Nair Legal Chambers" required /></div>
            <div class="form-group"><label>Bar Council Enrolment No.</label><input class="input" name="bar_enrolment_no" placeholder="D/1234/2018" /></div>
            <div class="form-group"><label>Primary Courts Practiced</label><input class="input" name="courts_practiced" placeholder="High Court of Delhi" /></div>
            <div class="form-group full">
              <label style="display:flex;align-items:flex-start;gap:8px;font-weight:500;">
                <input type="checkbox" name="dpdp_consent" checked required style="width:auto;margin-top:3px;" />
                <span>I consent to processing chamber &amp; client records strictly within my private workspace in accordance with the Digital Personal Data Protection Act, 2023 (no external AI model training).</span>
              </label>
            </div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">Create Private Workspace</button></div>
          </form>`;
        document.getElementById("register-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await NyayAPI.post("/api/auth/register", {
              full_name: fd.get("full_name"),
              email: fd.get("email"),
              mobile: fd.get("mobile"),
              password: fd.get("password"),
              workspace_type: fd.get("workspace_type"),
              role: fd.get("role"),
              workspace_name: fd.get("workspace_name"),
              bar_enrolment_no: fd.get("bar_enrolment_no"),
              courts_practiced: fd.get("courts_practiced"),
              dpdp_consent: !!fd.get("dpdp_consent"),
            });
            NyayAPI.setSession(res.access_token, res.user);
            if (res.dev_otp_preview) {
              toast(`Workspace created! Dev OTPs — Email: ${res.dev_otp_preview.email_otp}, Mobile: ${res.dev_otp_preview.mobile_otp}`);
            } else {
              toast("Workspace created successfully.");
            }
            onSuccess(res.user);
          } catch (err) {
            toast(err.message, true);
          }
        };
      } else {
        body.innerHTML = `
          <form id="forgot-form" class="grid" style="gap:12px;">
            <div class="form-group"><label>Account Email</label><input class="input" type="email" name="email" required /></div>
            <button class="btn btn-primary" type="submit">Send Password Reset OTP</button>
          </form>
          <div id="reset-box" style="margin-top:16px;display:none;">
            <form id="reset-form" class="grid" style="gap:10px;">
              <div class="form-group"><label>OTP Code</label><input class="input" name="otp_code" required /></div>
              <div class="form-group"><label>New Password</label><input class="input" type="password" name="new_password" minlength="8" required /></div>
              <button class="btn btn-gold" type="submit">Reset Password</button>
            </form>
          </div>`;
        let resetEmail = "";
        document.getElementById("forgot-form").onsubmit = async (e) => {
          e.preventDefault();
          resetEmail = new FormData(e.target).get("email");
          try {
            const res = await NyayAPI.post("/api/auth/forgot-password", { email: resetEmail });
            document.getElementById("reset-box").style.display = "block";
            toast(res.dev_otp_preview ? `Reset OTP (Dev Preview): ${res.dev_otp_preview}` : res.message);
          } catch (err) {
            toast(err.message, true);
          }
        };
        document.getElementById("reset-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await NyayAPI.post("/api/auth/reset-password", {
              email: resetEmail,
              otp_code: fd.get("otp_code"),
              new_password: fd.get("new_password"),
            });
            toast("Password reset complete. Please log in.");
            mode = "login";
            draw();
          } catch (err) {
            toast(err.message, true);
          }
        };
      }
    }
    draw();
  }

  // ==================== 2. MAIN DASHBOARD ====================
  async function renderDashboard(el, navigate) {
    el.innerHTML = `<div class="card">Loading chamber dashboard...</div>`;
    try {
      const data = await NyayAPI.get("/api/dashboard");
      const k = data.kpis;
      const t = window.NyayI18n.t;
      el.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <div>
            <h1 class="serif-title" style="margin:0;">${esc(t("dash_title"))}</h1>
            <div style="font-size:12.5px;color:#52627a;">${esc(t("dash_sub"))}</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-gold" id="dash-add-case">${esc(t("add_case_btn"))}</button>
            <button class="btn btn-primary" id="dash-ask-ai">⚖ ${esc(t("ask_ai_btn"))}</button>
          </div>
        </div>

        <div class="grid grid-4" style="margin-bottom:16px;">
          <div class="kpi-card"><div class="kpi-label">${esc(t("kpi_active"))}</div><div class="kpi-value">${k.active_cases}</div><div class="kpi-sub">Total matters: ${k.total_cases}</div></div>
          <div class="kpi-card gold"><div class="kpi-label">${esc(t("kpi_pending"))}</div><div class="kpi-value">${k.pending_cases}</div><div class="kpi-sub">Disposed: ${k.disposed_cases}</div></div>
          <div class="kpi-card success"><div class="kpi-label">${esc(t("kpi_clients"))}</div><div class="kpi-value">${k.total_clients}</div><div class="kpi-sub">Private workspace isolated</div></div>
          <div class="kpi-card danger"><div class="kpi-label">${esc(t("kpi_today"))}</div><div class="kpi-value">${k.todays_hearings}</div><div class="kpi-sub">Upcoming: ${k.upcoming_hearings} | Overdue tasks: ${k.overdue_tasks}</div></div>
        </div>

        <div class="grid grid-2" style="margin-bottom:16px;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Cases by Court</h3></div>
            ${renderBarChart(data.charts.cases_by_court, "#0B1528", "#1C3157")}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Cases by Case Status</h3></div>
            ${renderDonutChart(data.charts.cases_by_status)}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Monthly Case Activity</h3></div>
            ${renderBarChart(data.charts.monthly_activity, "#C9A227", "#0B1528")}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Upcoming Hearing Schedule</h3></div>
            ${renderBarChart(data.charts.upcoming_schedule, "#0F766E", "#C9A227")}
          </div>
        </div>

        <div class="grid grid-3">
          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Today's &amp; Upcoming Hearings</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-cal">Calendar</button>
            </div>
            ${
              [...data.todays_hearings_list, ...data.upcoming_hearings_list].slice(0, 6).length
                ? [...data.todays_hearings_list, ...data.upcoming_hearings_list]
                    .slice(0, 6)
                    .map(
                      (h) => `
                  <div style="padding:8px 0;border-bottom:1px solid #edf1f7;">
                    <div style="font-weight:600;color:#0b1528;">${esc(h.title)}</div>
                    <div style="font-size:12px;color:#52627a;">📅 ${esc(h.hearing_date)} ${h.hearing_time ? "• " + esc(h.hearing_time) : ""} • ${esc(h.court_room || "")}</div>
                  </div>`
                    )
                    .join("")
                : `<div style="color:#52627a;">No upcoming hearings scheduled.</div>`
            }
          </div>

          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Overdue Tasks &amp; Alerts</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-tasks">Tasks</button>
            </div>
            ${
              data.overdue_tasks_list.length
                ? data.overdue_tasks_list
                    .map(
                      (t) => `
                  <div style="padding:8px 0;border-bottom:1px solid #edf1f7;">
                    <span class="badge badge-danger">Overdue: ${esc(t.due_date)}</span>
                    <div style="font-weight:600;margin-top:3px;">${esc(t.title)}</div>
                  </div>`
                    )
                    .join("")
                : `<div class="notice-box info">All filing &amp; hearing tasks are on track.</div>`
            }
            <div style="margin-top:12px;">
              <strong style="font-size:12px;color:#52627a;">IMPORTANT NOTIFICATIONS (${k.unread_notifications} unread)</strong>
              ${data.notifications
                .slice(0, 3)
                .map(
                  (n) => `
                <div style="padding:6px 0;font-size:12.5px;border-bottom:1px solid #edf1f7;">
                  <strong>${esc(n.title)}</strong><br/>
                  <span style="color:#52627a;">${esc(n.message)}</span>
                </div>`
                )
                .join("")}
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Recently Updated Cases</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-cases">View All</button>
            </div>
            ${data.recently_updated_cases
              .map(
                (c) => `
              <div style="padding:8px 0;border-bottom:1px solid #edf1f7;cursor:pointer;" data-open-case="${c.id}">
                <div style="display:flex;justify-content:space-between;gap:6px;">
                  <strong style="color:#0b1528;">${esc(c.case_number)}</strong>
                  ${statusBadge(c.case_status)}
                </div>
                <div style="font-size:12.5px;margin-top:2px;">${esc(c.case_title)}</div>
                <div style="font-size:11.5px;color:#52627a;">${esc(c.court_name)}</div>
              </div>`
              )
              .join("")}
          </div>
        </div>`;

      document.getElementById("dash-add-case").onclick = () => navigate("add-case");
      document.getElementById("dash-ask-ai").onclick = () => navigate("ai-assistant");
      document.getElementById("dash-go-cal").onclick = () => navigate("calendar");
      document.getElementById("dash-go-tasks").onclick = () => navigate("tasks");
      document.getElementById("dash-go-cases").onclick = () => navigate("cases");
      el.querySelectorAll("[data-open-case]").forEach((node) => {
        node.onclick = () => navigate("case-detail", { caseId: node.dataset.openCase });
      });
    } catch (err) {
      el.innerHTML = `<div class="notice-box danger">${esc(err.message)}</div>`;
    }
  }

  // ==================== 3. MY CASES LIST ====================
  async function renderCasesList(el, navigate) {
    el.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">My Cases</h2>
            <div style="font-size:12px;color:#52627a;">Private workspace docket — strictly isolated to your chamber</div>
          </div>
          <button class="btn btn-gold" id="cases-new-btn">+ Add New Case</button>
        </div>
        <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap;">
          <input class="input" id="case-filter-q" placeholder="Filter by title, case no., CNR, court, or section..." style="flex:1;min-width:220px;" />
          <select id="case-filter-status" style="width:180px;">
            <option value="All">All Statuses</option>
            <option value="Active">Active</option>
            <option value="Pending">Pending</option>
            <option value="Hearing Scheduled">Hearing Scheduled</option>
            <option value="Reserved for Order">Reserved for Order</option>
            <option value="Disposed">Disposed</option>
          </select>
          <button class="btn btn-primary" id="case-filter-btn">Filter</button>
        </div>
        <div class="table-wrap" id="cases-table-wrap">Loading cases...</div>
      </div>`;

    document.getElementById("cases-new-btn").onclick = () => navigate("add-case");

    async function load() {
      const q = document.getElementById("case-filter-q").value;
      const st = document.getElementById("case-filter-status").value;
      const rows = await NyayAPI.get(`/api/cases?search=${encodeURIComponent(q)}&status_filter=${encodeURIComponent(st)}`);
      const wrap = document.getElementById("cases-table-wrap");
      if (!rows.length) {
        wrap.innerHTML = `<div style="padding:20px;text-align:center;color:#52627a;">No cases matched your criteria.</div>`;
        return;
      }
      wrap.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>Case / CNR</th>
              <th>Court &amp; Judge</th>
              <th>Client &amp; Opposite Party</th>
              <th>Next Hearing</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (c) => `
              <tr>
                <td>
                  <strong style="color:#0b1528;cursor:pointer;" data-view-case="${c.id}">${esc(c.case_title)}</strong><br/>
                  <span style="font-size:12px;color:#52627a;">${esc(c.case_number)} ${c.cnr_number ? "• CNR: <code>" + esc(c.cnr_number) + "</code>" : ""}</span>
                  ${c.is_sample_demo ? '<span class="badge badge-gold" style="margin-left:4px;">Sample Demo</span>' : ""}
                </td>
                <td>${esc(c.court_name)}<br/><span style="font-size:12px;color:#52627a;">${esc(c.judge_name || "")}</span></td>
                <td>${esc(c.client_name)}<br/><span style="font-size:12px;color:#52627a;">vs ${esc(c.opposite_party_name || c.respondent_name)}</span></td>
                <td>${c.next_hearing_date ? `<strong>${esc(c.next_hearing_date)}</strong>` : "—"}</td>
                <td>${statusBadge(c.case_status)}</td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-primary btn-sm" data-view-case="${c.id}">Open</button>
                    <button class="btn btn-outline btn-sm" data-edit-case="${c.id}">Edit</button>
                  </div>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>`;

      wrap.querySelectorAll("[data-view-case]").forEach((b) => {
        b.onclick = () => navigate("case-detail", { caseId: b.dataset.viewCase });
      });
      wrap.querySelectorAll("[data-edit-case]").forEach((b) => {
        b.onclick = () => navigate("add-case", { editCaseId: b.dataset.editCase });
      });
    }

    document.getElementById("case-filter-btn").onclick = load;
    document.getElementById("case-filter-q").onkeydown = (e) => { if (e.key === "Enter") load(); };
    await load();
  }

  // ==================== 4. ADD / EDIT CASE + COURT RETRIEVAL ====================
  async function renderAddEditCase(el, navigate, params = {}) {
    const editId = params.editCaseId || null;
    const clients = await NyayAPI.get("/api/clients");
    let existing = null;
    if (editId) {
      const detail = await NyayAPI.get(`/api/cases/${editId}`);
      existing = detail.case;
    }
    const user = NyayAPI.getStoredUser();

    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">${editId ? "Edit Case Details" : "Add New Case &amp; Retrieve Court Information"}</h2>
            <div style="font-size:12px;color:#52627a;">Enter a 16-digit CNR number (e.g. Demo: <code>DLCT010045122025</code> or <code>MHMM020089312024</code>) to fetch available court metadata</div>
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;">
          <div class="form-group" style="flex:1;min-width:200px;">
            <label>CNR Number (16-digit eCourts ID)</label>
            <input class="input" id="ret-cnr" placeholder="DLCT010045122025" value="${esc(existing?.cnr_number || "")}" />
          </div>
          <div class="form-group" style="width:180px;">
            <label>Case Number</label>
            <input class="input" id="ret-caseno" placeholder="CS (COMM) 412/2025" value="${esc(existing?.case_number || "")}" />
          </div>
          <div class="form-group" style="width:180px;">
            <label>Court Forum</label>
            <select id="ret-level">
              <option value="district">District / eCourts</option>
              <option value="high_court">High Court</option>
              <option value="supreme_court">Supreme Court</option>
              <option value="india_kanoon">India Kanoon</option>
            </select>
          </div>
          <button class="btn btn-gold" type="button" id="ret-fetch-btn">🔍 Retrieve Court Info</button>
        </div>
        <div id="ret-result-box" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <form id="case-form" class="form-grid">
          <div class="form-group full"><label>Case Title *</label><input class="input" name="case_title" value="${esc(existing?.case_title || "")}" placeholder="Petitioner v. Respondent" required /></div>
          <div class="form-group"><label>Case Number *</label><input class="input" name="case_number" value="${esc(existing?.case_number || "")}" required /></div>
          <div class="form-group"><label>CNR Number</label><input class="input" name="cnr_number" value="${esc(existing?.cnr_number || "")}" /></div>
          <div class="form-group"><label>Case Type *</label><input class="input" name="case_type" value="${esc(existing?.case_type || "Civil Suit")}" required /></div>
          <div class="form-group"><label>Case Category *</label>
            <select name="case_category">
              ${["Civil", "Criminal", "Commercial", "Criminal / NI Act", "Constitutional / Writ", "Property / Civil", "Arbitration", "Family Law"]
                .map((opt) => `<option value="${opt}" ${existing?.case_category === opt ? "selected" : ""}>${opt}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group"><label>Court Name *</label><input class="input" name="court_name" value="${esc(existing?.court_name || "")}" required /></div>
          <div class="form-group"><label>Court Location</label><input class="input" name="court_location" value="${esc(existing?.court_location || "")}" /></div>
          <div class="form-group"><label>Judge Name (if known)</label><input class="input" name="judge_name" value="${esc(existing?.judge_name || "")}" /></div>
          <div class="form-group"><label>Case Status *</label>
            <select name="case_status">
              ${["Pending", "Active", "Hearing Scheduled", "Reserved for Order", "Disposed"]
                .map((s) => `<option value="${s}" ${existing?.case_status === s ? "selected" : ""}>${s}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group"><label>Petitioner / Plaintiff *</label><input class="input" name="petitioner_name" value="${esc(existing?.petitioner_name || "")}" required /></div>
          <div class="form-group"><label>Respondent / Defendant *</label><input class="input" name="respondent_name" value="${esc(existing?.respondent_name || "")}" required /></div>
          <div class="form-group"><label>Link Existing Client (Optional)</label>
            <select name="client_id" id="case-client-select">
              <option value="">-- Manual Client Name --</option>
              ${clients.map((cl) => `<option value="${cl.id}" data-cname="${esc(cl.full_name)}" ${existing?.client_id === cl.id ? "selected" : ""}>${esc(cl.full_name)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group"><label>Client Name *</label><input class="input" name="client_name" value="${esc(existing?.client_name || "")}" required /></div>
          <div class="form-group"><label>Opposite Party Name</label><input class="input" name="opposite_party_name" value="${esc(existing?.opposite_party_name || "")}" /></div>
          <div class="form-group"><label>Advocate Name *</label><input class="input" name="advocate_name" value="${esc(existing?.advocate_name || user?.full_name || "")}" required /></div>
          <div class="form-group"><label>Filing Date</label><input class="input" type="date" name="filing_date" value="${esc(existing?.filing_date || "")}" /></div>
          <div class="form-group"><label>Previous Hearing Date</label><input class="input" type="date" name="previous_hearing_date" value="${esc(existing?.previous_hearing_date || "")}" /></div>
          <div class="form-group"><label>Next Hearing Date (Auto-creates 7/3/1/0-day reminders)</label><input class="input" type="date" name="next_hearing_date" value="${esc(existing?.next_hearing_date || "")}" /></div>
          <div class="form-group full"><label>Relevant Legal Sections (BNS / BNSS / BSA / IPC / CrPC / CPC / NI Act)</label><input class="input" name="relevant_sections" value="${esc(existing?.relevant_sections || "")}" placeholder="e.g. BNSS Sec 482; BNS Sec 318(4); CPC Order XXXIX" /></div>
          <div class="form-group full"><label>Case Description &amp; Material Facts</label><textarea name="case_description" rows="4">${esc(existing?.case_description || "")}</textarea></div>
          <div class="form-group full"><label>Important Chamber Notes</label><textarea name="important_notes" rows="2">${esc(existing?.important_notes || "")}</textarea></div>
          <div class="form-group full" style="display:flex;gap:10px;flex-direction:row;">
            <button class="btn btn-primary" type="submit">${editId ? "Save Changes" : "Save Case to Workspace"}</button>
            <button class="btn btn-outline" type="button" id="cancel-case-btn">Cancel</button>
          </div>
        </form>
      </div>`;

    document.getElementById("cancel-case-btn").onclick = () => navigate("cases");
    document.getElementById("case-client-select").onchange = (e) => {
      const opt = e.target.selectedOptions[0];
      if (opt && opt.dataset.cname) {
        document.querySelector('#case-form [name="client_name"]').value = opt.dataset.cname;
      }
    };

    document.getElementById("ret-fetch-btn").onclick = async () => {
      const box = document.getElementById("ret-result-box");
      box.innerHTML = "Checking authorized court data sources...";
      try {
        const res = await NyayAPI.post("/api/cases/retrieve-court-info", {
          cnr_number: document.getElementById("ret-cnr").value,
          case_number: document.getElementById("ret-caseno").value,
          court_level: document.getElementById("ret-level").value,
          case_id: editId,
        });
        const cnrMeta = res.cnr_metadata ? `<div><strong>CNR Metadata:</strong> ${esc(res.cnr_metadata.message)}</div>` : "";
        let fillHtml = "";
        if (res.case_data) {
          const d = res.case_data;
          fillHtml = `
            <div style="margin-top:8px;">
              <strong>Found Record:</strong> ${esc(d.case_title)} (${esc(d.case_status)})
              <button class="btn btn-primary btn-sm" type="button" id="apply-ret-btn" style="margin-left:8px;">Populate Form Fields</button>
            </div>`;
        }
        box.innerHTML = `
          <div class="notice-box ${res.status === "verified_live" ? "info" : ""}">
            <div><strong>Source:</strong> ${esc(res.source)} | <strong>Retrieved At:</strong> ${esc(res.retrieved_at)}</div>
            ${cnrMeta}
            <div style="margin-top:4px;">${esc(res.notice)}</div>
            <div style="margin-top:4px;"><a href="${esc(res.portal_url)}" target="_blank" rel="noopener">Open Official Court Portal ↗</a></div>
            ${fillHtml}
          </div>`;
        const applyBtn = document.getElementById("apply-ret-btn");
        if (applyBtn && res.case_data) {
          applyBtn.onclick = () => {
            const d = res.case_data;
            const f = document.getElementById("case-form");
            ["case_title", "case_number", "cnr_number", "case_type", "court_name", "court_location", "judge_name", "petitioner_name", "respondent_name", "filing_date", "previous_hearing_date", "next_hearing_date", "relevant_sections"].forEach((k) => {
              if (d[k] && f.querySelector(`[name="${k}"]`)) f.querySelector(`[name="${k}"]`).value = d[k];
            });
            if (d.petitioner_name) f.querySelector('[name="client_name"]').value = d.petitioner_name;
            if (d.respondent_name) f.querySelector('[name="opposite_party_name"]').value = d.respondent_name;
            toast("Form populated with retrieved data.");
          };
        }
      } catch (err) {
        box.innerHTML = `<div class="notice-box danger">${esc(err.message)}</div>`;
      }
    };

    document.getElementById("case-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      ["filing_date", "next_hearing_date", "previous_hearing_date", "client_id"].forEach((k) => {
        if (!payload[k]) payload[k] = null;
      });
      try {
        const saved = editId
          ? await NyayAPI.put(`/api/cases/${editId}`, payload)
          : await NyayAPI.post("/api/cases", payload);
        toast(editId ? "Case updated." : "Case created with automated hearing reminders.");
        navigate("case-detail", { caseId: saved.id });
      } catch (err) {
        toast(err.message, true);
      }
    };
  }

  // ==================== 5. DETAILED CASE PROFILE ====================
  async function renderCaseDetail(el, navigate, params = {}) {
    const caseId = params.caseId;
    if (!caseId) return navigate("cases");
    el.innerHTML = `<div class="card">Loading case dossier...</div>`;
    let activeTab = params.tab || "overview";

    async function load() {
      const data = await NyayAPI.get(`/api/cases/${caseId}`);
      const c = data.case;

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;">
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="badge badge-navy">${esc(c.case_number)}</span>
                ${c.cnr_number ? `<span class="badge badge-gold">CNR: ${esc(c.cnr_number)}</span>` : ""}
                ${statusBadge(c.case_status)}
                ${c.is_sample_demo ? `<span class="badge badge-warning">Sample Demo Record</span>` : ""}
              </div>
              <h1 class="serif-title" style="margin-top:8px;">${esc(c.case_title)}</h1>
              <div style="font-size:13px;color:#52627a;">
                🏛 ${esc(c.court_name)} ${c.court_location ? "(" + esc(c.court_location) + ")" : ""}
                ${c.judge_name ? "• Bench: " + esc(c.judge_name) : ""}
              </div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-gold btn-sm" id="cd-analyze-btn">🧠 Run AI Case Analysis</button>
              <button class="btn btn-primary btn-sm" id="cd-ask-ai-btn">⚖ Ask AI About Case</button>
              <button class="btn btn-outline btn-sm" id="cd-draft-btn">📝 Draft Document</button>
              <button class="btn btn-outline btn-sm" id="cd-edit-btn">✎ Edit</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="tabs">
            <button class="tab-btn ${activeTab === "overview" ? "active" : ""}" data-cd-tab="overview">Overview &amp; Parties</button>
            <button class="tab-btn ${activeTab === "hearings" ? "active" : ""}" data-cd-tab="hearings">Hearing History (${data.hearings.length})</button>
            <button class="tab-btn ${activeTab === "docs" ? "active" : ""}" data-cd-tab="docs">Documents (${data.documents.length})</button>
            <button class="tab-btn ${activeTab === "analysis" ? "active" : ""}" data-cd-tab="analysis">AI Analysis &amp; Strategy (${data.analyses.length})</button>
            <button class="tab-btn ${activeTab === "retrieval" ? "active" : ""}" data-cd-tab="retrieval">Court Retrieval Sync</button>
          </div>
          <div id="cd-tab-body"></div>
        </div>`;

      el.querySelectorAll("[data-cd-tab]").forEach((b) => {
        b.onclick = () => {
          activeTab = b.dataset.cdTab;
          renderTab();
          el.querySelectorAll("[data-cd-tab]").forEach((x) => x.classList.toggle("active", x.dataset.cdTab === activeTab));
        };
      });

      document.getElementById("cd-edit-btn").onclick = () => navigate("add-case", { editCaseId: c.id });
      document.getElementById("cd-ask-ai-btn").onclick = () => navigate("ai-assistant", { caseId: c.id });
      document.getElementById("cd-draft-btn").onclick = () => navigate("drafts", { caseId: c.id });
      document.getElementById("cd-analyze-btn").onclick = async () => {
        toast("Running AI Case Analysis & Strategy...");
        await NyayAPI.post(`/api/cases/${c.id}/analyze`, {});
        activeTab = "analysis";
        await load();
        toast("New AI Case Analysis version saved.");
      };

      function renderTab() {
        const body = document.getElementById("cd-tab-body");
        if (activeTab === "overview") {
          body.innerHTML = `
            <div class="grid grid-2">
              <div>
                <p><strong>Petitioner / Plaintiff:</strong> ${esc(c.petitioner_name)}</p>
                <p><strong>Respondent / Defendant:</strong> ${esc(c.respondent_name)}</p>
                <p><strong>Our Client:</strong> ${esc(c.client_name)}</p>
                <p><strong>Opposite Party:</strong> ${esc(c.opposite_party_name || "—")}</p>
                <p><strong>Advocate on Record:</strong> ${esc(c.advocate_name)}</p>
              </div>
              <div>
                <p><strong>Category / Type:</strong> ${esc(c.case_category)} — ${esc(c.case_type)}</p>
                <p><strong>Filing Date:</strong> ${esc(c.filing_date || "—")}</p>
                <p><strong>Previous Hearing:</strong> ${esc(c.previous_hearing_date || "—")}</p>
                <p><strong>Next Hearing Date:</strong> <strong style="color:#b91c1c;">${esc(c.next_hearing_date || "Not scheduled")}</strong></p>
                <p><strong>Relevant Sections:</strong> ${esc(c.relevant_sections || "—")}</p>
              </div>
            </div>
            <div style="margin-top:12px;padding-top:12px;border-top:1px solid #edf1f7;">
              <strong>Case Description &amp; Facts:</strong>
              <p style="white-space:pre-wrap;">${esc(c.case_description || "No description recorded.")}</p>
              <strong>Important Notes:</strong>
              <p style="white-space:pre-wrap;">${esc(c.important_notes || "None")}</p>
            </div>`;
        } else if (activeTab === "hearings") {
          body.innerHTML = `
            <form id="add-hearing-form" class="form-grid" style="margin-bottom:16px;background:#f8fafc;padding:12px;border-radius:8px;">
              <div class="form-group"><label>Hearing / Event Title *</label><input class="input" name="title" placeholder="Arguments on Charge / Evidence" required /></div>
              <div class="form-group"><label>Date *</label><input class="input" type="date" name="hearing_date" required /></div>
              <div class="form-group"><label>Time / Court Room</label><input class="input" name="court_room" value="${esc(c.court_name)}" /></div>
              <div class="form-group"><label>Purpose / Outcome Notes</label><input class="input" name="purpose" placeholder="Filing of WS / Cross-examination" /></div>
              <div class="form-group full"><button class="btn btn-primary btn-sm" type="submit">+ Add Hearing Date (Auto-schedules 7/3/1/0-day reminders)</button></div>
            </form>
            <table>
              <thead><tr><th>Date</th><th>Title</th><th>Purpose / Outcome</th><th>Source</th></tr></thead>
              <tbody>
                ${data.hearings
                  .map(
                    (h) => `
                  <tr>
                    <td><strong>${esc(h.hearing_date)}</strong><br/><span style="font-size:11.5px;">${esc(h.hearing_time || "")}</span></td>
                    <td>${esc(h.title)}</td>
                    <td>${esc(h.purpose || "")}${h.outcome_notes ? "<br/><em>Outcome: " + esc(h.outcome_notes) + "</em>" : ""}</td>
                    <td><span class="badge badge-muted">${esc(h.source)}</span></td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>`;
          document.getElementById("add-hearing-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            await NyayAPI.post(`/api/cases/${c.id}/hearings`, Object.fromEntries(fd.entries()));
            toast("Hearing added & reminders scheduled.");
            await load();
          };
        } else if (activeTab === "docs") {
          body.innerHTML = `
            <form id="case-doc-upload" class="form-grid" style="margin-bottom:16px;background:#f8fafc;padding:12px;border-radius:8px;">
              <div class="form-group"><label>Select File (PDF, DOCX, TXT, Image) *</label><input class="input" type="file" name="file" required /></div>
              <div class="form-group"><label>Document Category</label>
                <select name="category">
                  <option>FIR Document</option><option>Court Order</option><option>Notice</option>
                  <option>Petition</option><option>Written Statement</option><option>Evidence</option>
                  <option>Judgment</option><option>Other</option>
                </select>
              </div>
              <div class="form-group full"><label>Notes</label><input class="input" name="notes" placeholder="Optional filing index note" /></div>
              <div class="form-group full"><button class="btn btn-gold btn-sm" type="submit">⬆ Upload &amp; Run OCR / AI Summary</button></div>
            </form>
            ${
              data.documents.length
                ? `<table><thead><tr><th>Filename</th><th>Category</th><th>AI Summary</th><th>Actions</th></tr></thead><tbody>
                ${data.documents
                  .map(
                    (d) => `<tr>
                    <td><strong>${esc(d.filename)}</strong></td>
                    <td><span class="badge badge-navy">${esc(d.category)}</span></td>
                    <td style="font-size:12px;">${renderMarkdownLite(d.ai_summary || "")}</td>
                    <td><button class="btn btn-outline btn-sm" data-prev-doc="${d.id}">Preview</button></td>
                  </tr>`
                  )
                  .join("")}</tbody></table>`
                : `<div style="color:#52627a;">No documents uploaded to this case yet.</div>`
            }`;
          document.getElementById("case-doc-upload").onsubmit = async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            fd.append("case_id", c.id);
            try {
              await NyayAPI.post("/api/documents/upload", fd);
              toast("Document uploaded, OCR parsed & summarized.");
              await load();
            } catch (err) {
              toast(err.message, true);
            }
          };
          body.querySelectorAll("[data-prev-doc]").forEach((btn) => {
            btn.onclick = async () => {
              const allDocs = await NyayAPI.get(`/api/documents?case_id=${c.id}`);
              const target = allDocs.find((x) => x.id === btn.dataset.prevDoc);
              if (target) window.NyayUI.renderPreviewModal(target);
            };
          });
        } else if (activeTab === "analysis") {
          if (!data.analyses.length) {
            body.innerHTML = `<div class="notice-box info">No AI Case Analysis generated yet. Click <strong>Run AI Case Analysis</strong> above to analyze facts, uploaded documents, statutes, strengths, weaknesses, and next-hearing checklist.</div>`;
            return;
          }
          const latest = data.analyses[0];
          const a = latest.analysis;
          body.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;">
              <div>
                <span class="badge badge-navy">Analysis v${latest.version_no}</span>
                <span class="badge badge-gold">${esc(latest.provider_mode)}</span>
                <span style="font-size:12px;color:#52627a;margin-left:8px;">Generated: ${esc(latest.created_at)}</span>
              </div>
              <span style="font-size:12px;color:#52627a;">History versions: ${data.analyses.length}</span>
            </div>
            <div class="grid grid-2" style="gap:14px;">
              <div class="card"><h4>Case Summary &amp; Facts</h4><p>${esc(a.case_summary)}</p><p style="font-size:12.5px;color:#52627a;">${esc(a.facts_of_the_case)}</p></div>
              <div class="card"><h4>Issues &amp; Applicable Laws</h4>
                <strong>Issues:</strong><ul>${(a.issues_involved || []).map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
                <strong>Laws:</strong><ul>${(a.applicable_laws || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
              </div>
              <div class="card" style="border-top:3px solid #0f766e;"><h4>Strengths</h4><ul>${(a.strengths || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
              <div class="card" style="border-top:3px solid #b91c1c;"><h4>Weaknesses &amp; Evidence Gaps</h4>
                <ul>${(a.weaknesses || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
                <strong>Questions Requiring Further Evidence:</strong>
                <ul>${(a.questions_requiring_further_evidence || []).map((q) => `<li>${esc(q)}</li>`).join("")}</ul>
              </div>
              <div class="card"><h4>Supporting Judgments</h4>
                ${(a.supporting_judgments || []).map((j) => `<div style="margin-bottom:8px;"><strong>${esc(j.case_name)}</strong> (${esc(j.citation)})<br/><span style="font-size:12px;">${esc(j.principle)}</span> <a href="${esc(j.source_url)}" target="_blank">Source ↗</a></div>`).join("") || "No matched precedents."}
              </div>
              <div class="card"><h4>Defenses, Next Steps &amp; Hearing Checklist</h4>
                <strong>Possible Defenses:</strong><ul>${(a.possible_defenses || []).map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
                <strong>Recommended Steps:</strong><ul>${(a.recommended_procedural_steps || []).map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
                <strong>Preparation Checklist:</strong><ul>${(a.next_hearing_checklist || []).map((chk) => `<li>☑ ${esc(chk)}</li>`).join("")}</ul>
              </div>
            </div>
            <div class="notice-box" style="margin-top:12px;">${esc(a.disclaimer)}</div>`;
        } else {
          body.innerHTML = `
            <div class="notice-box info" style="margin-bottom:12px;">
              <strong>Provenance:</strong> Source: ${esc(c.retrieval_source || "Not yet synced")} |
              Last Retrieved: ${esc(c.retrieved_at || "Never")}
            </div>
            <button class="btn btn-gold" id="sync-court-now">🔄 Check Authorized Court Sources Now</button>
            <div id="sync-court-out" style="margin-top:12px;">
              ${data.retrieved_payload ? `<pre style="background:#f8fafc;padding:12px;border-radius:8px;overflow:auto;font-size:12px;">${esc(JSON.stringify(data.retrieved_payload, null, 2))}</pre>` : ""}
            </div>`;
          document.getElementById("sync-court-now").onclick = async () => {
            const res = await NyayAPI.post("/api/cases/retrieve-court-info", {
              cnr_number: c.cnr_number,
              case_number: c.case_number,
              court_name: c.court_name,
              case_id: c.id,
            });
            toast(`Retrieval status: ${res.status}`);
            await load();
          };
        }
      }
      renderTab();
    }
    await load();
  }

  return { renderAuth, renderDashboard, renderCasesList, renderAddEditCase, renderCaseDetail };
})();
