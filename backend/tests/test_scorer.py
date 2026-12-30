"""Unit tests for the behavioral anomaly scorer contract."""

from __future__ import annotations

import pytest

from app import demo_data, scorer


SAMPLE_HISTORY = demo_data.DEMO_USERS[0]["history"]
SAMPLE_NORMAL = demo_data.ACTIVITY_PRESETS["normal"]["activity"]
SAMPLE_SEVERE = demo_data.ACTIVITY_PRESETS["severe"]["activity"]


def test_offline_fallback_disabled_by_default_raises_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DEMO_OFFLINE", "false")
    with pytest.raises(scorer.ScorerError):
        scorer.score(SAMPLE_HISTORY, SAMPLE_NORMAL)


def test_offline_fallback_enabled_labels_source(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DEMO_OFFLINE", "true")
    normal = scorer.score(SAMPLE_HISTORY, SAMPLE_NORMAL)
    severe = scorer.score(SAMPLE_HISTORY, SAMPLE_SEVERE)

    for result in (normal, severe):
        assert 0.0 <= result["anomaly"] <= 1.0
        assert isinstance(result["reasons"], list)
        assert 1 <= len(result["reasons"]) <= 3
        assert result["source"] == "offline fallback"

    assert severe["anomaly"] > normal["anomaly"]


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
