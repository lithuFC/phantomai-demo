import React, { useEffect, useState } from "react";
import { fetchUsers } from "./api.js";
import Layout from "./components/Layout.jsx";
import Incidents from "./pages/Incidents.jsx";
import Overview from "./pages/Overview.jsx";
import Simulate from "./pages/Simulate.jsx";

export default function App() {
  const [activeTab, setActiveTab] = useState("simulate");
  const [users, setUsers] = useState([]);
  const [sensitivityOptions, setSensitivityOptions] = useState({});
  const [destinationOptions, setDestinationOptions] = useState({});
  const [presets, setPresets] = useState({});
  const [loadingUsers, setLoadingUsers] = useState(true);
  const [usersError, setUsersError] = useState("");
  const [refreshToken, setRefreshToken] = useState(0);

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

  function bumpRefresh() {
    setRefreshToken((n) => n + 1);
  }

  return (
    <Layout activeTab={activeTab} onTabChange={setActiveTab}>
      {activeTab === "simulate" && (
        <Simulate
          users={users}
          sensitivityOptions={sensitivityOptions}
          destinationOptions={destinationOptions}
          presets={presets}
          loadingUsers={loadingUsers}
          usersError={usersError}
          onAnalyzed={bumpRefresh}
        />
      )}
      {activeTab === "incidents" && (
        <Incidents refreshToken={refreshToken} onDecisionChange={bumpRefresh} />
      )}
      {activeTab === "overview" && (
        <Overview users={users} refreshToken={refreshToken} />
      )}
    </Layout>
  );
}
