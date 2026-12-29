"use strict";

/* /api is proxied to the independently deployed backend by Vercel (or the local proxy). */
(() => {
  const settings = Object.freeze({
    mode: "api",
    baseURL: `${window.location.origin}/api`,
    timeoutMs: 60000,
    ...window.BranchWiseAPIConfig
  });

  class APIError extends Error {
    constructor(message, status, details = null) {
      super(window.BWUI?.label(message) || message);
      this.name = "BranchWiseAPIError";
      this.status = status;
      this.details = details;
    }
  }

  function readCookie(name) {
    const prefix = `${encodeURIComponent(name)}=`;
    return document.cookie.split(";").map((cookie) => cookie.trim()).find((cookie) => cookie.startsWith(prefix))?.slice(prefix.length) || "";
  }

  function urlFor(path, params = null) {
    if (!path.startsWith("/")) throw new TypeError("API path must start with /");
    const url = new URL(`${settings.baseURL.replace(/\/$/, "")}${path}`);
    for (const [key, value] of Object.entries(params || {})) {
      if (value !== null && value !== undefined && value !== "") url.searchParams.set(key, String(value));
    }
    return url;
  }

  async function request(method, path, { params, body, headers = {}, signal } = {}) {
    if (settings.mode !== "api") {
      throw new APIError("Backend API is not enabled. No data was saved.", 0);
    }
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), settings.timeoutMs);
    if (signal) signal.addEventListener("abort", () => controller.abort(), { once: true });
    const csrf = readCookie("branchwise_csrf");
    const opts = {
      method, credentials: "include", signal: controller.signal,
      headers: { Accept: "application/json", ...(body !== undefined && !(body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...(csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}), ...headers }
    };
    if (body !== undefined) opts.body = body instanceof FormData ? body : JSON.stringify(body);
    try {
      const response = await fetch(urlFor(path, params), opts);
      const contentType = response.headers.get("content-type") || "";
      const value = response.status === 204 ? null : contentType.includes("json") ? await response.json() : await response.text();
      if (!response.ok) {
        const message = typeof value === "object" && value !== null ? (value.message || value.error?.message || value.error || (value.errors && JSON.stringify(value.errors)) || response.statusText) : value || response.statusText;
        throw new APIError(String(message), response.status, value);
      }
      return value;
    } catch (error) {
      if (error instanceof APIError) throw error;
      if (controller.signal.aborted) throw new APIError("Request cancelled or timed out.", 0);
      throw new APIError("Cannot reach the backend. Verify API base URL and CORS configuration.", 0, error.message);
    } finally { clearTimeout(timeout); }
  }

  const api = {
    config: settings,
    APIError,
    request,
    get: (path, params) => request("GET", path, { params }),
    post: (path, body) => request("POST", path, { body }),
    put: (path, body) => request("PUT", path, { body }),
    patch: (path, body) => request("PATCH", path, { body }),
    remove: (path) => request("DELETE", path),
    // API endpoint helpers.
    auth: {
      register: (payload) => api.post("/auth/register", payload),
      login: (payload) => api.post("/auth/login", payload),
      logout: () => api.post("/auth/logout", {}),
      me: () => api.get("/users/me")
    },
    users: { list: (filters) => api.get("/users", filters), create: (payload) => api.post("/users", payload) },
    branches: { list: () => api.get("/branches"), create: (payload) => api.post("/branches", payload), update: (id, payload) => api.patch(`/branches/${encodeURIComponent(id)}`, payload) },
    products: { list: (filters) => api.get("/products", filters), create: (payload) => api.post("/products", payload),
      update: (id, payload) => api.patch(`/products/${encodeURIComponent(id)}`, payload) },
    sales: { create: (payload) => api.post("/sales", payload), list: (filters) => api.get("/sales", filters), requestCancellation: (id, payload) => api.post(`/sales/${encodeURIComponent(id)}/cancellation-requests`, payload) },
    returns: { list: (filters) => api.get("/returns", filters), create: (payload) => api.post("/returns", payload) },
    suppliers: { list: () => api.get("/suppliers"), create: (payload) => api.post("/suppliers", payload) },
    purchases: { list: (filters) => api.get("/purchase-orders", filters), create: (payload) => api.post("/purchase-orders", payload), receive: (id, payload) => api.post(`/purchase-orders/${encodeURIComponent(id)}/receipts`, payload) },
    transfers: { list: (filters) => api.get("/stock-transfers", filters), create: (payload) => api.post("/stock-transfers", payload) },
    dashboard: { summary: (filters) => api.get("/dashboard", filters) },
    ai: { forecast: (filters) => api.get("/ai/forecasts", filters), replenishment: (filters) => api.get("/ai/recommendations", filters), ask: (payload) => api.post("/ai/assistant", payload), decisions: (filters) => api.get("/ai/decisions", filters) },
    reports: { list: (filters) => api.get("/reports/details", filters) }
  };
  Object.freeze(api);
  window.BranchWiseAPI = api;
})();
