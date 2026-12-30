"""Behavioral anomaly scorer for PhantomAI (Gemini API required).

Contract:
    score(history, today) -> {"anomaly": float (0..1), "reasons": list[str] (<=3), "source": str}

This module is intentionally isolated so an LSTM Autoencoder can replace the
Gemini API stand-in later without modifying the API, fuzzy engine, or frontend.

IMPORTANT:
- A valid GEMINI_API_KEY in backend/.env is REQUIRED. There is no offline fallback.
- The scorer evaluates ONLY behavioral deviation (today vs 5-day history).
- It never receives data sensitivity, destination, or trust level, and it never
  decides the final risk score or action.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

ACTIVITY_FIELDS: tuple[str, ...] = (
    "logins",
    "after_hours_logins",
    "usb_connects",
    "files_copied",
    "external_emails",
    "uploads",
)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"


class ScorerError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing, the API call fails, or output is invalid."""


class AnomalyScoreSchema(BaseModel):
    """Structured output schema sent to the Gemini API."""

    anomaly: float = Field(
        ...,
        description="Behavioral anomaly score strictly between 0.0 (normal) and 1.0 (highly anomalous).",
    )
    reasons: list[str] = Field(
        ...,
        description="Up to 3 concise plain-English reasons explaining how today deviates from the 5-day baseline.",
    )


def _validate_output(anomaly: Any, reasons: Any, source: str) -> dict[str, Any]:
    """Validate scorer output contract strictly."""
    if isinstance(anomaly, bool) or not isinstance(anomaly, (int, float)):
        raise ScorerError(f"Scorer returned non-numeric anomaly value: {anomaly!r}")
    anomaly_f = float(anomaly)
    if math.isnan(anomaly_f) or math.isinf(anomaly_f):
        raise ScorerError(f"Scorer returned non-finite anomaly value: {anomaly!r}")
    if anomaly_f < 0.0 or anomaly_f > 1.0:
        raise ScorerError(
            f"Scorer returned out-of-range anomaly value {anomaly_f}; expected 0.0 to 1.0."
        )

    if not isinstance(reasons, list):
        raise ScorerError(f"Scorer returned non-list reasons: {reasons!r}")

    cleaned_reasons = [str(r).strip() for r in reasons if str(r).strip()][:3]
    if not cleaned_reasons:
        cleaned_reasons = ["Activity evaluated against the 5-day behavioral baseline."]

    return {
        "anomaly": round(anomaly_f, 4),
        "reasons": cleaned_reasons,
        "source": source,
    }


def _strip_activity(day_record: dict[str, Any]) -> dict[str, int]:
    return {field: int(day_record.get(field, 0)) for field in ACTIVITY_FIELDS}


def _build_prompt(history: list[dict[str, Any]], today: dict[str, Any]) -> str:
    clean_history = [
        {"day": h.get("day", f"Day {idx + 1}"), **_strip_activity(h)}
        for idx, h in enumerate(history)
    ]
    clean_today = _strip_activity(today)
    return (
        "You are an insider-threat behavioral anomaly scorer.\n"
        "Compare TODAY's activity counts against the user's 5-day NORMAL baseline.\n"
        "Score ONLY behavioral deviation from 0.0 (completely typical) to 1.0 (extreme anomaly).\n"
        "Do NOT consider data sensitivity, destination, risk levels, or security actions.\n\n"
        "Calibration guide:\n"
        "- 0.00 to 0.20: Matches baseline closely (small day-to-day jitter).\n"
        "- 0.21 to 0.45: Noticeably higher on 1-2 metrics, mildly unusual.\n"
        "- 0.46 to 0.75: Clear multi-metric spike or unusual after-hours/USB/upload activity.\n"
        "- 0.76 to 1.00: Extreme surge across multiple exfiltration-related counts.\n\n"
        f"5-DAY BASELINE:\n{json.dumps(clean_history, indent=2)}\n\n"
        f"TODAY'S ACTIVITY:\n{json.dumps(clean_today, indent=2)}\n\n"
        "Return JSON matching the schema with 'anomaly' (float 0.0-1.0) and "
        "'reasons' (up to 3 short, specific factual sentences mentioning the counts)."
    )


def score(history: list[dict[str, Any]], today: dict[str, Any]) -> dict[str, Any]:
    """Score today's behavioral activity against the 5-day normal history using Gemini.

    Always reloads backend/.env check via os.getenv so a missing key fails immediately
    with ScorerError (no offline fallback).
    """
    load_dotenv(override=False)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ScorerError(
            "GEMINI_API_KEY is required and not set in backend/.env. "
            "Add your real Gemini API key to backend/.env and restart the backend."
        )

    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ScorerError("google-genai package is not installed.") from exc

    prompt = _build_prompt(history, today)

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=AnomalyScoreSchema,
            ),
        )
    except Exception as exc:
        raise ScorerError(f"Gemini API request failed ({model}): {exc}") from exc

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise ScorerError("Gemini API returned an empty response.")

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ScorerError(f"Gemini API returned invalid JSON: {exc}") from exc

    if not isinstance(parsed, dict) or "anomaly" not in parsed or "reasons" not in parsed:
        raise ScorerError(f"Gemini API JSON missing required fields: {parsed!r}")

    return _validate_output(parsed["anomaly"], parsed["reasons"], source=f"gemini ({model})")
