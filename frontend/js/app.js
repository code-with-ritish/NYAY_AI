/**
 * NyayAI – Smart Legal Assistant | Main SPA Router & Shell
 */
(() => {
  const { esc, logoSVG, toast, openModal, closeModal } = window.NyayUI;
  const Core = window.NyayViewsCore;
  const Practice = window.NyayViewsPractice;
  const AI = window.NyayViewsAI;
  const Admin = window.NyayViewsAdmin;

  // Exact 12 sidebar navigation items requested
  const NAV_ITEMS = [
    { id: "dashboard", key: "nav_dashboard", icon: "📊" },
    { id: "cases", key: "nav_cases", icon: "📁" },
    { id: "add-case", key: "nav_add_case", icon: "➕" },
    { id: "clients", key: "nav_clients", icon: "👥" },
    { id: "calendar", key: "nav_calendar", icon: "📅" },
    { id: "ai-assistant", key: "nav_ai", icon: "⚖" },
    { id: "research", key: "nav_research", icon: "📚" },
    { id: "documents", key: "nav_documents", icon: "🗂" },
    { id: "drafts", key: "nav_drafts", icon: "📝" },
    { id: "tasks", key: "nav_tasks", icon: "⏰" },
    { id: "reports", key: "nav_reports", icon: "📈" },
    { id: "settings", key: "nav_settings", icon: "⚙" },
  ];

  let currentUser = null;
  let currentRoute = "dashboard";
  let currentParams = {};

  const root = document.getElementById("app-root");

  function renderShell() {
    const t = window.NyayI18n.t;
    root.innerHTML = `
      <div class="app-shell">
        <aside class="sidebar" id="sidebar">
          <div class="sidebar-brand">
            ${logoSVG(36)}
            <div class="brand-text">
              <strong>NyayAI</strong>
              <span>${esc(t("brand_sub"))}</span>
            </div>
          </div>
          <nav class="sidebar-nav">
            ${NAV_ITEMS.map(
              (item) => `
              <button class="nav-item ${currentRoute === item.id || (currentRoute === "case-detail" && item.id === "cases") ? "active" : ""}" data-nav="${item.id}">
                <span class="nav-icon">${item.icon}</span>
                <span>${esc(t(item.key))}</span>
              </button>`
            ).join("")}
          </nav>
          <div class="sidebar-footer">
            <div style="font-weight:600;color:#fff;">${esc(currentUser.full_name)}</div>
            <div>${esc(currentUser.role.toUpperCase())} ${currentUser.bar_enrolment_no ? "• " + esc(currentUser.bar_enrolment_no) : ""}</div>
            <button class="btn btn-outline btn-sm" id="logout-btn" style="margin-top:8px;width:100%;background:rgba(255,255,255,0.08);color:#fff;border-color:rgba(255,255,255,0.2);">${esc(t("sign_out"))}</button>
          </div>
        </aside>

        <div class="main-area">
          <header class="topbar">
            <div class="topbar-left">
              <button class="menu-toggle" id="menu-toggle">☰</button>
              <div class="global-search-wrap">
                <span class="search-icon">🔍</span>
                <input class="global-search-input" id="global-search-in" placeholder="${esc(t("search_ph"))}" autocomplete="off" />
                <div class="search-dropdown" id="global-search-drop" style="display:none;"></div>
              </div>
            </div>
            <div class="topbar-right">
              <select id="topbar-lang-select" aria-label="Language" style="width:auto;padding:6px 8px;font-size:12.5px;font-weight:600;">
                ${window.NyayI18n.renderLangOptions()}
              </select>
              <span class="workspace-pill" title="${esc(currentUser.workspace?.name || "")}">🏛 ${esc(currentUser.workspace?.name || "Private Chamber")}</span>
              <button class="icon-btn" id="notif-bell-btn">🔔 ${esc(t("alerts"))} <span class="badge-dot" id="notif-count" style="display:none;">0</span></button>
            </div>
          </header>
          <main class="content-body" id="view-container"></main>
        </div>
      </div>`;

    document.getElementById("topbar-lang-select").onchange = async (e) => {
      const code = window.NyayI18n.setLang(e.target.value);
      try {
        currentUser = await NyayAPI.put("/api/auth/me", { preferred_language: code });
        NyayAPI.setSession(NyayAPI.getToken(), currentUser);
      } catch {}
      renderShell();
    };

    document.getElementById("menu-toggle").onclick = () => {
      document.getElementById("sidebar").classList.toggle("open");
    };
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.onclick = () => {
        document.getElementById("sidebar").classList.remove("open");
        navigate(btn.dataset.nav);
      };
    });
    document.getElementById("logout-btn").onclick = async () => {
      try { await NyayAPI.post("/api/auth/logout", {}); } catch {}
      NyayAPI.clearSession();
      currentUser = null;
      boot();
    };

    setupGlobalSearch();
    setupNotifications();
    renderCurrentView();
  }

  function navigate(route, params = {}) {
    currentRoute = route;
    currentParams = params;
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      const isMatch = btn.dataset.nav === route || (route === "case-detail" && btn.dataset.nav === "cases");
      btn.classList.toggle("active", isMatch);
    });
    renderCurrentView();
  }

  async function renderCurrentView() {
    const el = document.getElementById("view-container");
    if (!el) return;
    switch (currentRoute) {
      case "dashboard": return Core.renderDashboard(el, navigate);
      case "cases": return Core.renderCasesList(el, navigate);
      case "add-case": return Core.renderAddEditCase(el, navigate, currentParams);
      case "case-detail": return Core.renderCaseDetail(el, navigate, currentParams);
      case "clients": return Practice.renderClients(el, navigate);
      case "calendar": return Practice.renderCalendar(el, navigate);
      case "ai-assistant": return AI.renderAIAssistant(el, navigate, currentParams);
      case "research": return AI.renderLegalResearch(el);
      case "documents": return Practice.renderDocuments(el);
      case "drafts": return AI.renderDrafts(el, navigate, currentParams);
      case "tasks": return Practice.renderTasks(el);
      case "reports": return Admin.renderReports(el);
      case "settings": return Admin.renderSettings(el, (u) => { currentUser = u; renderShell(); });
      default: return Core.renderDashboard(el, navigate);
    }
  }

  function setupGlobalSearch() {
    const inp = document.getElementById("global-search-in");
    const drop = document.getElementById("global-search-drop");
    let timer = null;

    inp.oninput = () => {
      clearTimeout(timer);
      const q = inp.value.trim();
      if (!q) { drop.style.display = "none"; return; }
      timer = setTimeout(async () => {
        try {
          const res = await NyayAPI.get(`/api/search?q=${encodeURIComponent(q)}`);
          const sections = [
            { title: "Cases", items: res.cases.map((c) => `<div style="padding:5px;cursor:pointer;" data-gs-case="${c.id}"><strong>${esc(c.case_number)}</strong> — ${esc(c.case_title)}</div>`) },
            { title: "Clients", items: res.clients.map((cl) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="clients">${esc(cl.full_name)} (${esc(cl.mobile)})</div>`) },
            { title: "Documents", items: res.documents.map((d) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="documents">${esc(d.filename)} [${esc(d.category)}]</div>`) },
            { title: "Hearings", items: res.hearings.map((h) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="calendar">${esc(h.hearing_date)} — ${esc(h.title)}</div>`) },
            { title: "Statutes & Judgments", items: [...res.statutes.map((s) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="research">${esc(s.act_name)} ${esc(s.section)}</div>`), ...res.judgments.map((j) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="research">${esc(j.case_name)} (${esc(j.citation)})</div>`)] },
          ].filter((s) => s.items.length);

          if (!sections.length) {
            drop.innerHTML = `<div style="padding:8px;color:#52627a;">No matches for "${esc(q)}"</div>`;
          } else {
            drop.innerHTML = sections.map((s) => `<div style="margin-bottom:8px;"><div style="font-size:11px;font-weight:700;color:#52627a;text-transform:uppercase;">${s.title}</div>${s.items.join("")}</div>`).join("");
          }
          drop.style.display = "block";
          drop.querySelectorAll("[data-gs-case]").forEach((x) => {
            x.onclick = () => { drop.style.display = "none"; navigate("case-detail", { caseId: x.dataset.gsCase }); };
          });
          drop.querySelectorAll("[data-gs-nav]").forEach((x) => {
            x.onclick = () => { drop.style.display = "none"; navigate(x.dataset.gsNav); };
          });
        } catch {}
      }, 220);
    };

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".global-search-wrap")) drop.style.display = "none";
    });
  }

  async function setupNotifications() {
    async function refreshBadge() {
      try {
        const list = await NyayAPI.get("/api/notifications");
        const unread = list.filter((n) => !n.is_read).length;
        const dot = document.getElementById("notif-count");
        if (dot) {
          dot.textContent = unread;
          dot.style.display = unread > 0 ? "inline-block" : "none";
        }
        return list;
      } catch { return []; }
    }
    await refreshBadge();

    document.getElementById("notif-bell-btn").onclick = async () => {
      const list = await refreshBadge();
      openModal(
        "Notification Center",
        `<div style="display:flex;justify-content:flex-end;margin-bottom:10px;">
          <button class="btn btn-outline btn-sm" id="mark-all-read-btn">Mark All Read</button>
        </div>
        ${list.map((n) => `
          <div style="padding:10px;border-bottom:1px solid #edf1f7;background:${n.is_read ? "#fff" : "#fffdf5"};">
            <div style="display:flex;justify-content:space-between;">
              <strong>${esc(n.title)}</strong>
              <span class="badge ${n.is_read ? "badge-muted" : "badge-gold"}">${n.is_read ? "Read" : "New"}</span>
            </div>
            <div style="font-size:12.5px;color:#52627a;margin-top:3px;">${esc(n.message)}</div>
          </div>`).join("") || "<div style='color:#52627a;'>No notifications.</div>"}`
      );
      document.getElementById("mark-all-read-btn").onclick = async () => {
        await NyayAPI.post("/api/notifications/mark-all-read", {});
        closeModal();
        refreshBadge();
        toast("All notifications marked read.");
      };
    };
  }

  async function boot() {
    const token = NyayAPI.getToken();
    if (!token) {
      Core.renderAuth(root, (u) => {
        currentUser = u;
        currentRoute = "dashboard";
        renderShell();
      });
      return;
    }
    try {
      currentUser = await NyayAPI.get("/api/auth/me");
      if (currentUser.preferred_language && !localStorage.getItem("nyayai_lang")) {
        window.NyayI18n.setLang(currentUser.preferred_language);
      }
      renderShell();
    } catch {
      NyayAPI.clearSession();
      Core.renderAuth(root, (u) => {
        currentUser = u;
        currentRoute = "dashboard";
        renderShell();
      });
    }
  }

  window.addEventListener("nyayai:unauthorized", () => {
    toast("Session expired. Please log in again.", true);
    boot();
  });

  boot();
})();
