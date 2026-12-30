import React from "react";

const SCORER_LABEL = "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented.";

const TABS = [
  { id: "simulate", label: "Simulate" },
  { id: "incidents", label: "Incidents" },
  { id: "overview", label: "Overview" },
];

export default function Layout({ activeTab, onTabChange, children }) {
  return (
    <div className="app-shell">
      <div className="notice-banner" role="note">
        <strong>NOTICE:</strong> {SCORER_LABEL} &nbsp;|&nbsp; All users and events are demo data.
      </div>

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark">PhantomAI</span>
            <span className="brand-sub">Data Leakage Prevention &mdash; First Review Demo</span>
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
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="main-content">{children}</main>

      <footer className="footer">
        <span>{SCORER_LABEL}</span>
        <span>Pipeline: Activity &rarr; Scorer (0&ndash;1) &rarr; Mamdani Fuzzy Engine (0&ndash;100) &rarr; Allow / Warn / Hold / Block</span>
      </footer>
    </div>
  );
}
