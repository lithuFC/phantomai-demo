"""Automatic background activity monitor and early-warning notifier.

This module continuously evaluates simulated demo activity events through the
exact same pipeline as manual simulation:

    event -> scorer.score(history, today) -> fuzzy_engine.evaluate(...) -> storage

It adds a proactive early-warning layer that raises alerts when:
- An event triggers Block (Critical alert) or Hold (Pre-Exfiltration alert)
- An event triggers Warn (Watch alert)
- A user's risk score is escalating rapidly (+15 points jump vs prior event,
  or 3 consecutive rising events), catching risk *before* it reaches Block.

All streamed events are strictly fictional demo data.
"""

from __future__ import annotations

import random
import threading
from datetime import datetime, timezone
from typing import Any

from . import demo_data, fuzzy_engine, scorer, storage

DEFAULT_INTERVAL_SECONDS = 6
MIN_INTERVAL_SECONDS = 2
MAX_INTERVAL_SECONDS = 60

TREND_JUMP_THRESHOLD = 15.0

# Weighted mix of demo event profiles so reviewers see normal baseline traffic
# punctuated by gradual drift and occasional suspicious/severe spikes.
_SCENARIO_WEIGHTS: list[tuple[str, float]] = [
    ("routine", 0.42),
    ("rising_drift", 0.28),
    ("suspicious_spike", 0.20),
    ("severe_exfil", 0.10),
]


def _generate_demo_event(user: dict[str, Any], scenario: str | None = None) -> dict[str, Any]:
    """Generate a single realistic demo activity event anchored to a user's baseline."""
    history = user["history"]
    avg = {
        field: sum(h[field] for h in history) / len(history)
        for field in demo_data.ACTIVITY_FIELDS
    }

    if scenario is None:
        labels = [name for name, _ in _SCENARIO_WEIGHTS]
        weights = [w for _, w in _SCENARIO_WEIGHTS]
        scenario = random.choices(labels, weights=weights, k=1)[0]

    if scenario == "routine":
        activity = {
            "logins": max(1, round(avg["logins"] + random.randint(-1, 1))),
            "after_hours_logins": max(0, round(avg["after_hours_logins"])),
            "usb_connects": max(0, round(avg["usb_connects"])),
            "files_copied": max(1, round(avg["files_copied"] + random.randint(-2, 2))),
            "external_emails": max(0, round(avg["external_emails"] + random.randint(-1, 1))),
            "uploads": max(0, round(avg["uploads"] + random.randint(-1, 1))),
        }
        sensitivity = random.choice(["Public", "Internal"])
        destination = "Approved storage"

    elif scenario == "rising_drift":
        activity = {
            "logins": max(2, round(avg["logins"] + random.randint(1, 2))),
            "after_hours_logins": max(1, round(avg["after_hours_logins"] + 1)),
            "usb_connects": max(1, round(avg["usb_connects"] + 1)),
            "files_copied": max(6, round(avg["files_copied"] * random.uniform(1.8, 2.5))),
            "external_emails": max(3, round(avg["external_emails"] * random.uniform(1.6, 2.2))),
            "uploads": max(2, round(avg["uploads"] * random.uniform(1.6, 2.4))),
        }
        sensitivity = random.choice(["Internal", "Confidential"])
        destination = random.choice(["Approved storage", "Unknown"])

    elif scenario == "suspicious_spike":
        activity = {
            "logins": max(5, round(avg["logins"] + random.randint(3, 5))),
            "after_hours_logins": random.randint(2, 4),
            "usb_connects": random.randint(2, 5),
            "files_copied": max(25, round(avg["files_copied"] * random.uniform(4.5, 8.0))),
            "external_emails": max(10, round(avg["external_emails"] * random.uniform(3.5, 6.0))),
            "uploads": max(8, round(avg["uploads"] * random.uniform(4.0, 7.0))),
        }
        sensitivity = random.choice(["Confidential", "Highly Confidential"])
        destination = random.choice(["Unknown", "Personal upload"])

    else:  # severe_exfil
        activity = {
            "logins": max(10, round(avg["logins"] + random.randint(7, 12))),
            "after_hours_logins": random.randint(5, 8),
            "usb_connects": random.randint(6, 10),
            "files_copied": max(120, round(avg["files_copied"] * random.uniform(15.0, 28.0))),
            "external_emails": max(30, round(avg["external_emails"] * random.uniform(10.0, 18.0))),
            "uploads": max(25, round(avg["uploads"] * random.uniform(12.0, 22.0))),
        }
        sensitivity = "Highly Confidential"
        destination = "Personal upload"

    return {
        "user": user,
        "scenario": scenario,
        "activity": activity,
        "sensitivity": sensitivity,
        "destination": destination,
    }


