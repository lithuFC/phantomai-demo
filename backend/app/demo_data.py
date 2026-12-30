"""Demo data for PhantomAI first-review demo.

All users, 5-day normal activity baselines, and activity presets are strictly
fictional demo data.
"""

from __future__ import annotations

ACTIVITY_FIELDS: tuple[str, ...] = (
    "logins",
    "after_hours_logins",
    "usb_connects",
    "files_copied",
    "external_emails",
    "uploads",
)

SENSITIVITY_OPTIONS: dict[str, float] = {
    "Public": 0.10,
    "Internal": 0.40,
    "Confidential": 0.70,
    "Highly Confidential": 1.00,
}

DESTINATION_OPTIONS: dict[str, float] = {
    "Approved storage": 1.00,
    "Unknown": 0.40,
    "Personal upload": 0.10,
}

DEMO_USERS: list[dict] = [
    {
        "id": "u1",
        "name": "Asha Rao",
        "role": "Finance Analyst",
        "department": "Finance",
        "history": [
            {
                "day": "Day 1",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 4,
                "external_emails": 2,
                "uploads": 1,
            },
            {
                "day": "Day 2",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 5,
                "external_emails": 3,
                "uploads": 1,
            },
            {
                "day": "Day 3",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 1,
                "files_copied": 6,
                "external_emails": 2,
                "uploads": 2,
            },
            {
                "day": "Day 4",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 4,
                "external_emails": 1,
                "uploads": 1,
            },
            {
                "day": "Day 5",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 5,
                "external_emails": 2,
                "uploads": 1,
            },
        ],
    },
    {
        "id": "u2",
        "name": "Vikram Nair",
        "role": "Backend Engineer",
        "department": "Engineering",
        "history": [
            {
                "day": "Day 1",
                "logins": 4,
                "after_hours_logins": 1,
                "usb_connects": 0,
                "files_copied": 10,
                "external_emails": 1,
                "uploads": 4,
            },
            {
                "day": "Day 2",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 12,
                "external_emails": 1,
                "uploads": 3,
            },
            {
                "day": "Day 3",
                "logins": 4,
                "after_hours_logins": 1,
                "usb_connects": 0,
                "files_copied": 9,
                "external_emails": 2,
                "uploads": 5,
            },
            {
                "day": "Day 4",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 1,
                "files_copied": 11,
                "external_emails": 1,
                "uploads": 4,
            },
            {
                "day": "Day 5",
                "logins": 4,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 10,
                "external_emails": 1,
                "uploads": 3,
            },
        ],
    },
    {
        "id": "u3",
        "name": "Meera Kulkarni",
        "role": "HR Coordinator",
        "department": "Human Resources",
        "history": [
            {
                "day": "Day 1",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 3,
                "external_emails": 8,
                "uploads": 2,
            },
            {
                "day": "Day 2",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 4,
                "external_emails": 7,
                "uploads": 2,
            },
            {
                "day": "Day 3",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 3,
                "external_emails": 9,
                "uploads": 1,
            },
            {
                "day": "Day 4",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 5,
                "external_emails": 6,
                "uploads": 2,
            },
            {
                "day": "Day 5",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 4,
                "external_emails": 8,
                "uploads": 2,
            },
        ],
    },
    {
        "id": "u4",
        "name": "Rohan Desai",
        "role": "Product Designer",
        "department": "Design",
        "history": [
            {
                "day": "Day 1",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 1,
                "files_copied": 8,
                "external_emails": 3,
                "uploads": 6,
            },
            {
                "day": "Day 2",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 7,
                "external_emails": 2,
                "uploads": 5,
            },
            {
                "day": "Day 3",
                "logins": 3,
                "after_hours_logins": 1,
                "usb_connects": 1,
                "files_copied": 9,
                "external_emails": 4,
                "uploads": 7,
            },
            {
                "day": "Day 4",
                "logins": 2,
                "after_hours_logins": 0,
                "usb_connects": 0,
                "files_copied": 6,
                "external_emails": 2,
                "uploads": 5,
            },
            {
                "day": "Day 5",
                "logins": 3,
                "after_hours_logins": 0,
                "usb_connects": 1,
                "files_copied": 8,
                "external_emails": 3,
                "uploads": 6,
            },
        ],
    },
]

# Four preset scenarios for the Simulate page and final check.
# They represent realistic inputs — outputs are NEVER hardcoded.
ACTIVITY_PRESETS: dict[str, dict] = {
    "normal": {
        "label": "Normal",
        "description": "Routine workday matching the user's 5-day baseline.",
        "activity": {
            "logins": 2,
            "after_hours_logins": 0,
            "usb_connects": 0,
            "files_copied": 5,
            "external_emails": 2,
            "uploads": 1,
        },
        "sensitivity": "Internal",
        "destination": "Approved storage",
    },
    "mildly_unusual": {
        "label": "Mildly unusual",
        "description": "Slight spike in after-hours access, copies, and emails.",
        "activity": {
            "logins": 4,
            "after_hours_logins": 1,
            "usb_connects": 2,
            "files_copied": 14,
            "external_emails": 6,
            "uploads": 4,
        },
        "sensitivity": "Confidential",
        "destination": "Unknown",
    },
    "suspicious": {
        "label": "Suspicious",
        "description": "Multiple after-hours logins, heavy USB/file copying, and external sends.",
        "activity": {
            "logins": 7,
            "after_hours_logins": 3,
            "usb_connects": 4,
            "files_copied": 42,
            "external_emails": 15,
            "uploads": 12,
        },
        "sensitivity": "Confidential",
        "destination": "Personal upload",
    },
    "severe": {
        "label": "Severe",
        "description": "Extreme bulk exfiltration indicators well above baseline.",
        "activity": {
            "logins": 14,
            "after_hours_logins": 7,
            "usb_connects": 9,
            "files_copied": 180,
            "external_emails": 45,
            "uploads": 38,
        },
        "sensitivity": "Highly Confidential",
        "destination": "Personal upload",
    },
}


def get_user_by_id(user_id: str) -> dict | None:
    """Return the demo user dictionary matching user_id, or None."""
    for user in DEMO_USERS:
        if user["id"] == user_id:
            return user
    return None
