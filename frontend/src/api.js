const API_BASE = import.meta.env.VITE_API_URL || "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!res.ok) {
    const detail = data?.detail || text || `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return data;
}

export function fetchUsers() {
  return request("/users");
}

export function analyzeActivity(payload) {
  return request("/analyze", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchIncidents(action) {
  const qs = action && action !== "All" ? `?action=${encodeURIComponent(action)}` : "";
  return request(`/incidents${qs}`);
}

export function approveIncident(id) {
  return request(`/incidents/${encodeURIComponent(id)}/approve`, { method: "POST" });
}

export function rejectIncident(id) {
  return request(`/incidents/${encodeURIComponent(id)}/reject`, { method: "POST" });
}
