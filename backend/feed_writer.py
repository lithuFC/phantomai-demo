"""Standalone external DB feeder for PhantomAI.

Writes fictional demo activity rows directly into backend/data/phantomai.db
(table: activity_events, status='PENDING') WITHOUT calling the FastAPI server.
This proves the PhantomAI DB watcher genuinely detects new database writes.

Usage (from backend/ with .venv active):
    python feed_writer.py --count 10 --interval 2
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import demo_data, monitor, storage  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Insert demo feed rows directly into SQLite.")
    parser.add_argument("--count", type=int, default=10, help="Number of rows to insert (default: 10)")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between rows (default: 2)")
    args = parser.parse_args()

    print(f"Writing {args.count} rows to SQLite DB: {storage.get_db_path()}")
    scenarios = [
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
    for idx in range(args.count):
        user = demo_data.DEMO_USERS[0] if idx < 5 else demo_data.DEMO_USERS[idx % len(demo_data.DEMO_USERS)]
        scenario = scenarios[idx] if idx < len(scenarios) else None
        ev = monitor.generate_demo_event(user, scenario=scenario)
        row = storage.insert_activity_event(
            user_id=ev["user_id"],
            activity=ev["activity"],
            sensitivity=ev["sensitivity"],
            destination=ev["destination"],
            source_tag="external_script",
        )
        print(
            f"[{idx + 1}/{args.count}] Inserted event #{row['id']} "
            f"user={user['name']} sens={row['sensitivity']} dest={row['destination']} status=PENDING"
        )
        if idx < args.count - 1:
            time.sleep(max(0.1, args.interval))

    print("Done inserting feed rows.")


if __name__ == "__main__":
    main()
