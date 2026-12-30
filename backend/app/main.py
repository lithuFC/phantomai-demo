"""FastAPI backend for PhantomAI first-review demo."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import demo_data, monitor, scorer, storage
from .models import (
    AnalyzeRequest,
    AutoFeedRequest,
    FeedEventRequest,
    IncidentResponse,
    MonitorStartRequest,
)

SCORER_BANNER = "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented."

app = FastAPI(
    title="PhantomAI First Review Demo API",
    description=SCORER_BANNER,
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/users")
def get_users() -> dict:
    """Return the 4 fictional demo users and their 5-day normal baselines."""
    return {
        "notice": SCORER_BANNER,
        "users": demo_data.DEMO_USERS,
        "sensitivity_options": demo_data.SENSITIVITY_OPTIONS,
        "destination_options": demo_data.DESTINATION_OPTIONS,
        "presets": demo_data.ACTIVITY_PRESETS,
    }


@app.post("/analyze", response_model=IncidentResponse)
def analyze_activity(payload: AnalyzeRequest) -> dict:
    """Score today's activity with scorer.py, compute fuzzy risk, store incident & alerts."""
    user = demo_data.get_user_by_id(payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"Unknown demo user: {payload.user_id}")

    try:
        incident, _alerts = monitor.evaluate_and_notify(
            user=user,
            activity=payload.activity.model_dump(),
            sensitivity=payload.sensitivity,
            destination=payload.destination,
            origin="manual",
        )
    except scorer.ScorerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return incident


@app.get("/incidents")
def get_incidents(action: str | None = Query(default=None)) -> dict:
    """Return stored demo incidents, optionally filtered by action."""
    if action is not None and action not in {"Allow", "Warn", "Hold", "Block"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid action filter. Use Allow, Warn, Hold, or Block.",
        )
    return {"incidents": storage.list_incidents(action=action)}


@app.post("/incidents/{incident_id}/approve", response_model=IncidentResponse)
def approve_incident(incident_id: str) -> dict:
    """Approve a Hold incident."""
    try:
        updated = storage.update_incident_decision(incident_id, "Approved")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return updated


@app.post("/incidents/{incident_id}/reject", response_model=IncidentResponse)
def reject_incident(incident_id: str) -> dict:
    """Reject a Hold incident."""
    try:
        updated = storage.update_incident_decision(incident_id, "Rejected")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return updated


# --- SQLite Activity Feed Queue (No external DB keys required) ---


@app.get("/feed/events")
def get_feed_events(
    status: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
) -> dict:
    """Return inbound activity_events rows from SQLite and queue status counts."""
    if status is not None and status.upper() not in {"PENDING", "PROCESSED", "ERROR"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid status filter. Use PENDING, PROCESSED, or ERROR.",
        )
    return {
        "events": storage.list_activity_events(status=status, limit=limit),
        "counts": storage.count_events_by_status(),
        "db_path": str(storage.get_db_path()),
    }


@app.post("/feed/events")
def enqueue_feed_event(payload: FeedEventRequest) -> dict:
    """Insert a single PENDING event row into the SQLite activity_events table."""
    user = demo_data.get_user_by_id(payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"Unknown demo user: {payload.user_id}")
    return storage.insert_activity_event(
        user_id=payload.user_id,
        activity=payload.activity.model_dump(),
        sensitivity=payload.sensitivity,
        destination=payload.destination,
        source_tag=payload.source_tag,
    )


@app.post("/feed/auto-run")
def start_auto_feed(payload: AutoFeedRequest | None = None) -> dict:
    """Write `count` rows (default 10) into SQLite automatically and watch them live."""
    count = payload.count if payload else monitor.DEFAULT_FEED_COUNT
    interval = payload.interval_seconds if payload else monitor.DEFAULT_FEED_INTERVAL_SECONDS
    return monitor.monitor.start_auto_feed(count=count, interval_seconds=interval)


@app.post("/feed/stop")
def stop_auto_feed() -> dict:
    """Stop the automatic DB feed producer early."""
    return monitor.monitor.stop_auto_feed()


# --- Automatic DB Watcher & Early-Warning Notifier ---


@app.get("/monitor/status")
def get_monitor_status() -> dict:
    """Return live status of the SQLite DB watcher, auto-feeder, and unread alerts."""
    return monitor.monitor.status()


@app.post("/monitor/start")
def start_monitor(payload: MonitorStartRequest | None = None) -> dict:
    """Start the SQLite DB watcher loop."""
    interval = payload.interval_seconds if payload else monitor.DEFAULT_WATCH_INTERVAL_SECONDS
    return monitor.monitor.start(interval_seconds=interval)


@app.post("/monitor/stop")
def stop_monitor() -> dict:
    """Pause the SQLite DB watcher and any active auto-feeder."""
    return monitor.monitor.stop()


@app.post("/monitor/step")
def step_monitor() -> dict:
    """Enqueue one row in SQLite and immediately process the next PENDING row."""
    try:
        return monitor.monitor.step_once()
    except scorer.ScorerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/alerts")
def get_alerts(acknowledged: bool | None = Query(default=None)) -> dict:
    """Return early-warning and action alerts, optionally filtered by acknowledged flag."""
    alerts = storage.list_alerts(acknowledged=acknowledged)
    return {
        "alerts": alerts,
        "unread_count": storage.count_unread_alerts(),
    }


@app.post("/alerts/{alert_id}/acknowledge")
def ack_alert(alert_id: str) -> dict:
    """Acknowledge a single alert."""
    updated = storage.acknowledge_alert(alert_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found.")
    return updated


@app.post("/alerts/acknowledge-all")
def ack_all_alerts() -> dict:
    """Acknowledge all currently unread alerts."""
    count = storage.acknowledge_all_alerts()
    return {"acknowledged_count": count}
