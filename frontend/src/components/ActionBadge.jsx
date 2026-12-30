import React from "react";

export default function ActionBadge({ action }) {
  const key = (action || "").toLowerCase();
  return <span className={`action-badge action-${key}`}>{action}</span>;
}
