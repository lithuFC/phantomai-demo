"""Single JSON file storage for PhantomAI demo incidents and early-warning alerts."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_PATH = Path(__file__).resolve().parent.parent / "data" / "store.json"
_LOCK = threading.Lock()


def get_store_path() -> Path:
    custom = os.getenv("PHANTOM_STORE_PATH", "").strip()
    return Path(custom) if custom else DEFAULT_STORE_PATH


def _ensure_store(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            json.dumps({"incidents": [], "alerts": []}, indent=2), encoding="utf-8"
        )


def _read_data(path: Path) -> dict[str, Any]:
    _ensure_store(path)
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {"incidents": [], "alerts": []}
        if not isinstance(data.get("incidents"), list):
            data["incidents"] = []
        if not isinstance(data.get("alerts"), list):
            data["alerts"] = []
        return data
    except (json.JSONDecodeError, OSError):
        return {"incidents": [], "alerts": []}


def _write_data(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def list_incidents(action: str | None = None) -> list[dict[str, Any]]:
    path = get_store_path()
    with _LOCK:
        incidents = _read_data(path)["incidents"]
    if action:
        target = action.strip().lower()
        incidents = [i for i in incidents if str(i.get("action", "")).lower() == target]
    return sorted(incidents, key=lambda i: i.get("timestamp", ""), reverse=True)


def list_user_recent_incidents(user_id: str, limit: int = 5) -> list[dict[str, Any]]:
    """Return the most recent incidents for a user in chronological order."""
    path = get_store_path()
    with _LOCK:
        incidents = [
            i for i in _read_data(path)["incidents"] if i.get("user_id") == user_id
        ]
    incidents.sort(key=lambda i: i.get("timestamp", ""))
    return incidents[-limit:]


def add_incident(record: dict[str, Any]) -> dict[str, Any]:
    path = get_store_path()
    incident = {
        "id": uuid.uuid4().hex[:8],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "origin": record.get("origin", "manual"),
        "review_status": "Pending" if record.get("action") == "Hold" else "Not required",
        **record,
    }
    with _LOCK:
        data = _read_data(path)
        data["incidents"].append(incident)
        _write_data(path, data)
    return incident


def update_incident_decision(incident_id: str, decision: str) -> dict[str, Any] | None:
    path = get_store_path()
    with _LOCK:
        data = _read_data(path)
        for incident in data["incidents"]:
            if incident.get("id") == incident_id:
                if incident.get("action") != "Hold":
                    raise ValueError("Only Hold incidents can be approved or rejected.")
                incident["review_status"] = decision
                incident["reviewed_at"] = datetime.now(timezone.utc).isoformat()
                _write_data(path, data)
                return dict(incident)
    return None


def add_alert(record: dict[str, Any]) -> dict[str, Any]:
    path = get_store_path()
    alert = {
        "id": f"alt-{uuid.uuid4().hex[:6]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "acknowledged": False,
        "acknowledged_at": None,
        **record,
    }
    with _LOCK:
        data = _read_data(path)
        data["alerts"].append(alert)
        # Keep the JSON file bounded for demo sessions
        if len(data["alerts"]) > 200:
            data["alerts"] = data["alerts"][-200:]
        _write_data(path, data)
    return alert


def list_alerts(acknowledged: bool | None = None) -> list[dict[str, Any]]:
    path = get_store_path()
    with _LOCK:
        alerts = _read_data(path)["alerts"]
    if acknowledged is not None:
        alerts = [a for a in alerts if bool(a.get("acknowledged", False)) is acknowledged]
    return sorted(alerts, key=lambda a: a.get("timestamp", ""), reverse=True)


def acknowledge_alert(alert_id: str) -> dict[str, Any] | None:
    path = get_store_path()
    with _LOCK:
        data = _read_data(path)
        for alert in data["alerts"]:
            if alert.get("id") == alert_id:
                alert["acknowledged"] = True
                alert["acknowledged_at"] = datetime.now(timezone.utc).isoformat()
                _write_data(path, data)
                return dict(alert)
    return None


def acknowledge_all_alerts() -> int:
    path = get_store_path()
    now = datetime.now(timezone.utc).isoformat()
    count = 0
    with _LOCK:
        data = _read_data(path)
        for alert in data["alerts"]:
            if not alert.get("acknowledged", False):
                alert["acknowledged"] = True
                alert["acknowledged_at"] = now
                count += 1
        if count > 0:
            _write_data(path, data)
    return count


def count_unread_alerts() -> int:
    path = get_store_path()
    with _LOCK:
        return sum(
            1 for a in _read_data(path)["alerts"] if not a.get("acknowledged", False)
        )
