/**
 * Thin fetch wrapper around the AETHER-X REST API.
 * The JWT is kept in localStorage and attached to every request.
 */
const BASE_URL = import.meta.env.VITE_API_URL || "/api";
const TOKEN_KEY = "aetherx.token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, { method = "GET", body, headers = {}, raw = false } = {}) {
  const token = getToken();
  const finalHeaders = { ...headers };
  if (token) finalHeaders.Authorization = `Bearer ${token}`;
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders["Content-Type"] = "application/json";
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: finalHeaders,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });

  if (response.status === 401 && !path.startsWith("/auth/login")) {
    setToken(null);
    if (!window.location.pathname.startsWith("/login")) {
      window.location.assign("/login");
    }
  }

  if (raw) {
    if (!response.ok) {
      let detail = response.statusText;
      try {
        detail = (await response.json()).detail ?? detail;
      } catch (_) {
        /* binary response */
      }
      throw new ApiError(detail, response.status, detail);
    }
    return response;
  }

  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const detail = payload?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
        ? detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
        : `Request failed (${response.status})`;
    throw new ApiError(message, response.status, detail);
  }
  return payload;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body }),
  patch: (path, body) => request(path, { method: "PATCH", body }),
  del: (path) => request(path, { method: "DELETE" }),
  upload: (path, formData) => request(path, { method: "POST", body: formData }),
  download: async (path, filename) => {
    const response = await request(path, { raw: true });
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename || "aetherx-export";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};

export const endpoints = {
  register: (payload) => api.post("/auth/register", payload),
  login: (payload) => api.post("/auth/login", payload),
  me: () => api.get("/auth/me"),
  health: () => api.get("/system/health"),
  settings: () => api.get("/system/settings"),

  datasets: () => api.get("/datasets"),
  uploadDataset: (formData) => api.upload("/datasets/upload", formData),
  dataset: (id) => api.get(`/datasets/${id}`),
  datasetAnalysis: (id) => api.get(`/datasets/${id}/analysis`),
  datasetPreview: (id, limit = 25) => api.get(`/datasets/${id}/preview?limit=${limit}`),
  updateDataset: (id, payload) => api.patch(`/datasets/${id}`, payload),
  deleteDataset: (id) => api.del(`/datasets/${id}`),

  trainingOptions: () => api.get("/training/options"),
  startTraining: (payload) => api.post("/training/start", payload),
  experiments: () => api.get("/training"),
  experimentStatus: (id) => api.get(`/training/${id}/status`),
  experimentResults: (id) => api.get(`/training/${id}/results`),

  models: () => api.get("/models"),
  model: (id) => api.get(`/models/${id}`),
  modelVersions: (id) => api.get(`/models/${id}/versions`),
  modelVersion: (id) => api.get(`/models/versions/${id}`),
  compareVersions: (versionIds) => api.post("/models/compare", { version_ids: versionIds }),

  deployments: () => api.get("/deployments"),
  deploymentStatus: () => api.get("/deployments/status"),
  createDeployment: (payload) => api.post("/deployments", payload),
  activateDeployment: (id) => api.post(`/deployments/${id}/activate`),
  rollbackDeployment: (id) => api.post(`/deployments/${id}/rollback`),

  predict: (payload) => api.post("/predict", payload),
  feedback: (items) => api.post("/predict/feedback", { items }),

  overview: () => api.get("/monitoring/overview"),
  metrics: (hours = 24) => api.get(`/monitoring/metrics?hours=${hours}`),
  windows: () => api.get("/monitoring/windows"),
  driftHistory: () => api.get("/monitoring/drift"),
  runDrift: (payload) => api.post("/monitoring/drift/run", payload),

  incidents: (status) => api.get(status ? `/incidents?status=${status}` : "/incidents"),
  incident: (id) => api.get(`/incidents/${id}`),
  updateIncident: (id, payload) => api.patch(`/incidents/${id}`, payload),
  evaluateIncidents: () => api.post("/incidents/evaluate"),
  incidentNarrative: (id) => api.get(`/incidents/${id}/narrative`),

  recommendRetraining: (payload) => api.post("/retraining/recommend", payload),
  startRetraining: (payload) => api.post("/retraining/start", payload),
  retrainingHistory: () => api.get("/retraining/history"),
  retrainingRun: (id) => api.get(`/retraining/${id}`),
  retrainingDecision: (id, payload) => api.post(`/retraining/${id}/decision`, payload),

  reports: () => api.get("/reports"),
  reportPreview: (id) => api.get(`/reports/${id}`),
  exportReport: (id, format) => api.download(`/reports/${id}/export?format=${format}`, `${id}.${format}`),
};
