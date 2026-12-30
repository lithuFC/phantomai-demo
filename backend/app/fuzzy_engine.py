"""Mamdani fuzzy inference engine for PhantomAI using scikit-fuzzy.

Inputs (0.0 to 1.0):
    - anomaly
    - sensitivity
    - trust

Output (0 to 100):
    - risk (centroid defuzzification)

Action thresholds:
    - risk < 30: Allow
    - 30 <= risk < 50: Warn
    - 50 <= risk < 75: Hold
    - risk >= 75: Block
"""

from __future__ import annotations

import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

SENSITIVITY_MAP: dict[str, float] = {
    "Public": 0.10,
    "Internal": 0.40,
    "Confidential": 0.70,
    "Highly Confidential": 1.00,
}

TRUST_MAP: dict[str, float] = {
    "Approved storage": 1.00,
    "Unknown": 0.40,
    "Personal upload": 0.10,
}

TERM_MAP: dict[str, str] = {
    "L": "Low",
    "M": "Medium",
    "H": "High",
    "C": "Critical",
}

# Exact 27-rule matrix:
# Key: (anomaly_term, sensitivity_term)
# Value: (trust_High_output, trust_Medium_output, trust_Low_output)
RULE_TABLE: dict[tuple[str, str], tuple[str, str, str]] = {
    ("Low", "Low"): ("L", "L", "L"),
    ("Low", "Medium"): ("L", "L", "M"),
    ("Low", "High"): ("L", "M", "H"),
    ("Medium", "Low"): ("L", "M", "M"),
    ("Medium", "Medium"): ("M", "M", "H"),
    ("Medium", "High"): ("M", "H", "C"),
    ("High", "Low"): ("M", "M", "H"),
    ("High", "Medium"): ("M", "H", "C"),
    ("High", "High"): ("H", "C", "C"),
}

TRUST_LEVELS: tuple[str, ...] = ("High", "Medium", "Low")


def _build_control_system() -> ctrl.ControlSystem:
    """Build and return the 27-rule Mamdani fuzzy control system."""
    unit_universe = np.linspace(0.0, 1.0, 1001)
    risk_universe = np.linspace(0.0, 100.0, 1001)

    anomaly = ctrl.Antecedent(unit_universe, "anomaly")
    sensitivity = ctrl.Antecedent(unit_universe, "sensitivity")
    trust = ctrl.Antecedent(unit_universe, "trust")
    risk = ctrl.Consequent(risk_universe, "risk", defuzzify_method="centroid")

    # Input membership functions
    for var in (anomaly, sensitivity, trust):
        var["Low"] = fuzz.trapmf(unit_universe, [0.0, 0.0, 0.2, 0.45])
        var["Medium"] = fuzz.trimf(unit_universe, [0.25, 0.5, 0.75])
        var["High"] = fuzz.trapmf(unit_universe, [0.55, 0.8, 1.0, 1.0])

    # Output membership functions (0-100)
    risk["Low"] = fuzz.trapmf(risk_universe, [0.0, 0.0, 15.0, 35.0])
    risk["Medium"] = fuzz.trimf(risk_universe, [25.0, 40.0, 55.0])
    risk["High"] = fuzz.trimf(risk_universe, [50.0, 62.0, 75.0])
    risk["Critical"] = fuzz.trapmf(risk_universe, [70.0, 85.0, 100.0, 100.0])

    rules: list[ctrl.Rule] = []
    for (anom_term, sens_term), outputs in RULE_TABLE.items():
        for trust_term, out_code in zip(TRUST_LEVELS, outputs):
            out_term = TERM_MAP[out_code]
            rules.append(
                ctrl.Rule(
                    anomaly[anom_term] & sensitivity[sens_term] & trust[trust_term],
                    risk[out_term],
                )
            )

    if len(rules) != 27:
        raise ValueError(f"Expected 27 fuzzy rules, built {len(rules)}.")

    return ctrl.ControlSystem(rules)


_CONTROL_SYSTEM = _build_control_system()


def risk_to_action(risk: float) -> str:
    """Map a numeric risk score (0-100) to an enforcement action."""
    if risk < 30.0:
        return "Allow"
    if risk < 50.0:
        return "Warn"
    if risk < 75.0:
        return "Hold"
    return "Block"


def _validate_unit(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number between 0 and 1, got {value!r}.")
    v = float(value)
    if np.isnan(v) or np.isinf(v) or v < 0.0 or v > 1.0:
        raise ValueError(f"{name} must be within [0.0, 1.0], got {v}.")
    return v


def evaluate(anomaly: float, sensitivity: float, trust: float) -> dict:
    """Run Mamdani centroid inference and return risk score, action, and rule context."""
    a = _validate_unit("anomaly", anomaly)
    s = _validate_unit("sensitivity", sensitivity)
    t = _validate_unit("trust", trust)

    sim = ctrl.ControlSystemSimulation(_CONTROL_SYSTEM)
    sim.input["anomaly"] = a
    sim.input["sensitivity"] = s
    sim.input["trust"] = t
    sim.compute()

    risk_score = float(sim.output["risk"])
    risk_score = max(0.0, min(100.0, risk_score))
    risk_rounded = round(risk_score, 2)

    return {
        "risk": risk_rounded,
        "action": risk_to_action(risk_rounded),
    }


def list_rules() -> list[dict[str, str]]:
    """Return all 27 rules as structured dictionaries for inspection/testing."""
    result: list[dict[str, str]] = []
    for (anom_term, sens_term), outputs in RULE_TABLE.items():
        for trust_term, out_code in zip(TRUST_LEVELS, outputs):
            result.append(
                {
                    "anomaly": anom_term,
                    "sensitivity": sens_term,
                    "trust": trust_term,
                    "output_code": out_code,
                    "output": TERM_MAP[out_code],
                }
            )
    return result
