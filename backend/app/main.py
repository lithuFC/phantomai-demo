"""FastAPI backend for PhantomAI first-review demo."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import demo_data, fuzzy_engine, scorer, storage
from .models import AnalyzeRequest, IncidentResponse

SCORER_BANNER = "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented."

app = FastAPI(
    title="PhantomAI First Review Demo API",
    description=SCORER_BANNER,
    version="0.1.0",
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
    """Score today's activity with scorer.py, compute fuzzy risk, and store incident."""
    user = demo_data.get_user_by_id(payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"Unknown demo user: {payload.user_id}")

    today_activity = payload.activity.model_dump()

    try:
        score_result = scorer.score(user["history"], today_activity)
    except scorer.ScorerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    sensitivity_value = fuzzy_engine.SENSITIVITY_MAP[payload.sensitivity]
    trust_value = fuzzy_engine.TRUST_MAP[payload.destination]

    fuzzy_result = fuzzy_engine.evaluate(
        anomaly=score_result["anomaly"],
        sensitivity=sensitivity_value,
        trust=trust_value,
    )

    incident = storage.add_incident(
        {
            "user_id": user["id"],
            "user_name": user["name"],
            "department": user["department"],
            "activity": today_activity,
            "sensitivity": payload.sensitivity,
            "sensitivity_value": sensitivity_value,
            "destination": payload.destination,
            "trust_value": trust_value,
            "anomaly": score_result["anomaly"],
            "reasons": score_result["reasons"],
            "source": score_result["source"],
            "risk": fuzzy_result["risk"],
            "action": fuzzy_result["action"],
        }
    )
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
