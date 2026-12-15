/**
 * NyayAI REST API Client with JWT Bearer Token & Auto-Session Handling
 */
window.NyayAPI = (() => {
  const TOKEN_KEY = "nyayai_token";
  const USER_KEY = "nyayai_user";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }
  function setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }
  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }
  function getStoredUser() {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  }

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
      headers.set("Content-Type", "application/json");
    }
    const resp = await fetch(path, { ...options, headers });
    if (resp.status === 401 && !path.includes("/api/auth/login")) {
      clearSession();
      window.dispatchEvent(new Event("nyayai:unauthorized"));
      throw new Error("Session expired. Please log in again.");
    }
    const contentType = resp.headers.get("content-type") || "";
    if (!resp.ok) {
      let msg = `Request failed (${resp.status})`;
      if (contentType.includes("application/json")) {
        const data = await resp.json();
        msg = data.detail || msg;
      }
      throw new Error(msg);
    }
    if (contentType.includes("application/json")) {
      return resp.json();
    }
    return resp;
  }

  function authedUrl(path) {
    const token = getToken();
    const sep = path.includes("?") ? "&" : "?";
    return `${path}${sep}token=${encodeURIComponent(token || "")}`;
  }

  return {
    getToken,
    setSession,
    clearSession,
    getStoredUser,
    request,
    authedUrl,
    get: (p) => request(p),
    post: (p, body) => request(p, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body || {}) }),
    put: (p, body) => request(p, { method: "PUT", body: JSON.stringify(body || {}) }),
    patch: (p, body) => request(p, { method: "PATCH", body: JSON.stringify(body || {}) }),
    del: (p) => request(p, { method: "DELETE" }),
  };
})();
