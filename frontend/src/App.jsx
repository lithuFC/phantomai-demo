import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  acknowledgeAlert,
  fetchAlerts,
  fetchMonitorStatus,
  fetchUsers,
} from "./api.js";
import Layout from "./components/Layout.jsx";
import Incidents from "./pages/Incidents.jsx";
import Monitor from "./pages/Monitor.jsx";
import Overview from "./pages/Overview.jsx";
import Simulate from "./pages/Simulate.jsx";

export default function App() {
  const [activeTab, setActiveTab] = useState("monitor");
  const [users, setUsers] = useState([]);
  const [sensitivityOptions, setSensitivityOptions] = useState({});
  const [destinationOptions, setDestinationOptions] = useState({});
  const [presets, setPresets] = useState({});
  const [loadingUsers, setLoadingUsers] = useState(true);
  const [usersError, setUsersError] = useState("");
  const [refreshToken, setRefreshToken] = useState(0);

  const [monitorStatus, setMonitorStatus] = useState(null);
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [latestUnreadAlert, setLatestUnreadAlert] = useState(null);
  const [desktopNotify, setDesktopNotify] = useState(false);

  const lastSeenEventCountRef = useRef(-1);
  const seenAlertIdsRef = useRef(new Set());
  const firstPollDoneRef = useRef(false);

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingUsers(true);
      setUsersError("");
      try {
        const data = await fetchUsers();
        if (!active) return;
        setUsers(data.users || []);
        setSensitivityOptions(data.sensitivity_options || {});
        setDestinationOptions(data.destination_options || {});
        setPresets(data.presets || {});
      } catch (err) {
        if (active) setUsersError(err.message || "Could not reach backend API.");
      } finally {
        if (active) setLoadingUsers(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, []);

  const pollMonitorAndAlerts = useCallback(async () => {
    try {
      const [status, alertRes] = await Promise.all([
        fetchMonitorStatus(),
        fetchAlerts(false),
      ]);
      setMonitorStatus(status);
      const unread = alertRes.alerts || [];
      setUnreadAlerts(alertRes.unread_count ?? unread.length);

      // Prefer showing the most severe unread alert in the top global bar
      const priority = { CRITICAL: 4, HIGH: 3, ESCALATING: 2, MEDIUM: 1 };
      const sorted = [...unread].sort(
        (a, b) => (priority[b.severity] || 0) - (priority[a.severity] || 0)
      );
      setLatestUnreadAlert(sorted[0] || null);

      // Trigger desktop notifications for newly arrived alerts after initial load
      if (firstPollDoneRef.current && desktopNotify && "Notification" in window && Notification.permission === "granted") {
        for (const alert of unread) {
          if (!seenAlertIdsRef.current.has(alert.id)) {
            new Notification(`PhantomAI [${alert.severity}]`, {
              body: `${alert.title}: ${alert.message}`,
            });
          }
        }
      }
      for (const alert of unread) {
        seenAlertIdsRef.current.add(alert.id);
      }
      firstPollDoneRef.current = true;

      const feedSig = `${status.events_processed}:${status.feed_counts?.total ?? 0}:${status.feeder_written ?? 0}:${status.feeder_running ? 1 : 0}`;
      if (
        lastSeenEventCountRef.current !== -1 &&
        feedSig !== lastSeenEventCountRef.current
      ) {
        setRefreshToken((n) => n + 1);
      }
      lastSeenEventCountRef.current = feedSig;
    } catch {
      // Errors are surfaced cleanly by the active page panels
    }
  }, [desktopNotify]);

  useEffect(() => {
    pollMonitorAndAlerts();
    const timer = window.setInterval(pollMonitorAndAlerts, 3000);
    return () => window.clearInterval(timer);
  }, [pollMonitorAndAlerts]);

  const handleRefreshAll = useCallback(async () => {
    await pollMonitorAndAlerts();
    setRefreshToken((n) => n + 1);
  }, [pollMonitorAndAlerts]);

  async function handleAckGlobalAlert(id) {
    try {
      await acknowledgeAlert(id);
      await handleRefreshAll();
    } catch {
      // Ignore here; Monitor tab displays full error details
    }
  }

  async function handleToggleDesktopNotify() {
    if (desktopNotify) {
      setDesktopNotify(false);
      return;
    }
    if (!("Notification" in window)) {
      window.alert("This browser does not support desktop notifications.");
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm === "granted") {
      setDesktopNotify(true);
    } else {
      window.alert("Browser notification permission was denied.");
    }
  }

  return (
    <Layout
      activeTab={activeTab}
      onTabChange={setActiveTab}
      monitorStatus={monitorStatus}
      unreadAlerts={unreadAlerts}
      latestUnreadAlert={latestUnreadAlert}
      onAckAlert={handleAckGlobalAlert}
    >
      {activeTab === "monitor" && (
        <Monitor
          monitorStatus={monitorStatus}
          refreshToken={refreshToken}
          desktopNotify={desktopNotify}
          onToggleDesktopNotify={handleToggleDesktopNotify}
          onRefreshAll={handleRefreshAll}
        />
      )}
      {activeTab === "simulate" && (
        <Simulate
          users={users}
          sensitivityOptions={sensitivityOptions}
          destinationOptions={destinationOptions}
          presets={presets}
          loadingUsers={loadingUsers}
          usersError={usersError}
          onAnalyzed={handleRefreshAll}
        />
      )}
      {activeTab === "incidents" && (
        <Incidents refreshToken={refreshToken} onDecisionChange={handleRefreshAll} />
      )}
      {activeTab === "overview" && (
        <Overview users={users} refreshToken={refreshToken} />
      )}
    </Layout>
  );
}
