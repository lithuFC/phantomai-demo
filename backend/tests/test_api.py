"""Integration tests for FastAPI endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import demo_data, scorer
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    store_file = tmp_path / "store.json"
    monkeypatch.setenv("PHANTOM_STORE_PATH", str(store_file))
    monkeypatch.setenv("DEMO_OFFLINE", "true")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return TestClient(app)


def test_get_users(client):
    resp = client.get("/users")
    assert resp.status_code == 200
    data = resp.json()
    assert data["notice"] == "Demo scorer: Gemini API. LSTM Autoencoder not yet implemented."
    assert len(data["users"]) == 4
    for u in data["users"]:
        assert len(u["history"]) == 5


def test_analyze_and_incidents_lifecycle(client, monkeypatch):
    # Force a Hold score using mocked scorer for deterministic workflow test
    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": 0.6,
            "reasons": ["USB connects spiked above baseline."],
            "source": "mock",
        },
    )

    resp = client.post(
        "/analyze",
        json={
            "user_id": "u1",
            "activity": demo_data.ACTIVITY_PRESETS["suspicious"]["activity"],
            "sensitivity": "Confidential",
            "destination": "Unknown",
        },
    )
    assert resp.status_code == 200
    incident = resp.json()
    assert incident["action"] == "Hold"
    assert incident["review_status"] == "Pending"

    inc_id = incident["id"]

    # List all and filtered
    all_resp = client.get("/incidents")
    assert all_resp.status_code == 200
    assert len(all_resp.json()["incidents"]) == 1

    hold_resp = client.get("/incidents?action=Hold")
    assert len(hold_resp.json()["incidents"]) == 1

    allow_resp = client.get("/incidents?action=Allow")
    assert len(allow_resp.json()["incidents"]) == 0

    # Approve Hold incident
    approve_resp = client.post(f"/incidents/{inc_id}/approve")
    assert approve_resp.status_code == 200
    assert approve_resp.json()["review_status"] == "Approved"

    # Reject same Hold incident (updates decision)
    reject_resp = client.post(f"/incidents/{inc_id}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["review_status"] == "Rejected"


def test_cannot_approve_non_hold_incident(client, monkeypatch):
    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": 0.05,
            "reasons": ["Within normal baseline."],
            "source": "mock",
        },
    )
    resp = client.post(
        "/analyze",
        json={
            "user_id": "u1",
            "activity": demo_data.ACTIVITY_PRESETS["normal"]["activity"],
            "sensitivity": "Public",
            "destination": "Approved storage",
        },
    )
    assert resp.status_code == 200
    incident = resp.json()
    assert incident["action"] == "Allow"

    approve_resp = client.post(f"/incidents/{incident['id']}/approve")
    assert approve_resp.status_code == 400


def test_scorer_failure_returns_502(client, monkeypatch):
    def boom(history, today):
        raise scorer.ScorerError("Simulated Gemini API outage.")

    monkeypatch.setattr(scorer, "score", boom)
    resp = client.post(
        "/analyze",
        json={
            "user_id": "u1",
            "activity": demo_data.ACTIVITY_PRESETS["normal"]["activity"],
            "sensitivity": "Internal",
            "destination": "Approved storage",
        },
    )
    assert resp.status_code == 502
    assert "Simulated Gemini API outage" in resp.json()["detail"]


def test_unknown_user_and_incident_404(client):
    r1 = client.post(
        "/analyze",
        json={
            "user_id": "does-not-exist",
            "activity": demo_data.ACTIVITY_PRESETS["normal"]["activity"],
            "sensitivity": "Public",
            "destination": "Approved storage",
        },
    )
    assert r1.status_code == 404

    r2 = client.post("/incidents/missing/approve")
    assert r2.status_code == 404

    r3 = client.get("/incidents?action=Invalid")
    assert r3.status_code == 400
