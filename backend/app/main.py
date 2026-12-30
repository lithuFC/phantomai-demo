"""FastAPI backend for PhantomAI first-review demo."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import demo_data, monitor, scorer, storage
from .models import AnalyzeRequest, IncidentResponse, MonitorStartRequest

SCORER_BANNER = "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented."

app = FastAPI(
    title="PhantomAI First Review Demo API",
    description=SCORER_BANNER,
    version="0.2.0",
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


# --- Automatic Monitoring & Early-Warning Notifier ---


@app.get("/monitor/status")
def get_monitor_status() -> dict:
    """Return live status of the background activity monitor and unread alert count."""
    return monitor.monitor.status()


@app.post("/monitor/start")
def start_monitor(payload: MonitorStartRequest | None = None) -> dict:
    """Start the automatic background demo activity monitor."""
    interval = payload.interval_seconds if payload else monitor.DEFAULT_INTERVAL_SECONDS
    return monitor.monitor.start(interval_seconds=interval)


@app.post("/monitor/stop")
def stop_monitor() -> dict:
    """Pause the automatic background demo activity monitor."""
    return monitor.monitor.stop()


@app.post("/monitor/step")
def step_monitor() -> dict:
    """Run one simulated monitoring tick immediately and return incident + alerts."""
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
