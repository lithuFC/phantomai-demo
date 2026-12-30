import React from "react";

const SCORER_LABEL = "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented.";

const TABS = [
  { id: "monitor", label: "Monitor & Alerts" },
  { id: "simulate", label: "Simulate" },
  { id: "incidents", label: "Incidents" },
  { id: "overview", label: "Overview" },
];

export default function Layout({
  activeTab,
  onTabChange,
  monitorStatus,
  unreadAlerts,
  latestUnreadAlert,
  onAckAlert,
  children,
}) {
  const isRunning = Boolean(monitorStatus?.running);

  return (
    <div className="app-shell">
      <div className="notice-banner" role="note">
        <strong>NOTICE:</strong> {SCORER_LABEL} &nbsp;|&nbsp; All users and events are demo data.
      </div>

      {latestUnreadAlert && (
        <div
          className={`global-alert-bar severity-bar-${(latestUnreadAlert.severity || "").toLowerCase()}`}
          role="alert"
        >
          <div className="global-alert-text">
            <span className="alert-tag">{latestUnreadAlert.severity}</span>
            <strong>{latestUnreadAlert.title}</strong>
            <span>&mdash; {latestUnreadAlert.message}</span>
            {unreadAlerts > 1 && (
              <span className="alert-more"> (+{unreadAlerts - 1} more unread)</span>
            )}
          </div>
          <div className="global-alert-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onTabChange("monitor")}
            >
              View Alerts
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onAckAlert(latestUnreadAlert.id)}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark">PhantomAI</span>
            <span className={`monitor-pill ${isRunning ? "pill-live" : "pill-paused"}`}>
              {isRunning
                ? monitorStatus.feeder_running
                  ? `FEED ${monitorStatus.feeder_written}/${monitorStatus.feeder_target} + WATCHING DB`
                  : "WATCHING DB"
                : "WATCHER PAUSED"}
            </span>
          </div>

          <nav className="nav-tabs" aria-label="Primary navigation">
            {TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={`nav-tab ${activeTab === tab.id ? "active" : ""}`}
                onClick={() => onTabChange(tab.id)}
              >
                {tab.label}
                {tab.id === "monitor" && unreadAlerts > 0 && (
                  <span className="tab-count">{unreadAlerts}</span>
                )}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="main-content">{children}</main>

      <footer className="footer">
        <span>{SCORER_LABEL}</span>
        <span>
          Pipeline: Activity &rarr; Scorer (0&ndash;1) &rarr; Mamdani Fuzzy Engine (0&ndash;100) &rarr; Early-Warning Alerts &amp; Action
        </span>
      </footer>
    </div>
  );
}
