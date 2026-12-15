/**
 * AI & Legal Research Views: AI Legal Assistant, Indian Legal Research Engine, Draft Documents
 */
window.NyayViewsAI = (() => {
  const { esc, renderMarkdownLite, toast } = window.NyayUI;

  // ==================== AI LEGAL ASSISTANT ====================
  async function renderAIAssistant(el, _navigate, params = {}) {
    const cases = await NyayAPI.get("/api/cases");
    let selectedCaseId = params.caseId || (cases[0]?.id || "");

    const quickPrompts = [
      "What should be my next legal step in this case?",
      "Analyze this case and identify the strengths and weaknesses.",
      "What legal provisions apply to this matter?",
      "Find relevant Supreme Court judgments.",
      "Prepare a list of questions for cross-examination.",
      "Prepare arguments for the next hearing.",
    ];

    async function loadHistory() {
      const hist = await NyayAPI.get(`/api/ai/history${selectedCaseId ? `?case_id=${selectedCaseId}` : ""}`);
      const feed = document.getElementById("ai-chat-feed");
      if (!hist.length) {
        feed.innerHTML = `<div class="notice-box info">Select a case above and ask any legal research, procedural, evidentiary, or strategy question in natural language. All outputs distinguish <strong>Verified Law</strong>, <strong>Legal Interpretation</strong>, and <strong>Suggested Strategy</strong>.</div>`;
        return;
      }
      feed.innerHTML = hist
        .map((m) => {
          if (m.role === "user") {
            return `<div class="ai-chat-bubble user"><strong>You:</strong> ${esc(m.message_text)}</div>`;
          }
          const st = m.structured || {};
          const recs = st.structured_recommendations || [];
          return `
            <div class="ai-chat-bubble assistant">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
                <span class="badge badge-navy">NyayAI Legal Research</span>
                <span class="badge badge-gold">${esc(st.provider_mode || "Local Verified Legal RAG")}</span>
              </div>
              <div>${renderMarkdownLite(m.message_text)}</div>
              ${
                recs.length
                  ? `<div style="margin-top:12px;border-top:1px solid #edf1f7;padding-top:10px;">
                      <strong style="font-size:12px;color:#0b1528;">STRUCTURED STATUTORY &amp; PRECEDENT MATRIX</strong>
                      ${recs
                        .map(
                          (r) => `
                        <div style="background:#f8fafc;border:1px solid #dce3ee;border-radius:8px;padding:10px;margin-top:8px;font-size:12.5px;">
                          <div><span class="badge badge-info">${esc(r.classification)}</span> <strong>${esc(r.relevant_provision)}</strong> — ${esc(r.applicable_statute)}</div>
                          <div style="margin-top:4px;"><strong>Case Law:</strong> ${esc(r.relevant_case_law)} (${esc(r.citation)}) <a href="${esc(r.source_link)}" target="_blank">Source ↗</a></div>
                          <div><strong>Why it applies:</strong> ${esc(r.why_it_applies)}</div>
                          <div><strong>Possible Counterarguments:</strong> ${esc(r.possible_counterarguments)}</div>
                          <div><strong>Practical Next Steps:</strong> ${esc(r.practical_next_steps)}</div>
                        </div>`
                        )
                        .join("")}
                    </div>`
                  : ""
              }
              ${st.limitations ? `<div class="notice-box" style="margin-top:8px;">${esc(st.limitations)}</div>` : ""}
            </div>`;
        })
        .join("");
      feed.scrollTop = feed.scrollHeight;
    }

    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">AI Legal Assistant (India)</h2>
            <div style="font-size:12px;color:#52627a;">Workspace-isolated RAG grounded in your case facts, uploaded documents, BNS/BNSS/BSA &amp; Supreme Court precedents</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <select id="ai-lang-select" style="width:auto;" title="Response Language">
              ${window.NyayI18n.renderLangOptions()}
            </select>
            <select id="ai-case-select" style="max-width:300px;">
              <option value="">-- General Indian Legal Research --</option>
              ${cases.map((c) => `<option value="${c.id}" ${c.id === selectedCaseId ? "selected" : ""}>${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;">
          ${quickPrompts.map((p) => `<button class="btn btn-outline btn-sm" data-qp="${esc(p)}">${esc(p)}</button>`).join("")}
        </div>
        <div id="ai-chat-feed" style="max-height:500px;overflow-y:auto;padding-right:4px;"></div>
        <form id="ai-ask-form" style="display:flex;gap:10px;margin-top:14px;">
          <input class="input" id="ai-question-in" placeholder="Ask about strategy, applicable BNS/IPC/CPC sections, defenses, cross-examination..." required />
          <button class="btn btn-gold" type="submit" id="ai-send-btn">Analyze ⚖</button>
        </form>
      </div>`;

    document.getElementById("ai-case-select").onchange = (e) => {
      selectedCaseId = e.target.value;
      loadHistory();
    };
    el.querySelectorAll("[data-qp]").forEach((b) => {
      b.onclick = () => {
        document.getElementById("ai-question-in").value = b.dataset.qp;
      };
    });
    document.getElementById("ai-ask-form").onsubmit = async (e) => {
      e.preventDefault();
      const input = document.getElementById("ai-question-in");
      const q = input.value.trim();
      if (!q) return;
      const btn = document.getElementById("ai-send-btn");
      btn.disabled = true;
      btn.textContent = "Analyzing...";
      try {
        await NyayAPI.post("/api/ai/ask", {
          case_id: selectedCaseId || null,
          question: q,
          language: document.getElementById("ai-lang-select").value,
        });
        input.value = "";
        await loadHistory();
      } catch (err) {
        toast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Analyze ⚖";
      }
    };
    await loadHistory();
  }

  // ==================== INDIAN LEGAL RESEARCH ENGINE ====================
  async function renderLegalResearch(el) {
    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">Indian Legal Research Engine</h2>
            <div style="font-size:12px;color:#52627a;">Constitution, BNS, BNSS, BSA, IPC, CrPC, CPC, Evidence Act, Contract, Specific Relief, TPA, NI Act, Arbitration &amp; Family Laws</div>
          </div>
        </div>
        <form id="res-form" class="form-grid">
          <div class="form-group"><label>Legal Keywords / Case Name</label><input class="input" name="q" placeholder="e.g. anticipatory bail, 138 cheque, electronic evidence, injunction" /></div>
          <div class="form-group"><label>Act Name</label><input class="input" name="act_name" placeholder="e.g. BNS, BNSS, BSA, CPC, Negotiable Instruments" /></div>
          <div class="form-group"><label>Section / Article</label><input class="input" name="section" placeholder="e.g. 482, 63, 138, Article 21" /></div>
          <div class="form-group"><label>Court / Judge / Citation / Year</label><input class="input" name="citation" placeholder="e.g. (2020) 5 SCC 1 or Supreme Court" /></div>
          <div class="form-group full"><button class="btn btn-primary" type="submit">🔎 Search Verified Statutes &amp; Judgments</button></div>
        </form>
      </div>
      <div id="res-results">Loading verified corpus...</div>`;

    async function runSearch(params = {}) {
      const qs = new URLSearchParams(params).toString();
      const data = await NyayAPI.get(`/api/research/search?${qs}`);
      const out = document.getElementById("res-results");
      out.innerHTML = `
        <div class="notice-box info" style="margin-bottom:14px;">
          <strong>Repository Status:</strong> ${esc(data.india_kanoon_status)}<br/>
          ${esc(data.disclaimer)}
        </div>
        <div class="grid grid-2" style="margin-bottom:16px;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Statutory Provisions (${data.statutes.length})</h3></div>
            ${data.statutes
              .map(
                (s) => `
              <div style="padding:10px 0;border-bottom:1px solid #edf1f7;">
                <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
                  <strong>${esc(s.act_name)} — ${esc(s.section)}</strong>
                  <span class="badge ${s.law_status.includes("Current") ? "badge-success" : "badge-warning"}">${esc(s.law_status)}</span>
                </div>
                <div style="font-weight:600;margin-top:3px;">${esc(s.title)}</div>
                <div style="font-size:12.5px;color:#52627a;">${esc(s.summary)}</div>
                ${s.replaces ? `<div style="font-size:12px;color:#0f766e;">Replaces: ${esc(s.replaces)}</div>` : ""}
                ${s.replaced_by ? `<div style="font-size:12px;color:#b45309;">Replaced by: ${esc(s.replaced_by)}</div>` : ""}
              </div>`
              )
              .join("") || "No matching statutes."}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Verified Judgments &amp; Precedents (${data.judgments.length})</h3></div>
            ${data.judgments
              .map(
                (j) => `
              <div style="padding:10px 0;border-bottom:1px solid #edf1f7;">
                <strong>${esc(j.case_name)}</strong> <span class="badge badge-gold">${esc(j.citation)}</span>
                <div style="font-size:12px;color:#52627a;">${esc(j.court)} (${j.year}) • ${esc(j.judges)}</div>
                <div style="font-size:12.5px;margin-top:4px;">${esc(j.legal_principle)}</div>
                <a href="${esc(j.source_url)}" target="_blank" rel="noopener" style="font-size:12px;">Read on India Kanoon ↗</a>
              </div>`
              )
              .join("") || "No matching judgments."}
          </div>
        </div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">New Criminal Laws Transition Table (IPC / CrPC / IEA → BNS / BNSS / BSA 2023)</h3></div>
          <table>
            <thead><tr><th>Repealed / Transitional (Pre-1 July 2024)</th><th>Current Law (From 1 July 2024)</th><th>Key Legislative Note</th></tr></thead>
            <tbody>
              ${data.transition_crosswalk
                .map((row) => `<tr><td>${esc(row.old_law)}</td><td><strong>${esc(row.new_law)}</strong></td><td>${esc(row.notes)}</td></tr>`)
                .join("")}
            </tbody>
          </table>
        </div>`;
    }

    document.getElementById("res-form").onsubmit = (e) => {
      e.preventDefault();
      runSearch(Object.fromEntries(new FormData(e.target).entries()));
    };
    await runSearch({});
  }

  // ==================== AI LEGAL DOCUMENT GENERATOR ====================
  async function renderDrafts(el, _navigate, params = {}) {
    const [templates, cases] = await Promise.all([NyayAPI.get("/api/drafts/templates"), NyayAPI.get("/api/cases")]);
    let selectedDraft = null;

    async function loadList() {
      const drafts = await NyayAPI.get("/api/drafts");
      if (!selectedDraft && drafts.length) selectedDraft = drafts[0];

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header">
            <div>
              <h2 style="margin:0;">AI Legal Document Generator</h2>
              <div style="font-size:12px;color:#52627a;">Draft notices, bail applications, suits, written statements, affidavits, Vakalatnamas &amp; export in DOCX / PDF</div>
            </div>
          </div>
          <form id="draft-gen-form" class="form-grid">
            <div class="form-group"><label>Document Template *</label>
              <select name="template_type">${templates.map((t) => `<option value="${t.key}">${esc(t.label)}</option>`).join("")}</select>
            </div>
            <div class="form-group"><label>Select Case (Auto-populates parties, court &amp; sections)</label>
              <select name="case_id"><option value="">-- Generic Template --</option>${cases.map((c) => `<option value="${c.id}" ${c.id === params.caseId ? "selected" : ""}>${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
            </div>
            <div class="form-group"><label>${esc(window.NyayI18n.t("response_lang"))}</label>
              <select name="language">${window.NyayI18n.renderLangOptions()}</select>
            </div>
            <div class="form-group"><label>Custom Advocate Instructions (Optional)</label><input class="input" name="custom_instructions" placeholder="e.g. Emphasize lack of territorial jurisdiction and BSA Sec 63 defect..." /></div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">✨ Generate Editable Draft</button></div>
          </form>
        </div>

        <div class="grid grid-2" style="grid-template-columns:0.85fr 1.35fr;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Saved Drafts (${drafts.length})</h3></div>
            ${drafts.map((d) => `
              <div style="padding:10px;border:1px solid ${selectedDraft?.id === d.id ? "#c9a227" : "#edf1f7"};border-radius:8px;margin-bottom:8px;cursor:pointer;background:${selectedDraft?.id === d.id ? "#fffdf5" : "#fff"};" data-pick-draft="${d.id}">
                <div style="font-weight:600;">${esc(d.title)}</div>
                <div style="display:flex;justify-content:space-between;margin-top:4px;">
                  <span class="badge ${d.status === "approved_by_advocate" ? "badge-success" : "badge-warning"}">${d.status === "approved_by_advocate" ? "Advocate Approved" : "Pending Review"}</span>
                  <span style="font-size:11.5px;color:#52627a;">${esc(d.template_label)}</span>
                </div>
              </div>`).join("") || "<div style='color:#52627a;'>No drafts generated yet.</div>"}
          </div>

          <div class="card" id="draft-editor-pane">
            ${
              selectedDraft
                ? `
              <div class="card-header">
                <div style="flex:1;"><input class="input" id="draft-title-in" value="${esc(selectedDraft.title)}" /></div>
                <span class="badge ${selectedDraft.status === "approved_by_advocate" ? "badge-success" : "badge-warning"}">${selectedDraft.status === "approved_by_advocate" ? "Approved" : "Draft Pending Review"}</span>
              </div>
              <textarea id="draft-content-in" rows="18" style="font-family:monospace;font-size:12.5px;">${esc(selectedDraft.content_markdown)}</textarea>
              <div class="notice-box" style="margin:10px 0;">Advocate Safeguard: NyayAI never auto-files documents. Review carefully and approve before exporting for court filing.</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button class="btn btn-primary btn-sm" id="draft-save-btn">💾 Save Edits</button>
                <button class="btn btn-gold btn-sm" id="draft-approve-btn">✅ Approve as Advocate</button>
                <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/drafts/${selectedDraft.id}/export/docx`)}">📄 Export DOCX</a>
                <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/drafts/${selectedDraft.id}/export/pdf`)}">📕 Export PDF</a>
              </div>`
                : `<div style="padding:30px;text-align:center;color:#52627a;">Generate or select a draft to edit and export.</div>`
            }
          </div>
        </div>`;

      document.getElementById("draft-gen-form").onsubmit = async (e) => {
        e.preventDefault();
        const payload = Object.fromEntries(new FormData(e.target).entries());
        if (!payload.case_id) payload.case_id = null;
        selectedDraft = await NyayAPI.post("/api/drafts/generate", payload);
        toast("Draft generated and saved for Advocate review.");
        await loadList();
      };

      el.querySelectorAll("[data-pick-draft]").forEach((b) => {
        b.onclick = () => {
          selectedDraft = drafts.find((x) => x.id === b.dataset.pickDraft);
          loadList();
        };
      });

      if (selectedDraft) {
        document.getElementById("draft-save-btn").onclick = async () => {
          selectedDraft = await NyayAPI.put(`/api/drafts/${selectedDraft.id}`, {
            title: document.getElementById("draft-title-in").value,
            content_markdown: document.getElementById("draft-content-in").value,
          });
          toast("Draft saved.");
          await loadList();
        };
        document.getElementById("draft-approve-btn").onclick = async () => {
          try {
            selectedDraft = await NyayAPI.put(`/api/drafts/${selectedDraft.id}`, {
              title: document.getElementById("draft-title-in").value,
              content_markdown: document.getElementById("draft-content-in").value,
              approve: true,
            });
            toast("Draft marked Approved by Advocate.");
            await loadList();
          } catch (err) {
            toast(err.message, true);
          }
        };
      }
    }
    await loadList();
  }

  return { renderAIAssistant, renderLegalResearch, renderDrafts };
})();
