"""Tests for the automatic activity monitor and early-warning notifier."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import demo_data, monitor, scorer, storage
from app.main import app


@pytest.fixture()
def isolated_store(tmp_path, monkeypatch):
    store_file = tmp_path / "store.db"
    monkeypatch.setenv("PHANTOM_DB_PATH", str(store_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    yield store_file
    monitor.monitor.stop()


def test_early_warning_escalating_trend_triggers_before_block(isolated_store, monkeypatch):
    user = demo_data.DEMO_USERS[0]
    scores = iter([0.05, 0.55])

    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": next(scores),
            "reasons": ["Test sequence."],
            "source": "mock",
        },
    )

    inc1, alerts1 = monitor.evaluate_and_notify(
        user=user,
        activity=demo_data.ACTIVITY_PRESETS["normal"]["activity"],
        sensitivity="Internal",
        destination="Approved storage",
        origin="monitor",
    )
    assert inc1["action"] == "Allow"
    assert alerts1 == []

    # Second event jumps risk from ~15 into Hold (or Warn), triggering ESCALATING early warning
    inc2, alerts2 = monitor.evaluate_and_notify(
        user=user,
        activity=demo_data.ACTIVITY_PRESETS["mildly_unusual"]["activity"],
        sensitivity="Confidential",
        destination="Unknown",
        origin="monitor",
    )
    assert inc2["action"] in {"Warn", "Hold"}
    severities = {a["severity"] for a in alerts2}
    assert "ESCALATING" in severities
    if inc2["action"] == "Hold":
        assert "HIGH" in severities


def test_block_emits_critical_alert(isolated_store, monkeypatch):
    user = demo_data.DEMO_USERS[0]
    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": 0.98,
            "reasons": ["Massive exfiltration spike."],
            "source": "mock",
        },
    )

    inc, alerts = monitor.evaluate_and_notify(
        user=user,
        activity=demo_data.ACTIVITY_PRESETS["severe"]["activity"],
        sensitivity="Highly Confidential",
        destination="Personal upload",
        origin="monitor",
    )
    assert inc["action"] == "Block"
    assert any(a["severity"] == "CRITICAL" for a in alerts)


def test_monitor_and_alerts_api_endpoints(isolated_store, monkeypatch):
    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": 0.55,
            "reasons": ["Mocked Gemini response for endpoint test."],
            "source": "gemini (mock)",
        },
    )
    client = TestClient(app)

    status = client.get("/monitor/status")
    assert status.status_code == 200
    assert status.json()["running"] is False

    # Run a single deterministic severe tick
    step_res = client.post("/monitor/step")
    assert step_res.status_code == 200
    assert "incident" in step_res.json()

    # Force a Hold alert to test acknowledge flow cleanly
    storage.add_alert(
        {
            "severity": "HIGH",
            "title": "Test Hold Alert",
            "message": "Manual test alert.",
            "incident_id": step_res.json()["incident"]["id"],
            "user_id": "u1",
            "user_name": "Asha Rao",
            "action": "Hold",
            "risk": 62.0,
            "anomaly": 0.6,
            "origin": "monitor",
        }
    )

    unread = client.get("/alerts?acknowledged=false")
    assert unread.status_code == 200
    unread_list = unread.json()["alerts"]
    assert len(unread_list) >= 1

    first_id = unread_list[0]["id"]
    ack_res = client.post(f"/alerts/{first_id}/acknowledge")
    assert ack_res.status_code == 200
    assert ack_res.json()["acknowledged"] is True

    ack_all = client.post("/alerts/acknowledge-all")
    assert ack_all.status_code == 200

    assert client.get("/alerts?acknowledged=false").json()["unread_count"] == 0

    # Start and immediately stop background monitor
    started = client.post("/monitor/start", json={"interval_seconds": 10})
    assert started.status_code == 200
    assert started.json()["running"] is True

    stopped = client.post("/monitor/stop")
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False

    missing = client.post("/alerts/does-not-exist/acknowledge")
    assert missing.status_code == 404


def test_sqlite_feed_queue_pending_to_processed(isolated_store, monkeypatch):
    monkeypatch.setattr(
        scorer,
        "score",
        lambda history, today: {
            "anomaly": 0.95,
            "reasons": ["Mocked Gemini response for queue test."],
            "source": "gemini (mock)",
        },
    )
    client = TestClient(app)

    # Enqueue a real row into SQLite activity_events (PENDING)
    enqueue = client.post(
        "/feed/events",
        json={
            "user_id": "u1",
            "activity": demo_data.ACTIVITY_PRESETS["suspicious"]["activity"],
            "sensitivity": "Confidential",
            "destination": "Personal upload",
            "source_tag": "external_api",
        },
    )
    assert enqueue.status_code == 200
    event_id = enqueue.json()["id"]
    assert enqueue.json()["status"] == "PENDING"

    pending_res = client.get("/feed/events?status=PENDING")
    assert pending_res.status_code == 200
    assert pending_res.json()["counts"]["pending"] == 1

    # Watcher pulls and processes strictly from SQLite
    processed = monitor.monitor.process_next_pending_event()
    assert processed is not None
    assert processed["event_id"] == event_id
    assert processed["incident"]["action"] == "Block"

    after_res = client.get("/feed/events")
    assert after_res.status_code == 200
    assert after_res.json()["counts"]["pending"] == 0
    assert after_res.json()["counts"]["processed"] == 1
    assert after_res.json()["events"][0]["status"] == "PROCESSED"
    assert after_res.json()["events"][0]["incident_id"] == processed["incident"]["id"]


def test_auto_feed_ten_counts_api_and_stop(isolated_store):
    client = TestClient(app)
    res = client.post("/feed/auto-run", json={"count": 3, "interval_seconds": 1})
    assert res.status_code == 200
    assert res.json()["feeder_target"] == 3
    assert res.json()["watcher_running"] is True

    # Stop cleanly after verifying start
    stopped = client.post("/feed/stop")
    assert stopped.status_code == 200
    monitor.monitor.stop()
