/**
 * Reusable UI Components for NyayAI – Smart Legal Assistant
 */
window.NyayUI = (() => {
  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMarkdownLite(md) {
    if (!md) return "";
    let html = esc(md);
    html = html.replace(/^### (.+)$/gm, '<h4 style="margin-top:10px;color:#0b1528;">$1</h4>');
    html = html.replace(/^## (.+)$/gm, '<h3 style="margin-top:12px;color:#0b1528;">$1</h3>');
    html = html.replace(/^# (.+)$/gm, '<h2 style="margin-top:12px;color:#0b1528;">$1</h2>');
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`]+)`/g, '<code style="background:#edf1f7;padding:1px 5px;border-radius:4px;">$1</code>');
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1 ↗</a>');
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote style="border-left:3px solid #c9a227;padding-left:10px;margin:8px 0;color:#52627a;">$1</blockquote>');
    html = html.replace(/^- (.+)$/gm, '<div style="margin-left:12px;">• $1</div>');
    html = html.replace(/\n/g, "<br/>");
    return html;
  }

  function logoSVG(size = 38) {
    return `
      <svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="NyayAI Logo">
        <rect x="2" y="2" width="60" height="60" rx="14" fill="#0B1528" stroke="#C9A227" stroke-width="2.5"/>
        <path d="M32 13V49M21 49H43M17 22H47" stroke="#C9A227" stroke-width="2.6" stroke-linecap="round"/>
        <path d="M17 22L11 35H23L17 22Z" stroke="#DFB93E" stroke-width="2" fill="rgba(201,162,39,0.18)"/>
        <path d="M47 22L41 35H53L47 22Z" stroke="#DFB93E" stroke-width="2" fill="rgba(201,162,39,0.18)"/>
        <circle cx="32" cy="14" r="3.5" fill="#DFB93E"/>
        <circle cx="32" cy="32" r="3" fill="#FFFFFF" stroke="#C9A227" stroke-width="1.5"/>
      </svg>`;
  }

  function statusBadge(status) {
    const s = (status || "").toLowerCase();
    if (s.includes("disposed")) return `<span class="badge badge-success">${esc(status)}</span>`;
    if (s.includes("active") || s.includes("scheduled")) return `<span class="badge badge-info">${esc(status)}</span>`;
    if (s.includes("reserved")) return `<span class="badge badge-gold">${esc(status)}</span>`;
    return `<span class="badge badge-warning">${esc(status || "Pending")}</span>`;
  }

  function toast(msg, isError = false) {
    const root = document.getElementById("toast-root");
    const el = document.createElement("div");
    el.className = `toast ${isError ? "error" : ""}`;
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function openModal(title, bodyHtml) {
    const root = document.getElementById("modal-root");
    root.innerHTML = `
      <div class="modal-backdrop" id="modal-backdrop">
        <div class="modal-box" role="dialog" aria-modal="true">
          <div class="modal-head">
            <h3 style="margin:0;">${esc(title)}</h3>
            <button class="btn btn-outline btn-sm" id="modal-close-btn">✕ Close</button>
          </div>
          <div class="modal-body">${bodyHtml}</div>
        </div>
      </div>`;
    document.getElementById("modal-close-btn").onclick = closeModal;
    document.getElementById("modal-backdrop").onclick = (e) => {
      if (e.target.id === "modal-backdrop") closeModal();
    };
  }

  function closeModal() {
    document.getElementById("modal-root").innerHTML = "";
  }

  function renderBarChart(items, color = "#0B1528", accent = "#C9A227") {
    if (!items || !items.length) {
      return `<div style="color:#52627a;padding:24px;text-align:center;">No data available yet.</div>`;
    }
    const maxVal = Math.max(...items.map((i) => i.value), 1);
    return `
      <div style="display:flex;flex-direction:column;gap:10px;">
        ${items
          .map((item, idx) => {
            const pct = Math.round((item.value / maxVal) * 100);
            const barColor = idx % 2 === 0 ? color : accent;
            return `
              <div>
                <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
                  <span style="font-weight:600;color:#0f172a;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:78%;">${esc(item.label)}</span>
                  <span style="font-weight:700;color:#0b1528;">${item.value}</span>
                </div>
                <div style="background:#edf1f7;border-radius:6px;height:10px;overflow:hidden;">
                  <div style="width:${pct}%;background:${barColor};height:100%;border-radius:6px;"></div>
                </div>
              </div>`;
          })
          .join("")}
      </div>`;
  }

  function renderDonutChart(items) {
    if (!items || !items.length) {
      return `<div style="color:#52627a;padding:24px;text-align:center;">No status records yet.</div>`;
    }
    const palette = ["#0B1528", "#C9A227", "#1D4ED8", "#0F766E", "#B45309", "#64748B"];
    const total = items.reduce((acc, i) => acc + i.value, 0) || 1;
    let offset = 0;
    const r = 42;
    const c = 2 * Math.PI * r;
    const circles = items
      .map((item, idx) => {
        const dash = (item.value / total) * c;
        const el = `<circle cx="60" cy="60" r="${r}" fill="transparent" stroke="${palette[idx % palette.length]}" stroke-width="18" stroke-dasharray="${dash} ${c - dash}" stroke-dashoffset="${-offset}" />`;
        offset += dash;
        return el;
      })
      .join("");
    return `
      <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap;">
        <svg width="120" height="120" viewBox="0 0 120 120" style="transform:rotate(-90deg);flex-shrink:0;">
          ${circles}
        </svg>
        <div style="flex:1;display:flex;flex-direction:column;gap:6px;">
          ${items
            .map(
              (item, idx) => `
              <div style="display:flex;align-items:center;justify-content:space-between;font-size:12.5px;">
                <span style="display:flex;align-items:center;gap:7px;">
                  <span style="width:10px;height:10px;border-radius:3px;background:${palette[idx % palette.length]};display:inline-block;"></span>
                  ${esc(item.label)}
                </span>
                <strong>${item.value}</strong>
              </div>`
            )
            .join("")}
        </div>
      </div>`;
  }

  function renderPreviewModal(doc) {
    const previewUrl = NyayAPI.authedUrl(`/api/documents/${doc.id}/preview`);
    const dlUrl = NyayAPI.authedUrl(`/api/documents/${doc.id}/download`);
    const mime = (doc.mime_type || "").toLowerCase();
    const fname = (doc.filename || "").toLowerCase();
    let viewer = "";
    if (mime.includes("pdf") || fname.endsWith(".pdf")) {
      viewer = `<iframe src="${previewUrl}" style="width:100%;height:420px;border:1px solid #dce3ee;border-radius:8px;"></iframe>`;
    } else if (mime.startsWith("image/") || /\.(png|jpe?g|webp)$/.test(fname)) {
      viewer = `<img src="${previewUrl}" alt="${esc(doc.filename)}" style="max-width:100%;max-height:420px;border-radius:8px;border:1px solid #dce3ee;" />`;
    } else {
      viewer = `<pre style="background:#f8fafc;padding:14px;border-radius:8px;border:1px solid #dce3ee;max-height:360px;overflow:auto;white-space:pre-wrap;font-size:12.5px;">${esc(doc.extracted_text || "No preview text available.")}</pre>`;
    }

    const ents = doc.extracted_entities || {};
    openModal(
      `Document Preview: ${doc.filename}`,
      `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px;">
        <div>
          <span class="badge badge-navy">${esc(doc.category)}</span>
          <span style="font-size:12px;color:#52627a;margin-left:8px;">SHA-256: <code>${esc((doc.sha256_checksum || "").slice(0, 16))}...</code></span>
        </div>
        <a class="btn btn-gold btn-sm" href="${dlUrl}" target="_blank">⬇ Download Original</a>
      </div>
      ${viewer}
      ${doc.ai_summary ? `<div class="notice-box info" style="margin-top:12px;">${renderMarkdownLite(doc.ai_summary)}</div>` : ""}
      <div style="margin-top:12px;font-size:12px;color:#52627a;">
        <strong>OCR / Extracted Entities:</strong>
        Sections: ${esc((ents.sections || []).join(", ") || "None")} |
        Dates: ${esc((ents.dates || []).join(", ") || "None")} |
        CNRs: ${esc((ents.cnr_numbers || []).join(", ") || "None")}
      </div>`
    );
  }

  return {
    esc,
    renderMarkdownLite,
    logoSVG,
    statusBadge,
    toast,
    openModal,
    closeModal,
    renderBarChart,
    renderDonutChart,
    renderPreviewModal,
  };
})();
