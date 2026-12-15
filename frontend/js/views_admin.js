/**
 * Administration Views: Reports & Audit Logs, Settings (Profile, Firm, Verification, Team, DPDP)
 */
window.NyayViewsAdmin = (() => {
  const { esc, toast, renderBarChart } = window.NyayUI;

  // ==================== REPORTS ====================
  async function renderReports(el) {
    el.innerHTML = `<div class="card">Loading practice reports...</div>`;
    const report = await NyayAPI.get("/api/reports/practice");
    let auditLogs = [];
    let auditError = null;
    try {
      auditLogs = await NyayAPI.get("/api/reports/audit-logs");
    } catch (err) {
      auditError = err.message;
    }

    const s = report.summary;
    const integ = report.integrations_status;

    el.innerHTML = `
      <div class="grid grid-4" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">Total Matters</div><div class="kpi-value">${s.total_cases}</div><div class="kpi-sub">Disposed: ${s.disposed_cases}</div></div>
        <div class="kpi-card gold"><div class="kpi-label">Fee Agreed</div><div class="kpi-value">₹${s.total_fee_agreed.toLocaleString("en-IN")}</div><div class="kpi-sub">Collected: ₹${s.total_fee_paid.toLocaleString("en-IN")}</div></div>
        <div class="kpi-card danger"><div class="kpi-label">Outstanding Fees</div><div class="kpi-value">₹${s.total_fee_outstanding.toLocaleString("en-IN")}</div><div class="kpi-sub">Across ${s.total_clients} clients</div></div>
        <div class="kpi-card success"><div class="kpi-label">Docs &amp; Drafts</div><div class="kpi-value">${s.total_documents} / ${s.total_drafts}</div><div class="kpi-sub">Approved drafts: ${s.approved_drafts}</div></div>
      </div>

      <div class="grid grid-2" style="margin-bottom:16px;">
        <div class="card"><div class="card-header"><h3 style="margin:0;">Cases by Category</h3></div>${renderBarChart(report.cases_by_category)}</div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">External Integrations &amp; Safeguards</h3></div>
          <div style="display:grid;gap:8px;font-size:13px;">
            <div><strong>Database Engine:</strong> ${esc(integ.database_backend)}</div>
            <div><strong>AI Provider:</strong> ${integ.openai_configured ? "OpenAI API Connected" : integ.gemini_configured ? "Gemini API Connected" : "Local Verified Indian Legal RAG (Fallback Active)"}</div>
            <div><strong>eCourts Authorized API:</strong> ${integ.ecourts_api_configured ? "Configured" : "Not Configured (Manual / Sample Demo Mode)"}</div>
            <div><strong>India Kanoon API:</strong> ${integ.india_kanoon_configured ? "Configured" : "Not Configured (Local Verified Corpus Active)"}</div>
            <div><strong>External AI Training:</strong> <span class="badge ${integ.external_ai_training_allowed ? "badge-warning" : "badge-success"}">${integ.external_ai_training_allowed ? "Opted In" : "Disabled (DPDP Safeguard)"}</span></div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 style="margin:0;">Security Audit Log (Workspace Activity)</h3></div>
        ${
          auditError
            ? `<div class="notice-box">${esc(auditError)}</div>`
            : `<div class="table-wrap"><table>
                <thead><tr><th>Timestamp</th><th>User</th><th>Action</th><th>Resource</th><th>Details</th></tr></thead>
                <tbody>
                  ${auditLogs.map((l) => `<tr><td style="font-size:12px;">${esc(l.created_at)}</td><td>${esc(l.user_email || "—")}</td><td><span class="badge badge-navy">${esc(l.action)}</span></td><td>${esc(l.resource_type)}</td><td style="font-size:12px;">${esc(l.details || "")}</td></tr>`).join("")}
                </tbody>
              </table></div>`
        }
      </div>`;
  }

  // ==================== SETTINGS ====================
  async function renderSettings(el, onUserRefresh) {
    const [me, team] = await Promise.all([NyayAPI.get("/api/auth/me"), NyayAPI.get("/api/auth/team")]);
    const ws = me.workspace;

    el.innerHTML = `
      <div class="grid grid-2" style="margin-bottom:16px;">
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">Advocate &amp; Chamber Profile</h3></div>
          <form id="profile-form" class="form-grid">
            <div class="form-group"><label>Advocate Name</label><input class="input" name="full_name" value="${esc(me.full_name)}" /></div>
            <div class="form-group"><label>Mobile</label><input class="input" name="mobile" value="${esc(me.mobile)}" /></div>
            <div class="form-group"><label>Bar Council Enrolment No.</label><input class="input" name="bar_enrolment_no" value="${esc(me.bar_enrolment_no || "")}" /></div>
            <div class="form-group"><label>Specialization</label><input class="input" name="specialization" value="${esc(me.specialization || "")}" /></div>
            <div class="form-group full"><label>Courts Practiced</label><input class="input" name="courts_practiced" value="${esc(me.courts_practiced || "")}" /></div>
            <div class="form-group"><label>Chamber / Law Firm Name</label><input class="input" name="workspace_name" value="${esc(ws.name)}" /></div>
            <div class="form-group"><label>Profile Type</label>
              <select name="workspace_type"><option value="individual" ${ws.workspace_type === "individual" ? "selected" : ""}>Individual Advocate</option><option value="law_firm" ${ws.workspace_type === "law_firm" ? "selected" : ""}>Law Firm</option></select>
            </div>
            <div class="form-group"><label>Firm Registration No.</label><input class="input" name="firm_reg_number" value="${esc(ws.firm_reg_number || "")}" /></div>
            <div class="form-group"><label>Primary Court</label><input class="input" name="primary_court" value="${esc(ws.primary_court || "")}" /></div>
            <div class="form-group"><label>Preferred Language (UI, AI &amp; OCR)</label>
              <select name="preferred_language">${window.NyayI18n.renderLangOptions(me.preferred_language || window.NyayI18n.getLang())}</select>
            </div>
            <div class="form-group"><label>Chamber Address</label><input class="input" name="address" value="${esc(ws.address || "")}" /></div>
            <div class="form-group full"><button class="btn btn-primary" type="submit">Save Profile &amp; Chamber Settings</button></div>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><h3 style="margin:0;">Verification, Security &amp; DPDP Act 2023</h3></div>
          <div style="display:grid;gap:12px;">
            <div style="padding:10px;border:1px solid #dce3ee;border-radius:8px;">
              <strong>Email Verification:</strong> ${me.email_verified ? '<span class="badge badge-success">Verified</span>' : '<span class="badge badge-warning">Unverified</span>'}
              <div style="display:flex;gap:6px;margin-top:8px;">
                <button class="btn btn-outline btn-sm" id="send-email-otp">Send Email OTP</button>
                <input class="input" id="email-otp-in" placeholder="Enter OTP" style="width:120px;" />
                <button class="btn btn-primary btn-sm" id="verify-email-otp">Verify</button>
              </div>
            </div>
            <div style="padding:10px;border:1px solid #dce3ee;border-radius:8px;">
              <strong>Mobile Verification:</strong> ${me.mobile_verified ? '<span class="badge badge-success">Verified</span>' : '<span class="badge badge-warning">Unverified</span>'}
              <div style="display:flex;gap:6px;margin-top:8px;">
                <button class="btn btn-outline btn-sm" id="send-mob-otp">Send Mobile OTP</button>
                <input class="input" id="mob-otp-in" placeholder="Enter OTP" style="width:120px;" />
                <button class="btn btn-primary btn-sm" id="verify-mob-otp">Verify</button>
              </div>
            </div>
            <div class="notice-box info">
              <strong>Digital Personal Data Protection Act, 2023 Safeguards:</strong><br/>
              • Strict workspace isolation (`${esc(ws.id)}`)<br/>
              • Sensitive client IDs encrypted with Fernet AES<br/>
              • Uploaded case documents are NEVER used for external AI training<br/>
              • Automatic session expiry enabled
              <div style="margin-top:8px;">
                <a class="btn btn-gold btn-sm" href="${NyayAPI.authedUrl("/api/auth/dpdp-export")}">⬇ Download Workspace Data Backup (JSON)</a>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 style="margin:0;">Chamber Team &amp; Role-Based Access Control (RBAC)</h3></div>
        <div class="grid grid-2">
          <div>
            <table>
              <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
              <tbody>
                ${team.map((m) => `<tr><td>${esc(m.full_name)}</td><td>${esc(m.email)}</td><td><span class="badge badge-navy">${esc(m.role)}</span></td></tr>`).join("")}
              </tbody>
            </table>
          </div>
          <form id="add-team-form" class="form-grid">
            <div class="form-group"><label>Team Member Name</label><input class="input" name="full_name" required /></div>
            <div class="form-group"><label>Role</label><select name="role"><option value="associate">Associate</option><option value="clerk">Clerk</option><option value="advocate">Advocate</option><option value="admin">Administrator</option></select></div>
            <div class="form-group"><label>Email</label><input class="input" type="email" name="email" required /></div>
            <div class="form-group"><label>Mobile</label><input class="input" name="mobile" required /></div>
            <div class="form-group full"><label>Temporary Password</label><input class="input" type="password" name="password" minlength="8" required /></div>
            <div class="form-group full"><button class="btn btn-primary btn-sm" type="submit">+ Add Chamber Member</button></div>
          </form>
        </div>
      </div>`;

    document.getElementById("profile-form").onsubmit = async (e) => {
      e.preventDefault();
      const updated = await NyayAPI.put("/api/auth/me", Object.fromEntries(new FormData(e.target).entries()));
      if (updated.preferred_language) window.NyayI18n.setLang(updated.preferred_language);
      NyayAPI.setSession(NyayAPI.getToken(), updated);
      toast("Profile & workspace settings saved.");
      onUserRefresh(updated);
    };

    document.getElementById("send-email-otp").onclick = async () => {
      const r = await NyayAPI.post("/api/auth/send-otp?purpose=email_verify", {});
      toast(r.dev_otp_preview ? `Email OTP (Dev): ${r.dev_otp_preview}` : r.message);
    };
    document.getElementById("send-mob-otp").onclick = async () => {
      const r = await NyayAPI.post("/api/auth/send-otp?purpose=mobile_verify", {});
      toast(r.dev_otp_preview ? `Mobile OTP (Dev): ${r.dev_otp_preview}` : r.message);
    };
    document.getElementById("verify-email-otp").onclick = async () => {
      try {
        await NyayAPI.post("/api/auth/verify-otp", { purpose: "email_verify", otp_code: document.getElementById("email-otp-in").value });
        toast("Email verified.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
    document.getElementById("verify-mob-otp").onclick = async () => {
      try {
        await NyayAPI.post("/api/auth/verify-otp", { purpose: "mobile_verify", otp_code: document.getElementById("mob-otp-in").value });
        toast("Mobile verified.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
    document.getElementById("add-team-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await NyayAPI.post("/api/auth/team", Object.fromEntries(new FormData(e.target).entries()));
        toast("Team member added.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
  }

  return { renderReports, renderSettings };
})();
