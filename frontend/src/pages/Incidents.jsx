import React, { useCallback, useEffect, useState } from "react";
import { approveIncident, fetchIncidents, rejectIncident } from "../api.js";
import ActionBadge from "../components/ActionBadge.jsx";

const FILTERS = ["All", "Allow", "Warn", "Hold", "Block"];

function formatTime(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export default function Incidents({ refreshToken, onDecisionChange }) {
  const [filter, setFilter] = useState("All");
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchIncidents(filter);
      setIncidents(data.incidents || []);
    } catch (err) {
      setError(err.message || "Failed to load incidents.");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  async function handleDecision(id, type) {
    setBusyId(id);
    setError("");
    try {
      const updated =
        type === "approve" ? await approveIncident(id) : await rejectIncident(id);
      setIncidents((prev) => prev.map((inc) => (inc.id === id ? updated : inc)));
      if (onDecisionChange) onDecisionChange(updated);
    } catch (err) {
      setError(err.message || `Failed to ${type} incident.`);
    } finally {
      setBusyId("");
    }
  }

  return (
    <section className="panel">
      <div className="panel-header row-between">
        <div>
          <h2>Incidents Log</h2>
          <p className="muted">
            Filter demo events by action. Only <strong>Hold</strong> incidents support Approve / Reject review.
          </p>
        </div>

        <div className="filter-bar" role="group" aria-label="Filter incidents by action">
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              className={`btn btn-secondary ${filter === f ? "preset-active" : ""}`}
              onClick={() => setFilter(f)}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="state-box error-box" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {loading ? (
        <div className="state-box">Loading incidents&hellip;</div>
      ) : incidents.length === 0 ? (
        <div className="state-box">
          No incidents found{filter !== "All" ? ` with action "${filter}"` : ""}. Run a simulation to create events.
        </div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Time</th>
                <th>User</th>
                <th>Sensitivity</th>
                <th>Destination</th>
                <th>Anomaly</th>
                <th>Risk</th>
                <th>Action</th>
                <th>Source</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((inc) => (
                <tr key={inc.id}>
                  <td>
                    <code>{inc.id}</code>
                  </td>
                  <td className="nowrap">{formatTime(inc.timestamp)}</td>
                  <td>
                    <strong>{inc.user_name}</strong>
                    <div className="cell-sub">{inc.department}</div>
                  </td>
                  <td>{inc.sensitivity}</td>
                  <td>{inc.destination}</td>
                  <td className="num">{inc.anomaly.toFixed(2)}</td>
                  <td className="num">
                    <strong>{inc.risk.toFixed(1)}</strong>
                  </td>
                  <td>
                    <ActionBadge action={inc.action} />
                  </td>
                  <td className="cell-sub">{inc.source}</td>
                  <td className="review-cell">
                    {inc.action === "Hold" ? (
                      <div className="review-controls">
                        <span className={`review-status status-${inc.review_status.toLowerCase()}`}>
                          {inc.review_status}
                        </span>
                        <div className="review-buttons">
                          <button
                            type="button"
                            className="btn btn-sm btn-approve"
                            disabled={busyId === inc.id || inc.review_status === "Approved"}
                            onClick={() => handleDecision(inc.id, "approve")}
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            className="btn btn-sm btn-reject"
                            disabled={busyId === inc.id || inc.review_status === "Rejected"}
                            onClick={() => handleDecision(inc.id, "reject")}
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    ) : (
                      <span className="muted">&mdash;</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
