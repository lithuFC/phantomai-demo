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

export function fetchMonitorStatus() {
  return request("/monitor/status");
}

export function startMonitor(intervalSeconds) {
  return request("/monitor/start", {
    method: "POST",
    body: JSON.stringify({ interval_seconds: intervalSeconds }),
  });
}

export function stopMonitor() {
  return request("/monitor/stop", { method: "POST" });
}

export function stepMonitor() {
  return request("/monitor/step", { method: "POST" });
}

export function fetchAlerts(acknowledged) {
  const qs =
    acknowledged === undefined || acknowledged === null
      ? ""
      : `?acknowledged=${acknowledged ? "true" : "false"}`;
  return request(`/alerts${qs}`);
}

export function acknowledgeAlert(id) {
  return request(`/alerts/${encodeURIComponent(id)}/acknowledge`, { method: "POST" });
}

export function acknowledgeAllAlerts() {
  return request("/alerts/acknowledge-all", { method: "POST" });
}

export function fetchFeedEvents(status, limit = 30) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  params.set("limit", String(limit));
  return request(`/feed/events?${params.toString()}`);
}

export function startAutoFeed(count = 10, intervalSeconds = 2) {
  return request("/feed/auto-run", {
    method: "POST",
    body: JSON.stringify({ count, interval_seconds: intervalSeconds }),
  });
}

export function stopAutoFeed() {
  return request("/feed/stop", { method: "POST" });
}
