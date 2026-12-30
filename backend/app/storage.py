"""Local SQLite storage for PhantomAI (zero external keys required).

Database file: backend/data/phantomai.db (WAL mode for safe concurrent reads/writes).

Tables:
    - activity_events: inbound queue written by the auto-feeder, external CLI
      script (backend/feed_writer.py), or POST /feed/events.
    - incidents: scored behavioral evaluations and fuzzy risk decisions.
    - alerts: proactive early-warning and action notifications.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "phantomai.db"
_LOCK = threading.Lock()
_INITIALIZED_PATHS: set[str] = set()


def get_db_path() -> Path:
    custom = os.getenv("PHANTOM_DB_PATH", "").strip()
    if custom:
        return Path(custom)
    legacy = os.getenv("PHANTOM_STORE_PATH", "").strip()
    if legacy:
        p = Path(legacy)
        return p.with_suffix(".db") if p.suffix == ".json" else p
    return DEFAULT_DB_PATH


def _connect() -> sqlite3.Connection:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    key = str(path.resolve())
    if key not in _INITIALIZED_PATHS:
        _init_schema(conn)
        _INITIALIZED_PATHS.add(key)
    return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_tag TEXT NOT NULL,
            user_id TEXT NOT NULL,
            logins INTEGER NOT NULL,
            after_hours_logins INTEGER NOT NULL,
            usb_connects INTEGER NOT NULL,
            files_copied INTEGER NOT NULL,
            external_emails INTEGER NOT NULL,
            uploads INTEGER NOT NULL,
            sensitivity TEXT NOT NULL,
            destination TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            incident_id TEXT,
            error_message TEXT,
            processed_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            user_id TEXT NOT NULL,
            user_name TEXT NOT NULL,
            department TEXT NOT NULL,
            activity_json TEXT NOT NULL,
            sensitivity TEXT NOT NULL,
            sensitivity_value REAL NOT NULL,
            destination TEXT NOT NULL,
            trust_value REAL NOT NULL,
            anomaly REAL NOT NULL,
            reasons_json TEXT NOT NULL,
            source TEXT NOT NULL,
            risk REAL NOT NULL,
            action TEXT NOT NULL,
            review_status TEXT NOT NULL,
            reviewed_at TEXT,
            origin TEXT NOT NULL DEFAULT 'manual',
            scenario TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS alerts (
            id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            acknowledged INTEGER NOT NULL DEFAULT 0,
            acknowledged_at TEXT,
            severity TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            user_name TEXT NOT NULL,
            action TEXT NOT NULL,
            risk REAL NOT NULL,
            anomaly REAL NOT NULL,
            origin TEXT NOT NULL DEFAULT 'manual'
        )
        """
    )
    conn.commit()


def _row_to_incident(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "timestamp": row["timestamp"],
        "user_id": row["user_id"],
        "user_name": row["user_name"],
        "department": row["department"],
        "activity": json.loads(row["activity_json"]),
        "sensitivity": row["sensitivity"],
        "sensitivity_value": row["sensitivity_value"],
        "destination": row["destination"],
        "trust_value": row["trust_value"],
        "anomaly": row["anomaly"],
        "reasons": json.loads(row["reasons_json"]),
        "source": row["source"],
        "risk": row["risk"],
        "action": row["action"],
        "review_status": row["review_status"],
        "reviewed_at": row["reviewed_at"],
        "origin": row["origin"],
        "scenario": row["scenario"],
    }


def _row_to_alert(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "timestamp": row["timestamp"],
        "acknowledged": bool(row["acknowledged"]),
        "acknowledged_at": row["acknowledged_at"],
        "severity": row["severity"],
        "title": row["title"],
        "message": row["message"],
        "incident_id": row["incident_id"],
        "user_id": row["user_id"],
        "user_name": row["user_name"],
        "action": row["action"],
        "risk": row["risk"],
        "anomaly": row["anomaly"],
        "origin": row["origin"],
    }


