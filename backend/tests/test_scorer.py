"""Unit tests for the Gemini-only behavioral anomaly scorer contract."""

from __future__ import annotations

import json
import types as pytypes

import pytest

from app import demo_data, scorer


SAMPLE_HISTORY = demo_data.DEMO_USERS[0]["history"]
SAMPLE_NORMAL = demo_data.ACTIVITY_PRESETS["normal"]["activity"]


def test_missing_api_key_always_raises_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Even if DEMO_OFFLINE=true is set, there is no offline fallback anymore.
    monkeypatch.setenv("DEMO_OFFLINE", "true")
    with pytest.raises(scorer.ScorerError, match="GEMINI_API_KEY is required"):
        scorer.score(SAMPLE_HISTORY, SAMPLE_NORMAL)


def test_placeholder_api_key_raises_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    with pytest.raises(scorer.ScorerError, match="GEMINI_API_KEY is required"):
        scorer.score(SAMPLE_HISTORY, SAMPLE_NORMAL)


def test_gemini_structured_call_parsed_and_validated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-value")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    captured = {}

    class FakeModels:
        def generate_content(self, model, contents, config):
            captured["model"] = model
            captured["temperature"] = config.temperature
            captured["mime"] = config.response_mime_type
            captured["schema"] = config.response_schema
            payload = {
                "anomaly": 0.42,
                "reasons": ["Reason 1", "Reason 2", "Reason 3", "Reason 4"],
            }
            return pytypes.SimpleNamespace(text=json.dumps(payload))

    class FakeClient:
        def __init__(self, api_key):
            captured["api_key"] = api_key
            self.models = FakeModels()

    import google.genai as genai_mod

    monkeypatch.setattr(genai_mod, "Client", FakeClient)

    result = scorer.score(SAMPLE_HISTORY, SAMPLE_NORMAL)
    assert captured["api_key"] == "test-key-value"
    assert captured["model"] == "gemini-3.8-flash"
    assert captured["temperature"] == 0.0
    assert captured["mime"] == "application/json"
    assert captured["schema"] is scorer.AnomalyScoreSchema
    assert result == {
        "anomaly": 0.42,
        "reasons": ["Reason 1", "Reason 2", "Reason 3"],
        "source": "gemini (gemini-3.8-flash)",
    }


def test_validate_output_enforces_range_and_limit():
    valid = scorer._validate_output(0.75, ["r1", "r2", "r3", "r4"], "gemini (test)")
    assert valid["anomaly"] == 0.75
    assert valid["reasons"] == ["r1", "r2", "r3"]
    assert valid["source"] == "gemini (test)"

    with pytest.raises(scorer.ScorerError):
        scorer._validate_output(1.2, ["too high"], "gemini (test)")

    with pytest.raises(scorer.ScorerError):
        scorer._validate_output(-0.1, ["too low"], "gemini (test)")

    with pytest.raises(scorer.ScorerError):
        scorer._validate_output(True, ["bool invalid"], "gemini (test)")

    with pytest.raises(scorer.ScorerError):
        scorer._validate_output(float("nan"), ["nan"], "gemini (test)")
