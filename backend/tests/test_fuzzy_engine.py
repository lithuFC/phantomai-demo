"""Unit tests for the 27-rule Mamdani fuzzy engine and action boundaries."""

from __future__ import annotations

import numpy as np
import pytest
import skfuzzy as fuzz

from app.fuzzy_engine import (
    RULE_TABLE,
    SENSITIVITY_MAP,
    TERM_MAP,
    TRUST_LEVELS,
    TRUST_MAP,
    evaluate,
    list_rules,
    risk_to_action,
)

# Representative core values where membership is 1.0 in exactly one set
# (Low trap[0,0,0.2,0.45], Medium tri[0.25,0.5,0.75], High trap[0.55,0.8,1,1]).
INPUT_CORE = {
    "Low": 0.1,
    "Medium": 0.5,
    "High": 0.9,
}


def _expected_singleton_centroid(out_term: str) -> float:
    """Compute exact centroid of a single output fuzzy set clipped at firing strength 1.0."""
    u = np.linspace(0.0, 100.0, 1001)
    mfs = {
        "Low": fuzz.trapmf(u, [0.0, 0.0, 15.0, 35.0]),
        "Medium": fuzz.trimf(u, [25.0, 40.0, 55.0]),
        "High": fuzz.trimf(u, [50.0, 62.0, 75.0]),
        "Critical": fuzz.trapmf(u, [70.0, 85.0, 100.0, 100.0]),
    }
    return float(fuzz.defuzz(u, mfs[out_term], "centroid"))


EXPECTED_CENTROIDS = {
    code: _expected_singleton_centroid(term) for code, term in TERM_MAP.items()
}


def test_rule_count_and_mappings():
    assert len(list_rules()) == 27
    assert SENSITIVITY_MAP == {
        "Public": 0.10,
        "Internal": 0.40,
        "Confidential": 0.70,
        "Highly Confidential": 1.00,
    }
    assert TRUST_MAP == {
        "Approved storage": 1.00,
        "Unknown": 0.40,
        "Personal upload": 0.10,
    }


@pytest.mark.parametrize(
    "anom_term,sens_term,trust_term,expected_code",
    [
        (anom, sens, trust, code)
        for (anom, sens), codes in RULE_TABLE.items()
        for trust, code in zip(TRUST_LEVELS, codes)
    ],
)
def test_all_27_rules_exact_centroid(
    anom_term: str, sens_term: str, trust_term: str, expected_code: str
):
    result = evaluate(
        anomaly=INPUT_CORE[anom_term],
        sensitivity=INPUT_CORE[sens_term],
        trust=INPUT_CORE[trust_term],
    )
    expected_risk = EXPECTED_CENTROIDS[expected_code]
    assert result["risk"] == pytest.approx(expected_risk, abs=0.25), (
        f"Rule ({anom_term}, {sens_term}, {trust_term}) -> {expected_code}: "
        f"expected ~{expected_risk:.2f}, got {result['risk']}"
    )
    assert result["action"] == risk_to_action(result["risk"])


def test_output_centroid_ordering():
    assert EXPECTED_CENTROIDS["L"] < 30.0
    assert 30.0 <= EXPECTED_CENTROIDS["M"] < 50.0
    assert 50.0 <= EXPECTED_CENTROIDS["H"] < 75.0
    assert EXPECTED_CENTROIDS["C"] >= 75.0


@pytest.mark.parametrize(
    "risk,expected_action",
    [
        (0.0, "Allow"),
        (15.0, "Allow"),
        (29.99, "Allow"),
        (30.0, "Warn"),
        (40.0, "Warn"),
        (49.99, "Warn"),
        (50.0, "Hold"),
        (62.5, "Hold"),
        (74.99, "Hold"),
        (75.0, "Block"),
        (85.0, "Block"),
        (100.0, "Block"),
    ],
)
def test_action_thresholds(risk: float, expected_action: str):
    assert risk_to_action(risk) == expected_action


def test_input_boundary_values():
    low_edge = evaluate(0.0, 0.0, 1.0)
    high_edge = evaluate(1.0, 1.0, 0.0)
    assert 0.0 <= low_edge["risk"] < 30.0
    assert low_edge["action"] == "Allow"
    assert 75.0 <= high_edge["risk"] <= 100.0
    assert high_edge["action"] == "Block"


@pytest.mark.parametrize(
    "args",
    [
        (-0.01, 0.5, 0.5),
        (1.01, 0.5, 0.5),
        (0.5, -0.1, 0.5),
        (0.5, 1.1, 0.5),
        (0.5, 0.5, -0.5),
        (0.5, 0.5, 1.5),
        (float("nan"), 0.5, 0.5),
        (0.5, float("inf"), 0.5),
    ],
)
def test_invalid_inputs_rejected(args):
    with pytest.raises(ValueError):
        evaluate(*args)


def test_monotonicity_across_anomaly_and_trust():
    # Holding sensitivity fixed at Confidential (0.70) and trust at Unknown (0.40),
    # raising anomaly must not decrease risk.
    scores = [evaluate(a, 0.70, 0.40)["risk"] for a in [0.05, 0.3, 0.5, 0.7, 0.95]]
    assert scores == sorted(scores)

    # Lowering trust (from Approved storage 1.00 to Personal upload 0.10) must not decrease risk.
    trust_scores = [evaluate(0.55, 0.70, t)["risk"] for t in [1.00, 0.40, 0.10]]
    assert trust_scores == sorted(trust_scores)
