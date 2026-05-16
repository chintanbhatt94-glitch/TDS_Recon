import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000/api/v1";

export const api = axios.create({ baseURL: API_BASE });

// Attach JWT on every request
api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem("access_token");
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

// On 401 → clear token & redirect
api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401) {
      localStorage.removeItem("access_token");
      if (!window.location.pathname.startsWith("/login")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);

export const auth = {
  login: async (email, password) => {
    const form = new URLSearchParams();
    form.append("username", email);
    form.append("password", password);
    const { data } = await api.post("/auth/login", form);
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("refresh_token", data.refresh_token);
    localStorage.setItem("user", JSON.stringify(data.user));
    return data;
  },
  logout: () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
  },
  currentUser: () => {
    try { return JSON.parse(localStorage.getItem("user")); } catch { return null; }
  },
};

export const clients = {
  list: () => api.get("/clients").then((r) => r.data),
  create: (payload) => api.post("/clients", payload).then((r) => r.data),
  get: (id) => api.get(`/clients/${id}`).then((r) => r.data),
  update: (id, payload) => api.patch(`/clients/${id}`, payload).then((r) => r.data),
};

export const imports = {
  upload: async (clientId, file) => {
    const fd = new FormData();
    fd.append("file", file);
    const { data } = await api.post(`/clients/${clientId}/imports`, fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },
  list: (clientId) => api.get(`/clients/${clientId}/imports`).then((r) => r.data),
};

export const tdsEntries = {
  list: (clientId, params) =>
    api.get(`/clients/${clientId}/tds-entries`, { params }).then((r) => r.data),
};

export const recon = {
  run: (clientId, quarter) =>
    api.post("/recon/run", { client_id: clientId, fy: "2025-26", quarter }).then((r) => r.data),
  findings: (runId, opts = {}) =>
    api.get(`/recon/runs/${runId}/findings`, { params: opts }).then((r) => r.data),
  resolve: (findingId) => api.post(`/recon/findings/${findingId}/resolve`),
};

export const dashboard = {
  get: () => api.get("/dashboard").then((r) => r.data),
};
