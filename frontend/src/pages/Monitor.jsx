import React, { useCallback, useEffect, useState } from "react";
import {
  acknowledgeAlert,
  acknowledgeAllAlerts,
  fetchAlerts,
  fetchIncidents,
  startMonitor,
  stepMonitor,
  stopMonitor,
} from "../api.js";
import ActionBadge from "../components/ActionBadge.jsx";

const INTERVAL_OPTIONS = [3, 6, 10, 20];

function formatTime(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleTimeString();
  } catch {
    return iso;
  }
}

export default function Monitor({
  monitorStatus,
  refreshToken,
  desktopNotify,
  onToggleDesktopNotify,
  onRefreshAll,
}) {
  const [intervalSeconds, setIntervalSeconds] = useState(
    monitorStatus?.interval_seconds || 6
  );
  const [filterMode, setFilterMode] = useState("unread");
  const [alerts, setAlerts] = useState([]);
  const [recentEvents, setRecentEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState("");
  const [error, setError] = useState("");

  const isRunning = Boolean(monitorStatus?.running);

  const loadData = useCallback(async () => {
    try {
      const ackParam = filterMode === "unread" ? false : undefined;
      const [alertRes, incRes] = await Promise.all([
        fetchAlerts(ackParam),
        fetchIncidents("All"),
      ]);
      setAlerts(alertRes.alerts || []);
      const monitored = (incRes.incidents || []).slice(0, 12);
      setRecentEvents(monitored);
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load monitor data.");
    } finally {
      setLoading(false);
    }
  }, [filterMode]);

  useEffect(() => {
    loadData();
  }, [loadData, refreshToken]);

  async function handleStart() {
    setBusyAction("start");
    setError("");
    try {
      await startMonitor(intervalSeconds);
      await onRefreshAll();
    } catch (err) {
      setError(err.message || "Failed to start monitor.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleStop() {
    setBusyAction("stop");
    setError("");
    try {
      await stopMonitor();
      await onRefreshAll();
    } catch (err) {
      setError(err.message || "Failed to pause monitor.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleStepOnce() {
    setBusyAction("step");
    setError("");
    try {
      await stepMonitor();
      await onRefreshAll();
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to run monitoring check.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleAck(id) {
    setBusyAction(id);
    setError("");
    try {
      await acknowledgeAlert(id);
      await onRefreshAll();
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to acknowledge alert.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleAckAll() {
    setBusyAction("ack-all");
    setError("");
    try {
      await acknowledgeAllAlerts();
      await onRefreshAll();
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to acknowledge all alerts.");
    } finally {
      setBusyAction("");
    }
  }

  const unreadCount = monitorStatus?.unread_alerts ?? 0;

  return (
    <div className="overview-stack">
      <section className="panel">
        <div className="panel-header row-between">
          <div>
            <h2>Automatic Activity Monitor &amp; Early-Warning Notifier</h2>
            <p className="muted">
              Continuously evaluates a simulated demo activity stream and flags{" "}
              <strong>Escalating Trends</strong>, <strong>Hold</strong>, and{" "}
              <strong>Block</strong> risks before data exfiltration happens.
            </p>
          </div>
          <span className={`monitor-pill ${isRunning ? "pill-live" : "pill-paused"}`}>
            {isRunning ? "RUNNING" : "PAUSED"}
          </span>
        </div>

        <div className="monitor-controls">
          <div className="control-cluster">
            {isRunning ? (
              <button
                type="button"
                className="btn btn-reject"
                disabled={busyAction === "stop"}
                onClick={handleStop}
              >
                {busyAction === "stop" ? "Pausing..." : "Pause Monitoring"}
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === "start"}
                onClick={handleStart}
              >
                {busyAction === "start" ? "Starting..." : "Start Auto-Monitor"}
              </button>
            )}

            <button
              type="button"
              className="btn btn-secondary"
              disabled={busyAction === "step"}
              onClick={handleStepOnce}
            >
              {busyAction === "step" ? "Checking..." : "Check One Event Now"}
            </button>

            <label className="inline-label" htmlFor="interval-select">
              Interval:
              <select
                id="interval-select"
                value={intervalSeconds}
                onChange={(e) => setIntervalSeconds(Number(e.target.value))}
                disabled={isRunning}
              >
                {INTERVAL_OPTIONS.map((sec) => (
                  <option key={sec} value={sec}>
                    Every {sec}s
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="control-cluster">
            <button
              type="button"
              className={`btn btn-secondary ${desktopNotify ? "preset-active" : ""}`}
              onClick={onToggleDesktopNotify}
            >
              {desktopNotify ? "Browser Popups: ON" : "Enable Browser Popups"}
            </button>
          </div>
        </div>

        <div className="monitor-stats">
          <div className="stat-box">
            <span className="meta-label">Events Checked</span>
            <strong>{monitorStatus?.events_processed ?? 0}</strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Unread Alerts</span>
            <strong>{unreadCount}</strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Last Check</span>
            <strong>{formatTime(monitorStatus?.last_event_at)}</strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Early-Warning Rule</span>
            <strong>+15 Risk Jump / 3 Rising / Hold / Block</strong>
          </div>
        </div>

        {(error || monitorStatus?.last_error) && (
          <div className="state-box error-box mt-12" role="alert">
            <strong>Monitor Error:</strong> {error || monitorStatus?.last_error}
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-header row-between">
          <div>
            <h2>Early-Warning Alerts ({unreadCount} unread)</h2>
            <p className="muted">
              Escalating alerts fire even before the risk score crosses Block (75).
            </p>
          </div>

          <div className="control-cluster">
            <button
              type="button"
              className={`btn btn-secondary ${filterMode === "unread" ? "preset-active" : ""}`}
              onClick={() => setFilterMode("unread")}
            >
              Unread
            </button>
            <button
              type="button"
              className={`btn btn-secondary ${filterMode === "all" ? "preset-active" : ""}`}
              onClick={() => setFilterMode("all")}
            >
              All
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={unreadCount === 0 || busyAction === "ack-all"}
              onClick={handleAckAll}
            >
              Acknowledge All
            </button>
          </div>
        </div>

        {loading ? (
          <div className="state-box">Loading alerts&hellip;</div>
        ) : alerts.length === 0 ? (
          <div className="state-box">
            {filterMode === "unread"
              ? "No unread alerts. Start Auto-Monitor or click Check One Event Now."
              : "No alerts recorded yet."}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Severity</th>
                  <th>User</th>
                  <th>Alert Detail</th>
                  <th>Risk</th>
                  <th>Action</th>
                  <th>Incident</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => (
                  <tr key={alert.id} className={alert.acknowledged ? "row-ack" : ""}>
                    <td className="nowrap">{formatTime(alert.timestamp)}</td>
                    <td>
                      <span className={`severity-badge sev-${(alert.severity || "").toLowerCase()}`}>
                        {alert.severity}
                      </span>
                    </td>
                    <td>
                      <strong>{alert.user_name}</strong>
                    </td>
                    <td>
                      <strong>{alert.title}</strong>
                      <div className="cell-sub">{alert.message}</div>
                    </td>
                    <td className="num">
                      <strong>{Number(alert.risk).toFixed(1)}</strong>
                    </td>
                    <td>
                      <ActionBadge action={alert.action} />
                    </td>
                    <td>
                      <code>{alert.incident_id}</code>
                    </td>
                    <td className="nowrap">
                      {alert.acknowledged ? (
                        <span className="muted">Acknowledged</span>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={busyAction === alert.id}
                          onClick={() => handleAck(alert.id)}
                        >
                          Acknowledge
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-header">
          <h2>Recent Activity Stream (Latest 12 Events)</h2>
          <p className="muted">
            Shows both automatic monitor events and manual simulations scored through the same pipeline.
          </p>
        </div>

        {recentEvents.length === 0 ? (
          <div className="state-box">No events processed yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Origin</th>
                  <th>User</th>
                  <th>Sensitivity</th>
                  <th>Destination</th>
                  <th>Anomaly</th>
                  <th>Risk</th>
                  <th>Action</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {recentEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td className="nowrap">{formatTime(ev.timestamp)}</td>
                    <td>
                      <span className="origin-tag">{ev.origin || "manual"}</span>
                    </td>
                    <td>{ev.user_name}</td>
                    <td>{ev.sensitivity}</td>
                    <td>{ev.destination}</td>
                    <td className="num">{Number(ev.anomaly).toFixed(2)}</td>
                    <td className="num">
                      <strong>{Number(ev.risk).toFixed(1)}</strong>
                    </td>
                    <td>
                      <ActionBadge action={ev.action} />
                    </td>
                    <td className="cell-sub">{ev.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
