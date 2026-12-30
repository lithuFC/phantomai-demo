import React, { useCallback, useEffect, useState } from "react";
import {
  acknowledgeAlert,
  acknowledgeAllAlerts,
  fetchAlerts,
  fetchFeedEvents,
  startAutoFeed,
  startMonitor,
  stepMonitor,
  stopAutoFeed,
  stopMonitor,
} from "../api.js";
import ActionBadge from "../components/ActionBadge.jsx";

const USER_NAMES = {
  u1: "Asha Rao",
  u2: "Vikram Nair",
  u3: "Meera Kulkarni",
  u4: "Rohan Desai",
};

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
  const [feedCount, setFeedCount] = useState(10);
  const [feedInterval, setFeedInterval] = useState(2);
  const [filterMode, setFilterMode] = useState("unread");
  const [alerts, setAlerts] = useState([]);
  const [feedEvents, setFeedEvents] = useState([]);
  const [feedCounts, setFeedCounts] = useState({ pending: 0, processed: 0, error: 0, total: 0 });
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState("");
  const [error, setError] = useState("");

  const isWatching = Boolean(monitorStatus?.watcher_running ?? monitorStatus?.running);
  const isFeeding = Boolean(monitorStatus?.feeder_running);

  const loadData = useCallback(async () => {
    try {
      const ackParam = filterMode === "unread" ? false : undefined;
      const [alertRes, feedRes] = await Promise.all([
        fetchAlerts(ackParam),
        fetchFeedEvents(undefined, 25),
      ]);
      setAlerts(alertRes.alerts || []);
      setFeedEvents(feedRes.events || []);
      setFeedCounts(feedRes.counts || { pending: 0, processed: 0, error: 0, total: 0 });
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load database feed data.");
    } finally {
      setLoading(false);
    }
  }, [filterMode]);

  useEffect(() => {
    loadData();
  }, [loadData, refreshToken]);

  async function handleRunAutoFeed() {
    setBusyAction("auto-feed");
    setError("");
    try {
      await startAutoFeed(feedCount, feedInterval);
      await onRefreshAll();
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to start auto-feed.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleStopAutoFeed() {
    setBusyAction("stop-feed");
    setError("");
    try {
      await stopAutoFeed();
      await onRefreshAll();
    } catch (err) {
      setError(err.message || "Failed to stop auto-feed.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleToggleWatcher() {
    setBusyAction("watcher");
    setError("");
    try {
      if (isWatching) {
        await stopMonitor();
      } else {
        await startMonitor(1.0);
      }
      await onRefreshAll();
    } catch (err) {
      setError(err.message || "Failed to toggle DB watcher.");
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
      setError(err.message || "Failed to enqueue/process event.");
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
            <h2>SQLite Database Feed Watcher &amp; Early-Warning Notifier</h2>
            <p className="muted">
              No database keys needed &mdash; backed by local SQLite (<code>backend/data/phantomai.db</code>).
              A producer inserts real <strong>PENDING</strong> rows into <code>activity_events</code>; the
              watcher independently detects, scores, raises early warnings, and marks them <strong>PROCESSED</strong>.
            </p>
          </div>
          <span className={`monitor-pill ${isWatching ? "pill-live" : "pill-paused"}`}>
            {isWatching ? "WATCHING DB" : "WATCHER PAUSED"}
          </span>
        </div>

        <div className="monitor-controls">
          <div className="control-cluster">
            {isFeeding ? (
              <button
                type="button"
                className="btn btn-reject"
                disabled={busyAction === "stop-feed"}
                onClick={handleStopAutoFeed}
              >
                {busyAction === "stop-feed"
                  ? "Stopping..."
                  : `Stop Feed (${monitorStatus?.feeder_written ?? 0}/${monitorStatus?.feeder_target ?? feedCount})`}
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === "auto-feed"}
                onClick={handleRunAutoFeed}
              >
                {busyAction === "auto-feed"
                  ? "Starting Feed..."
                  : `Auto-Run ${feedCount}-Count DB Feed`}
              </button>
            )}

            <label className="inline-label" htmlFor="feed-count">
              Counts:
              <input
                id="feed-count"
                type="number"
                min="1"
                max="100"
                className="num-sm"
                value={feedCount}
                onChange={(e) => setFeedCount(Math.max(1, Math.min(100, Number(e.target.value) || 10)))}
                disabled={isFeeding}
              />
            </label>

            <label className="inline-label" htmlFor="feed-interval">
              Every:
              <select
                id="feed-interval"
                value={feedInterval}
                onChange={(e) => setFeedInterval(Number(e.target.value))}
                disabled={isFeeding}
              >
                <option value={1}>1s</option>
                <option value={2}>2s</option>
                <option value={3}>3s</option>
                <option value={5}>5s</option>
              </select>
            </label>

            <button
              type="button"
              className="btn btn-secondary"
              disabled={busyAction === "watcher"}
              onClick={handleToggleWatcher}
            >
              {isWatching ? "Pause Watcher" : "Start Watcher"}
            </button>

            <button
              type="button"
              className="btn btn-secondary"
              disabled={busyAction === "step"}
              onClick={handleStepOnce}
            >
              {busyAction === "step" ? "Processing..." : "Insert & Process 1"}
            </button>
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
            <span className="meta-label">DB Rows Written (Auto-Feed)</span>
            <strong>
              {isFeeding
                ? `${monitorStatus?.feeder_written ?? 0} / ${monitorStatus?.feeder_target ?? feedCount}`
                : `${feedCounts.total} total`}
            </strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Queue: Pending / Processed / Error</span>
            <strong>
              {feedCounts.pending} / {feedCounts.processed} / {feedCounts.error}
            </strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Unread Alerts</span>
            <strong>{unreadCount}</strong>
          </div>
          <div className="stat-box">
            <span className="meta-label">Last Processed</span>
            <strong>{formatTime(monitorStatus?.last_event_at)}</strong>
          </div>
        </div>

        <div className="cli-hint">
          <strong>External writer test (optional):</strong> Run{" "}
          <code>python feed_writer.py --count 10 --interval 2</code> inside <code>backend/</code> while{" "}
          <strong>Start Watcher</strong> is on &mdash; PhantomAI automatically catches rows written directly to SQLite.
        </div>

        {(error || monitorStatus?.last_error) && (
          <div className="state-box error-box mt-12" role="alert">
            <strong>Watcher Error:</strong> {error || monitorStatus?.last_error}
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-header row-between">
          <div>
            <h2>Early-Warning Alerts ({unreadCount} unread)</h2>
            <p className="muted">
              Escalating alerts fire on +15 risk jumps or 3 rising events <em>before</em> Block (75).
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
              ? "No unread alerts. Click Auto-Run 10-Count DB Feed to test the live queue."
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
          <h2>SQLite Feed Queue (<code>activity_events</code> &mdash; Latest 25 Rows)</h2>
          <p className="muted">
            Every row moves from <strong>PENDING</strong> &rarr; <strong>PROCESSED</strong> as the watcher picks it up from the database.
          </p>
        </div>

        {feedEvents.length === 0 ? (
          <div className="state-box">No rows in SQLite <code>activity_events</code> yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>DB #</th>
                  <th>Created</th>
                  <th>Source</th>
                  <th>User</th>
                  <th>Logins / After-hrs / USB / Files / Ext / Up</th>
                  <th>Sensitivity &rarr; Destination</th>
                  <th>Status</th>
                  <th>Incident ID</th>
                </tr>
              </thead>
              <tbody>
                {feedEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td>
                      <code>#{ev.id}</code>
                    </td>
                    <td className="nowrap">{formatTime(ev.created_at)}</td>
                    <td>
                      <span className="origin-tag">{ev.source_tag}</span>
                    </td>
                    <td>{USER_NAMES[ev.user_id] || ev.user_id}</td>
                    <td className="nowrap">
                      {ev.activity.logins} / {ev.activity.after_hours_logins} /{" "}
                      {ev.activity.usb_connects} / {ev.activity.files_copied} /{" "}
                      {ev.activity.external_emails} / {ev.activity.uploads}
                    </td>
                    <td>
                      {ev.sensitivity} &rarr; {ev.destination}
                    </td>
                    <td>
                      <span className={`db-status db-${(ev.status || "").toLowerCase()}`}>
                        {ev.status}
                      </span>
                    </td>
                    <td>{ev.incident_id ? <code>{ev.incident_id}</code> : <span className="muted">&mdash;</span>}</td>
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
