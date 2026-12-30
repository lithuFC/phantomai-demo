"""Decoupled SQLite Feed Watcher, Auto-Feed Producer, and Early-Warning Notifier.

Architecture:
    [Producer: auto-feeder OR external backend/feed_writer.py OR POST /feed/events]
            |
            v   INSERT INTO activity_events (..., status='PENDING')
    [Local SQLite DB: backend/data/phantomai.db]
            |
            v   Watcher polls PENDING rows
    [scorer.score(history, today) -> fuzzy_engine.evaluate(...)]
            |
            v   INSERT incidents + alerts, UPDATE activity_events SET status='PROCESSED'

This proves the watcher genuinely reads and reacts to live database changes
without any external DB keys or credentials.
"""

from __future__ import annotations

import random
import threading
from datetime import datetime, timezone
from typing import Any

from . import demo_data, fuzzy_engine, scorer, storage

DEFAULT_WATCH_INTERVAL_SECONDS = 1.0
DEFAULT_FEED_INTERVAL_SECONDS = 2
DEFAULT_FEED_COUNT = 10
MIN_FEED_COUNT = 1
MAX_FEED_COUNT = 100
MIN_INTERVAL_SECONDS = 1
MAX_INTERVAL_SECONDS = 60

TREND_JUMP_THRESHOLD = 15.0

_SCENARIO_WEIGHTS: list[tuple[str, float]] = [
    ("routine", 0.35),
    ("rising_drift", 0.30),
    ("suspicious_spike", 0.25),
    ("severe_exfil", 0.10),
]


