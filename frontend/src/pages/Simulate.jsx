import React, { useEffect, useState } from "react";
import { analyzeActivity } from "../api.js";
import ActionBadge from "../components/ActionBadge.jsx";

const FIELD_META = [
  { key: "logins", label: "Logins" },
  { key: "after_hours_logins", label: "After-hours logins" },
  { key: "usb_connects", label: "USB connects" },
  { key: "files_copied", label: "Files copied" },
  { key: "external_emails", label: "External emails" },
  { key: "uploads", label: "Uploads" },
];

const EMPTY_ACTIVITY = {
  logins: 2,
  after_hours_logins: 0,
  usb_connects: 0,
  files_copied: 5,
  external_emails: 2,
  uploads: 1,
};

const PRESET_ORDER = ["normal", "mildly_unusual", "suspicious", "severe"];

export default function Simulate({
  users,
  sensitivityOptions,
  destinationOptions,
  presets,
  loadingUsers,
  usersError,
  onAnalyzed,
}) {
  const [userId, setUserId] = useState("");
  const [activity, setActivity] = useState(EMPTY_ACTIVITY);
  const [sensitivity, setSensitivity] = useState("Internal");
  const [destination, setDestination] = useState("Approved storage");
  const [activePreset, setActivePreset] = useState("normal");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (users.length > 0 && !userId) {
      setUserId(users[0].id);
    }
  }, [users, userId]);

  const selectedUser = users.find((u) => u.id === userId) || null;

  function applyPreset(key) {
    const preset = presets[key];
    if (!preset) return;
    setActivePreset(key);
    setActivity({ ...preset.activity });
    setSensitivity(preset.sensitivity);
    setDestination(preset.destination);
    setError("");
  }

  function handleFieldChange(key, raw) {
    const num = raw === "" ? 0 : Math.max(0, parseInt(raw, 10) || 0);
    setActivePreset("");
    setActivity((prev) => ({ ...prev, [key]: num }));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!userId) return;
    setSubmitting(true);
    setError("");
    setResult(null);
    try {
      const incident = await analyzeActivity({
        user_id: userId,
        activity,
        sensitivity,
        destination,
      });
      setResult(incident);
      if (onAnalyzed) onAnalyzed(incident);
    } catch (err) {
      setError(err.message || "Failed to analyze activity.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loadingUsers) {
    return <div className="panel state-box">Loading demo users and baselines&hellip;</div>;
  }

  if (usersError) {
    return (
      <div className="panel state-box error-box" role="alert">
        <strong>Error loading backend data:</strong> {usersError}
      </div>
    );
  }

  return (
    <div className="simulate-grid">
      <section className="panel">
        <div className="panel-header">
          <h2>Simulate User Activity</h2>
          <p className="muted">
            Select a fictional demo user, load a preset or edit today&rsquo;s counts, then evaluate risk.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="sim-form">
          <div className="form-group">
            <label htmlFor="user-select">Demo User</label>
            <select
              id="user-select"
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} &mdash; {u.role} ({u.department})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <span className="field-label">Preset Scenarios</span>
            <div className="preset-row">
              {PRESET_ORDER.map((key) => {
                const preset = presets[key];
                if (!preset) return null;
                return (
                  <button
                    key={key}
                    type="button"
                    className={`btn btn-secondary ${activePreset === key ? "preset-active" : ""}`}
                    onClick={() => applyPreset(key)}
                    title={preset.description}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="activity-grid">
            {FIELD_META.map(({ key, label }) => (
              <div className="form-group" key={key}>
                <label htmlFor={`field-${key}`}>{label}</label>
                <input
                  id={`field-${key}`}
                  type="number"
                  min="0"
                  step="1"
                  value={activity[key]}
                  onChange={(e) => handleFieldChange(key, e.target.value)}
                />
              </div>
            ))}
          </div>

          <div className="two-col">
            <div className="form-group">
              <label htmlFor="sensitivity-select">Data Sensitivity</label>
              <select
                id="sensitivity-select"
                value={sensitivity}
                onChange={(e) => setSensitivity(e.target.value)}
              >
                {Object.entries(sensitivityOptions).map(([label, val]) => (
                  <option key={label} value={label}>
                    {label} ({val.toFixed(2)})
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="destination-select">Destination (Trust)</label>
              <select
                id="destination-select"
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
              >
                {Object.entries(destinationOptions).map(([label, val]) => (
                  <option key={label} value={label}>
                    {label} (trust {val.toFixed(2)})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Analyzing..." : "Run Analysis"}
            </button>
          </div>
        </form>

        {selectedUser && (
          <div className="baseline-section">
            <h3>{selectedUser.name}&rsquo;s 5-Day Normal Baseline</h3>
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>Day</th>
                    <th>Logins</th>
                    <th>After-hrs</th>
                    <th>USB</th>
                    <th>Files</th>
                    <th>Ext. Emails</th>
                    <th>Uploads</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedUser.history.map((row) => (
                    <tr key={row.day}>
                      <td>{row.day}</td>
                      <td>{row.logins}</td>
                      <td>{row.after_hours_logins}</td>
                      <td>{row.usb_connects}</td>
                      <td>{row.files_copied}</td>
                      <td>{row.external_emails}</td>
                      <td>{row.uploads}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      <section className="panel result-panel">
        <div className="panel-header">
          <h2>Analysis Result</h2>
          <p className="muted">
            The scorer estimates behavior deviation only; the fuzzy engine determines risk and action.
          </p>
        </div>

        {submitting && (
          <div className="state-box">
            Scoring behavior and evaluating 27 Mamdani fuzzy rules&hellip;
          </div>
        )}

        {!submitting && error && (
          <div className="state-box error-box" role="alert">
            <strong>Scoring Error:</strong>
            <p>{error}</p>
          </div>
        )}

        {!submitting && !error && !result && (
          <div className="state-box">
            No simulation run yet. Choose a preset or enter counts, then click <strong>Run Analysis</strong>.
          </div>
        )}

        {!submitting && !error && result && (
          <div className="result-content">
            <div className="result-top">
              <div>
                <div className="meta-label">Action</div>
                <ActionBadge action={result.action} />
              </div>
              <div className="source-tag">
                Source: <strong>{result.source}</strong>
              </div>
            </div>

            <div className="score-grid">
              <div className="score-box">
                <span className="meta-label">Anomaly Score (0&ndash;1)</span>
                <span className="score-value">{result.anomaly.toFixed(2)}</span>
                <span className="score-hint">From behavioral scorer</span>
              </div>
              <div className="score-box">
                <span className="meta-label">Fuzzy Risk (0&ndash;100)</span>
                <span className="score-value">{result.risk.toFixed(1)}</span>
                <span className="score-hint">Mamdani centroid output</span>
              </div>
            </div>

            <div className="meter-block">
              <div className="meter-track" aria-label={`Risk score ${result.risk} out of 100`}>
                <div
                  className={`meter-fill fill-${result.action.toLowerCase()}`}
                  style={{ width: `${Math.min(100, Math.max(0, result.risk))}%` }}
                />
              </div>
              <div className="meter-scale">
                <span>0 Allow</span>
                <span>30 Warn</span>
                <span>50 Hold</span>
                <span>75 Block</span>
                <span>100</span>
              </div>
            </div>

            <div className="context-strip">
              <div>
                <span className="meta-label">User</span>
                <strong>{result.user_name}</strong>
              </div>
              <div>
                <span className="meta-label">Sensitivity</span>
                <strong>
                  {result.sensitivity} ({result.sensitivity_value.toFixed(2)})
                </strong>
              </div>
              <div>
                <span className="meta-label">Destination</span>
                <strong>
                  {result.destination} (trust {result.trust_value.toFixed(2)})
                </strong>
              </div>
            </div>

            <div className="reasons-box">
              <h3>Scorer Reasons (up to 3)</h3>
              <ul>
                {result.reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </div>

            <div className="incident-id-note">
              Saved as incident <code>{result.id}</code> (Review status: {result.review_status}).
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