def evaluate_and_notify(
    user: dict[str, Any],
    activity: dict[str, int],
    sensitivity: str,
    destination: str,
    origin: str = "monitor",
    scenario: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run scoring + fuzzy evaluation, persist incident, and emit proactive alerts.

    Returns (incident, created_alerts).
    """
    prior_incidents = storage.list_user_recent_incidents(user["id"], limit=3)

    score_result = scorer.score(user["history"], activity)
    sensitivity_value = fuzzy_engine.SENSITIVITY_MAP[sensitivity]
    trust_value = fuzzy_engine.TRUST_MAP[destination]
    fuzzy_result = fuzzy_engine.evaluate(
        anomaly=score_result["anomaly"],
        sensitivity=sensitivity_value,
        trust=trust_value,
    )

    incident_payload: dict[str, Any] = {
        "user_id": user["id"],
        "user_name": user["name"],
        "department": user["department"],
        "activity": activity,
        "sensitivity": sensitivity,
        "sensitivity_value": sensitivity_value,
        "destination": destination,
        "trust_value": trust_value,
        "anomaly": score_result["anomaly"],
        "reasons": score_result["reasons"],
        "source": score_result["source"],
        "risk": fuzzy_result["risk"],
        "action": fuzzy_result["action"],
        "origin": origin,
    }
    if scenario:
        incident_payload["scenario"] = scenario

    incident = storage.add_incident(incident_payload)
    alerts: list[dict[str, Any]] = []

    risk = incident["risk"]
    action = incident["action"]

    # 1. Early-warning trend detection (grabs escalation *before* Block)
    if prior_incidents:
        prev_risk = float(prior_incidents[-1]["risk"])
        delta = round(risk - prev_risk, 1)
        rising_three = (
            len(prior_incidents) >= 2
            and float(prior_incidents[-2]["risk"]) < prev_risk < risk
        )
        if action != "Block" and (delta >= TREND_JUMP_THRESHOLD or rising_three):
            trend_msg = (
                f"Risk rose for {user['name']}: {prev_risk:.1f} -> {risk:.1f} "
                f"(+{delta:.1f}) before reaching Block threshold (75)."
            )
            if rising_three and delta < TREND_JUMP_THRESHOLD:
                trend_msg = (
                    f"3 consecutive rising risk events for {user['name']} "
                    f"({prior_incidents[-2]['risk']:.1f} -> {prev_risk:.1f} -> {risk:.1f})."
                )
            alerts.append(
                storage.add_alert(
                    {
                        "severity": "ESCALATING",
                        "title": f"Early Warning: Escalating risk for {user['name']}",
                        "message": trend_msg,
                        "incident_id": incident["id"],
                        "user_id": user["id"],
                        "user_name": user["name"],
                        "action": action,
                        "risk": risk,
                        "anomaly": incident["anomaly"],
                        "origin": origin,
                    }
                )
            )

    # 2. Action-level proactive notifications
    if action == "Block":
        alerts.append(
            storage.add_alert(
                {
                    "severity": "CRITICAL",
                    "title": f"Blocked: High-risk activity by {user['name']}",
                    "message": (
                        f"Risk {risk:.1f} (anomaly {incident['anomaly']:.2f}) on "
                        f"{sensitivity} -> {destination}. Automatically blocked."
                    ),
                    "incident_id": incident["id"],
                    "user_id": user["id"],
                    "user_name": user["name"],
                    "action": action,
                    "risk": risk,
                    "anomaly": incident["anomaly"],
                    "origin": origin,
                }
            )
        )
    elif action == "Hold":
        alerts.append(
            storage.add_alert(
                {
                    "severity": "HIGH",
                    "title": f"Pre-Exfiltration Hold: Review {user['name']}",
                    "message": (
                        f"Held before completion (risk {risk:.1f}, anomaly {incident['anomaly']:.2f}) "
                        f"for {sensitivity} -> {destination}. Approve or reject in Incidents."
                    ),
                    "incident_id": incident["id"],
                    "user_id": user["id"],
                    "user_name": user["name"],
                    "action": action,
                    "risk": risk,
                    "anomaly": incident["anomaly"],
                    "origin": origin,
                }
            )
        )
    elif action == "Warn":
        alerts.append(
            storage.add_alert(
                {
                    "severity": "MEDIUM",
                    "title": f"Watch Alert: Unusual activity by {user['name']}",
                    "message": (
                        f"Risk {risk:.1f} (anomaly {incident['anomaly']:.2f}) on "
                        f"{sensitivity} -> {destination}. Monitor closely."
                    ),
                    "incident_id": incident["id"],
                    "user_id": user["id"],
                    "user_name": user["name"],
                    "action": action,
                    "risk": risk,
                    "anomaly": incident["anomaly"],
                    "origin": origin,
                }
            )
        )

    return incident, alerts


class ActivityMonitor:
    """Thread-safe background loop monitoring simulated demo user activity."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._interval = DEFAULT_INTERVAL_SECONDS
        self._events_processed = 0
        self._last_event_at: str | None = None
        self._last_incident_id: str | None = None
        self._last_error: str | None = None

    def start(self, interval_seconds: int = DEFAULT_INTERVAL_SECONDS) -> dict[str, Any]:
        clamped = max(MIN_INTERVAL_SECONDS, min(MAX_INTERVAL_SECONDS, int(interval_seconds)))
        with self._lock:
            self._interval = clamped
            if self._running and self._thread and self._thread.is_alive():
                return self._status_locked()
            self._stop_event.clear()
            self._running = True
            self._last_error = None
            self._thread = threading.Thread(
                target=self._run_loop, name="phantomai-monitor", daemon=True
            )
            self._thread.start()
            return self._status_locked()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._running = False
            self._stop_event.set()
            thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            return self._status_locked()

    def step_once(
        self,
        user_id: str | None = None,
        scenario: str | None = None,
    ) -> dict[str, Any]:
        """Process a single simulated monitoring tick immediately."""
        user = (
            demo_data.get_user_by_id(user_id)
            if user_id
            else random.choice(demo_data.DEMO_USERS)
        )
        if user is None:
            raise ValueError(f"Unknown demo user: {user_id}")

        event = _generate_demo_event(user, scenario=scenario)
        try:
            incident, alerts = evaluate_and_notify(
                user=event["user"],
                activity=event["activity"],
                sensitivity=event["sensitivity"],
                destination=event["destination"],
                origin="monitor",
                scenario=event["scenario"],
            )
        except scorer.ScorerError as exc:
            with self._lock:
                self._last_error = str(exc)
            raise

        with self._lock:
            self._events_processed += 1
            self._last_event_at = datetime.now(timezone.utc).isoformat()
            self._last_incident_id = incident["id"]
            self._last_error = None
        return {"incident": incident, "alerts": alerts}

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.step_once()
            except Exception as exc:  # pragma: no cover - defensive loop guard
                with self._lock:
                    self._last_error = str(exc)
            with self._lock:
                wait_seconds = self._interval
            self._stop_event.wait(timeout=wait_seconds)

    def _status_locked(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "interval_seconds": self._interval,
            "events_processed": self._events_processed,
            "last_event_at": self._last_event_at,
            "last_incident_id": self._last_incident_id,
            "last_error": self._last_error,
            "unread_alerts": storage.count_unread_alerts(),
            "notice": "Monitoring simulated demo activity stream (not real endpoint telemetry).",
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()


monitor = ActivityMonitor()