def generate_demo_event(
    user: dict[str, Any], scenario: str | None = None
) -> dict[str, Any]:
    """Generate a single realistic demo activity row anchored to a user's baseline."""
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
        "user_id": user["id"],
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
    origin: str = "db_watcher",
    scenario: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run scoring + fuzzy evaluation, persist incident, and emit proactive alerts."""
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
    """Decoupled SQLite watcher + bounded auto-feed producer (default 10 counts)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

        # DB Watcher state (consumer)
        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None
        self._watching = False
        self._watch_interval = DEFAULT_WATCH_INTERVAL_SECONDS
        self._events_processed = 0
        self._last_event_at: str | None = None
        self._last_incident_id: str | None = None
        self._last_error: str | None = None

        # Auto-Feed Producer state (writes rows into activity_events)
        self._feed_stop = threading.Event()
        self._feed_thread: threading.Thread | None = None
        self._feeding = False
        self._feed_target = DEFAULT_FEED_COUNT
        self._feed_written = 0
        self._feed_interval = DEFAULT_FEED_INTERVAL_SECONDS

    def start(self, interval_seconds: float = DEFAULT_WATCH_INTERVAL_SECONDS) -> dict[str, Any]:
        """Start the SQLite DB watcher loop."""
        clamped = max(0.5, min(float(MAX_INTERVAL_SECONDS), float(interval_seconds)))
        with self._lock:
            self._watch_interval = clamped
            if self._watching and self._watch_thread and self._watch_thread.is_alive():
                return self._status_locked()
            self._watch_stop.clear()
            self._watching = True
            self._last_error = None
            self._watch_thread = threading.Thread(
                target=self._watch_loop, name="phantomai-db-watcher", daemon=True
            )
            self._watch_thread.start()
            return self._status_locked()

    def stop(self) -> dict[str, Any]:
        """Pause the SQLite DB watcher (and any running auto-feeder)."""
        self.stop_auto_feed()
        with self._lock:
            self._watching = False
            self._watch_stop.set()
            thread = self._watch_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            return self._status_locked()

    def start_auto_feed(
        self,
        count: int = DEFAULT_FEED_COUNT,
        interval_seconds: int = DEFAULT_FEED_INTERVAL_SECONDS,
    ) -> dict[str, Any]:
        """Write `count` rows into SQLite `activity_events` and ensure watcher is running."""
        clamped_count = max(MIN_FEED_COUNT, min(MAX_FEED_COUNT, int(count)))
        clamped_interval = max(
            MIN_INTERVAL_SECONDS, min(MAX_INTERVAL_SECONDS, int(interval_seconds))
        )

        # Ensure consumer watcher is active so rows are grabbed automatically
        self.start(interval_seconds=1.0)

        with self._lock:
            if self._feeding and self._feed_thread and self._feed_thread.is_alive():
                return self._status_locked()
            self._feed_stop.clear()
            self._feeding = True
            self._feed_target = clamped_count
            self._feed_written = 0
            self._feed_interval = clamped_interval
            self._feed_thread = threading.Thread(
                target=self._feed_loop,
                args=(clamped_count, clamped_interval),
                name="phantomai-auto-feeder",
                daemon=True,
            )
            self._feed_thread.start()
            return self._status_locked()

    def stop_auto_feed(self) -> dict[str, Any]:
        """Stop the auto-feed producer early."""
        with self._lock:
            self._feeding = False
            self._feed_stop.set()
            thread = self._feed_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            return self._status_locked()

    def process_next_pending_event(self) -> dict[str, Any] | None:
        """Pull strictly the oldest PENDING row from SQLite, score it, and update status."""
        event = storage.fetch_next_pending_event()
        if event is None:
            return None

        user = demo_data.get_user_by_id(event["user_id"])
        if user is None:
            msg = f"Unknown user_id '{event['user_id']}' in feed row #{event['id']}."
            storage.mark_event_error(event["id"], msg)
            with self._lock:
                self._last_error = msg
            return None

        try:
            incident, alerts = evaluate_and_notify(
                user=user,
                activity=event["activity"],
                sensitivity=event["sensitivity"],
                destination=event["destination"],
                origin=event["source_tag"],
            )
        except Exception as exc:
            msg = str(exc)
            storage.mark_event_error(event["id"], msg)
            with self._lock:
                self._last_error = msg
            raise

        storage.mark_event_processed(event["id"], incident["id"])
        with self._lock:
            self._events_processed += 1
            self._last_event_at = datetime.now(timezone.utc).isoformat()
            self._last_incident_id = incident["id"]
            self._last_error = None
        return {"event_id": event["id"], "incident": incident, "alerts": alerts}

    def step_once(
        self,
        user_id: str | None = None,
        scenario: str | None = None,
    ) -> dict[str, Any]:
        """Enqueue one event into SQLite and immediately process the next PENDING row."""
        user = (
            demo_data.get_user_by_id(user_id)
            if user_id
            else random.choice(demo_data.DEMO_USERS)
        )
        if user is None:
            raise ValueError(f"Unknown demo user: {user_id}")

        ev = generate_demo_event(user, scenario=scenario)
        inserted = storage.insert_activity_event(
            user_id=ev["user_id"],
            activity=ev["activity"],
            sensitivity=ev["sensitivity"],
            destination=ev["destination"],
            source_tag="manual_step",
        )
        processed = self.process_next_pending_event()
        if processed is None:
            return {"event": inserted, "incident": None, "alerts": []}
        return {"event": inserted, **processed}

    def _watch_loop(self) -> None:
        while not self._watch_stop.is_set():
            try:
                result = self.process_next_pending_event()
                # Drain queued rows quickly without stalling between them
                if result is not None:
                    continue
            except Exception as exc:  # pragma: no cover - defensive loop guard
                with self._lock:
                    self._last_error = str(exc)
            with self._lock:
                wait_s = self._watch_interval
            self._watch_stop.wait(timeout=wait_s)

    def _feed_loop(self, target_count: int, interval_seconds: int) -> None:
        # Scripted progression across the 10-count run so reviewers reliably see
        # routine baseline -> rising drift -> Hold -> Block escalation in SQLite.
        scripted_tail = [
            "routine",
            "routine",
            "rising_drift",
            "rising_drift",
            "suspicious_spike",
            "routine",
            "rising_drift",
            "suspicious_spike",
            "severe_exfil",
            "routine",
        ]
        try:
            for idx in range(target_count):
                if self._feed_stop.is_set():
                    break
                # Keep early escalating rows focused on a user so trend warnings trigger clearly
                if idx < 5:
                    user = demo_data.DEMO_USERS[0]
                else:
                    user = demo_data.DEMO_USERS[idx % len(demo_data.DEMO_USERS)]
                scenario = scripted_tail[idx] if idx < len(scripted_tail) else None
                ev = generate_demo_event(user, scenario=scenario)
                storage.insert_activity_event(
                    user_id=ev["user_id"],
                    activity=ev["activity"],
                    sensitivity=ev["sensitivity"],
                    destination=ev["destination"],
                    source_tag="auto_feed",
                )
                with self._lock:
                    self._feed_written += 1
                if idx < target_count - 1:
                    self._feed_stop.wait(timeout=interval_seconds)
        finally:
            with self._lock:
                self._feeding = False

    def _status_locked(self) -> dict[str, Any]:
        counts = storage.count_events_by_status()
        return {
            "running": self._watching,
            "watcher_running": self._watching,
            "interval_seconds": self._watch_interval,
            "events_processed": counts["processed"],
            "session_processed": self._events_processed,
            "last_event_at": self._last_event_at,
            "last_incident_id": self._last_incident_id,
            "last_error": self._last_error,
            "unread_alerts": storage.count_unread_alerts(),
            "feeder_running": self._feeding,
            "feeder_target": self._feed_target,
            "feeder_written": self._feed_written,
            "feeder_interval_seconds": self._feed_interval,
            "feed_counts": counts,
            "db_path": str(storage.get_db_path()),
            "notice": "Local SQLite database feed (no database keys required).",
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()


monitor = ActivityMonitor()
