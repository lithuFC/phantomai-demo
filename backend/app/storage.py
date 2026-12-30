"""Single JSON file storage for PhantomAI demo incidents."""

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
        path.write_text(json.dumps({"incidents": []}, indent=2), encoding="utf-8")


def _read_data(path: Path) -> dict[str, Any]:
    _ensure_store(path)
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get("incidents"), list):
            return {"incidents": []}
        return data
    except (json.JSONDecodeError, OSError):
        return {"incidents": []}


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
    # Newest first
    return sorted(incidents, key=lambda i: i.get("timestamp", ""), reverse=True)


def add_incident(record: dict[str, Any]) -> dict[str, Any]:
    path = get_store_path()
    incident = {
        "id": uuid.uuid4().hex[:8],
        "timestamp": datetime.now(timezone.utc).isoformat(),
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
