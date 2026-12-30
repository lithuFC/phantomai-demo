import React, { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchIncidents } from "../api.js";

const ACTION_META = [
  { key: "Allow", color: "#15803d" },
  { key: "Warn", color: "#ca8a04" },
  { key: "Hold", color: "#ea580c" },
  { key: "Block", color: "#dc2626" },
];

const USER_LINE_COLORS = ["#1d4ed8", "#15803d", "#ea580c", "#111827"];

export default function Overview({ users, refreshToken }) {
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedUserId, setSelectedUserId] = useState("all");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const data = await fetchIncidents("All");
        if (active) setIncidents(data.incidents || []);
      } catch (err) {
        if (active) setError(err.message || "Failed to load overview data.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [refreshToken]);

  const counts = useMemo(() => {
    const map = { Allow: 0, Warn: 0, Hold: 0, Block: 0 };
    for (const inc of incidents) {
      if (map[inc.action] !== undefined) {
        map[inc.action] += 1;
      }
    }
    return ACTION_META.map((m) => ({
      action: m.key,
      count: map[m.key],
      color: m.color,
    }));
  }, [incidents]);

  const chronological = useMemo(
    () => [...incidents].sort((a, b) => a.timestamp.localeCompare(b.timestamp)),
    [incidents]
  );

  const lineData = useMemo(() => {
    if (selectedUserId !== "all") {
      return chronological
        .filter((i) => i.user_id === selectedUserId)
        .map((i, idx) => ({
          step: `#${idx + 1}`,
          risk: i.risk,
          action: i.action,
        }));
    }

    return chronological.map((i, idx) => {
      const point = { step: `#${idx + 1}` };
      point[i.user_id] = i.risk;
      return point;
    });
  }, [chronological, selectedUserId]);

  const selectedUser = users.find((u) => u.id === selectedUserId);

  if (loading) {
    return <div className="panel state-box">Loading overview charts&hellip;</div>;
  }

  if (error) {
    return (
      <div className="panel state-box error-box" role="alert">
        <strong>Error:</strong> {error}
      </div>
    );
  }

  return (
    <div className="overview-stack">
      <div className="kpi-row">
        {counts.map((item) => (
          <div
            key={item.action}
            className={`kpi-card kpi-${item.action.toLowerCase()}`}
          >
            <div className="kpi-label">{item.action}</div>
            <div className="kpi-value">{item.count}</div>
          </div>
        ))}
      </div>

      <div className="charts-grid">
        <section className="panel">
          <div className="panel-header">
            <h2>Action Counts</h2>
            <p className="muted">
              Total demo events recorded: {incidents.length}.
            </p>
          </div>
          {incidents.length === 0 ? (
            <div className="state-box">No events recorded yet. Run simulations to populate this chart.</div>
          ) : (
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={counts} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#d1d5db" />
                  <XAxis dataKey="action" stroke="#111827" tick={{ fontSize: 14, fontWeight: 600 }} />
                  <YAxis allowDecimals={false} stroke="#111827" tick={{ fontSize: 13 }} />
                  <Tooltip />
                  <Bar dataKey="count" isAnimationActive={false}>
                    {counts.map((entry) => (
                      <Cell key={entry.action} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-header row-between">
            <div>
              <h2>Risk History per User</h2>
              <p className="muted">
                Dashed lines show action thresholds (30 Warn, 50 Hold, 75 Block).
              </p>
            </div>
            <select
              aria-label="Select user for risk history"
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
              className="compact-select"
            >
              <option value="all">All demo users</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </div>

          {lineData.length === 0 ? (
            <div className="state-box">
              No risk history yet{selectedUser ? ` for ${selectedUser.name}` : ""}.
            </div>
          ) : (
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={lineData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#d1d5db" />
                  <XAxis dataKey="step" stroke="#111827" tick={{ fontSize: 13 }} />
                  <YAxis domain={[0, 100]} stroke="#111827" tick={{ fontSize: 13 }} />
                  <Tooltip />
                  <Legend />
                  <ReferenceLine y={30} stroke="#ca8a04" strokeDasharray="4 4" />
                  <ReferenceLine y={50} stroke="#ea580c" strokeDasharray="4 4" />
                  <ReferenceLine y={75} stroke="#dc2626" strokeDasharray="4 4" />
                  {selectedUserId === "all" ? (
                    users.map((u, idx) => (
                      <Line
                        key={u.id}
                        type="linear"
                        dataKey={u.id}
                        name={u.name}
                        stroke={USER_LINE_COLORS[idx % USER_LINE_COLORS.length]}
                        strokeWidth={2}
                        dot={{ r: 5 }}
                        connectNulls
                        isAnimationActive={false}
                      />
                    ))
                  ) : (
                    <Line
                      type="linear"
                      dataKey="risk"
                      name={selectedUser ? selectedUser.name : "Risk"}
                      stroke="#1d4ed8"
                      strokeWidth={3}
                      dot={{ r: 5 }}
                      isAnimationActive={false}
                    />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