def _row_to_event(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "source_tag": row["source_tag"],
        "user_id": row["user_id"],
        "activity": {
            "logins": row["logins"],
            "after_hours_logins": row["after_hours_logins"],
            "usb_connects": row["usb_connects"],
            "files_copied": row["files_copied"],
            "external_emails": row["external_emails"],
            "uploads": row["uploads"],
        },
        "sensitivity": row["sensitivity"],
        "destination": row["destination"],
        "status": row["status"],
        "incident_id": row["incident_id"],
        "error_message": row["error_message"],
        "processed_at": row["processed_at"],
    }


# --- Inbound Activity Events Queue ---


def insert_activity_event(
    user_id: str,
    activity: dict[str, int],
    sensitivity: str,
    destination: str,
    source_tag: str = "auto_feed",
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO activity_events (
                    created_at, source_tag, user_id,
                    logins, after_hours_logins, usb_connects,
                    files_copied, external_emails, uploads,
                    sensitivity, destination, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')
                """,
                (
                    now,
                    source_tag,
                    user_id,
                    int(activity.get("logins", 0)),
                    int(activity.get("after_hours_logins", 0)),
                    int(activity.get("usb_connects", 0)),
                    int(activity.get("files_copied", 0)),
                    int(activity.get("external_emails", 0)),
                    int(activity.get("uploads", 0)),
                    sensitivity,
                    destination,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM activity_events WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return _row_to_event(row)
        finally:
            conn.close()


def fetch_next_pending_event() -> dict[str, Any] | None:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM activity_events WHERE status = 'PENDING' ORDER BY id ASC LIMIT 1"
            ).fetchone()
            return _row_to_event(row) if row else None
        finally:
            conn.close()


def mark_event_processed(event_id: int, incident_id: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE activity_events
                SET status = 'PROCESSED', incident_id = ?, error_message = NULL, processed_at = ?
                WHERE id = ?
                """,
                (incident_id, now, int(event_id)),
            )
            conn.commit()
        finally:
            conn.close()


def mark_event_error(event_id: int, error_message: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE activity_events
                SET status = 'ERROR', error_message = ?, processed_at = ?
                WHERE id = ?
                """,
                (error_message, now, int(event_id)),
            )
            conn.commit()
        finally:
            conn.close()


def list_activity_events(
    status: str | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    limit_clamped = max(1, min(200, int(limit)))
    with _LOCK:
        conn = _connect()
        try:
            if status:
                rows = conn.execute(
                    "SELECT * FROM activity_events WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status.upper(), limit_clamped),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM activity_events ORDER BY id DESC LIMIT ?",
                    (limit_clamped,),
                ).fetchall()
            return [_row_to_event(r) for r in rows]
        finally:
            conn.close()


def count_events_by_status() -> dict[str, int]:
    counts = {"pending": 0, "processed": 0, "error": 0, "total": 0}
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM activity_events GROUP BY status"
            ).fetchall()
            for r in rows:
                key = str(r["status"]).lower()
                if key in counts:
                    counts[key] = int(r["cnt"])
                counts["total"] += int(r["cnt"])
            return counts
        finally:
            conn.close()


# --- Incidents ---


def list_incidents(action: str | None = None) -> list[dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            if action:
                rows = conn.execute(
                    "SELECT * FROM incidents WHERE LOWER(action) = LOWER(?) ORDER BY timestamp DESC",
                    (action.strip(),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM incidents ORDER BY timestamp DESC"
                ).fetchall()
            return [_row_to_incident(r) for r in rows]
        finally:
            conn.close()


def list_user_recent_incidents(user_id: str, limit: int = 5) -> list[dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM incidents WHERE user_id = ? ORDER BY timestamp DESC LIMIT ?",
                (user_id, int(limit)),
            ).fetchall()
            items = [_row_to_incident(r) for r in rows]
            items.reverse()
            return items
        finally:
            conn.close()


def add_incident(record: dict[str, Any]) -> dict[str, Any]:
    inc_id = uuid.uuid4().hex[:8]
    ts = datetime.now(timezone.utc).isoformat()
    origin = record.get("origin", "manual")
    review_status = "Pending" if record.get("action") == "Hold" else "Not required"

    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO incidents (
                    id, timestamp, user_id, user_name, department,
                    activity_json, sensitivity, sensitivity_value,
                    destination, trust_value, anomaly, reasons_json,
                    source, risk, action, review_status, reviewed_at,
                    origin, scenario
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inc_id,
                    ts,
                    record["user_id"],
                    record["user_name"],
                    record["department"],
                    json.dumps(record["activity"]),
                    record["sensitivity"],
                    float(record["sensitivity_value"]),
                    record["destination"],
                    float(record["trust_value"]),
                    float(record["anomaly"]),
                    json.dumps(record["reasons"]),
                    record["source"],
                    float(record["risk"]),
                    record["action"],
                    review_status,
                    None,
                    origin,
                    record.get("scenario"),
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM incidents WHERE id = ?", (inc_id,)
            ).fetchone()
            return _row_to_incident(row)
        finally:
            conn.close()


def update_incident_decision(incident_id: str, decision: str) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                return None
            if row["action"] != "Hold":
                raise ValueError("Only Hold incidents can be approved or rejected.")
            conn.execute(
                "UPDATE incidents SET review_status = ?, reviewed_at = ? WHERE id = ?",
                (decision, now, incident_id),
            )
            conn.commit()
            updated = conn.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            return _row_to_incident(updated)
        finally:
            conn.close()


# --- Early-Warning Alerts ---


def add_alert(record: dict[str, Any]) -> dict[str, Any]:
    alt_id = f"alt-{uuid.uuid4().hex[:6]}"
    ts = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO alerts (
                    id, timestamp, acknowledged, acknowledged_at,
                    severity, title, message, incident_id,
                    user_id, user_name, action, risk, anomaly, origin
                ) VALUES (?, ?, 0, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alt_id,
                    ts,
                    record["severity"],
                    record["title"],
                    record["message"],
                    record["incident_id"],
                    record["user_id"],
                    record["user_name"],
                    record["action"],
                    float(record["risk"]),
                    float(record["anomaly"]),
                    record.get("origin", "manual"),
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM alerts WHERE id = ?", (alt_id,)
            ).fetchone()
            return _row_to_alert(row)
        finally:
            conn.close()


def list_alerts(acknowledged: bool | None = None) -> list[dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            if acknowledged is not None:
                rows = conn.execute(
                    "SELECT * FROM alerts WHERE acknowledged = ? ORDER BY timestamp DESC",
                    (1 if acknowledged else 0,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM alerts ORDER BY timestamp DESC"
                ).fetchall()
            return [_row_to_alert(r) for r in rows]
        finally:
            conn.close()


def acknowledge_alert(alert_id: str) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM alerts WHERE id = ?", (alert_id,)
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE alerts SET acknowledged = 1, acknowledged_at = ? WHERE id = ?",
                (now, alert_id),
            )
            conn.commit()
            updated = conn.execute(
                "SELECT * FROM alerts WHERE id = ?", (alert_id,)
            ).fetchone()
            return _row_to_alert(updated)
        finally:
            conn.close()


def acknowledge_all_alerts() -> int:
    now = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "UPDATE alerts SET acknowledged = 1, acknowledged_at = ? WHERE acknowledged = 0",
                (now,),
            )
            conn.commit()
            return int(cur.rowcount)
        finally:
            conn.close()


def count_unread_alerts() -> int:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM alerts WHERE acknowledged = 0"
            ).fetchone()
            return int(row["cnt"]) if row else 0
        finally:
            conn.close()
