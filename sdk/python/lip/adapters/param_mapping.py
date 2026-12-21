"""Shared semantic-to-physical parameter mapping (spec §5 intent vocabulary).

Both the simulated adapter and real hardware adapters use this module so the
meaning of an intent (e.g. `atmosphere=focus`) is identical regardless of the
underlying transport. Protocol adapters only translate these physical values
(target_lx, cct_k) into their own wire commands.
"""

from __future__ import annotations

from typing import Any

from ..models import Capability, Intent

# Mood presets: illuminance (lx) and correlated colour temperature (K).
MOOD_PRESETS: dict[str, dict[str, float]] = {
    "focus": {"target_lx": 500, "cct_k": 5000},
    "relax": {"target_lx": 180, "cct_k": 2700},
    "energize": {"target_lx": 650, "cct_k": 6000},
}

CIRCADIAN_PRESETS: dict[str, dict[str, float]] = {
    "morning": {"target_lx": 400, "cct_k": 5500},
    "day": {"target_lx": 500, "cct_k": 5000},
    "evening": {"target_lx": 200, "cct_k": 3000},
    "night": {"target_lx": 80, "cct_k": 2200},
}

DEFAULT_LX = 400
DEFAULT_CCT = 4000


def intent_to_params(intent: Intent) -> dict[str, Any]:
    """Map a LIP intent to physical parameters (before capability clamping)."""
    if intent.intent == "atmosphere":
        mood = intent.value if isinstance(intent.value, str) else "focus"
        return dict(MOOD_PRESETS.get(mood, MOOD_PRESETS["focus"]))
    if intent.intent == "illuminance":
        if isinstance(intent.value, dict):
            return {
                "target_lx": intent.value.get("target_lx", DEFAULT_LX),
                "cct_k": intent.value.get("cct_k", DEFAULT_CCT),
            }
        if isinstance(intent.value, (int, float)):
            return {"target_lx": float(intent.value), "cct_k": DEFAULT_CCT}
        return {"target_lx": DEFAULT_LX, "cct_k": DEFAULT_CCT}
    if intent.intent == "circadian":
        phase = intent.value if isinstance(intent.value, str) else "day"
        return dict(CIRCADIAN_PRESETS.get(phase, CIRCADIAN_PRESETS["day"]))
    if intent.intent == "accent":
        params: dict[str, Any] = {"target_lx": 400, "contrast_ratio": 3.0}
        if isinstance(intent.value, dict):
            params.update(intent.value)
        return params
    if intent.intent == "energy":
        floor = intent.value.get("comfort_floor", 200) if isinstance(intent.value, dict) else 200
        return {"target_lx": max(100, floor), "cct_k": DEFAULT_CCT}
    if intent.intent == "release":
        return {"target_lx": DEFAULT_LX, "cct_k": DEFAULT_CCT, "release": True}
    return {}


def capability_entry(capability: Capability, intent_type: str) -> dict[str, Any]:
    """Return the capability entry declaring support for an intent type."""
    for entry in capability.capabilities:
        if entry.get("intent") == intent_type:
            return entry
    return {}


def clamp_params(
    params: dict[str, Any], entry: dict[str, Any], capability: Capability
) -> dict[str, Any]:
    """Clamp physical values to the device's declared ranges and record hard
    constraints. Safety constraints are never overridden by an intent (spec §2)."""
    out = dict(params)
    if "target_lx" in out and "range_lx" in entry:
        lo, hi = entry["range_lx"]
        if out["target_lx"] < lo or out["target_lx"] > hi:
            out["target_lx"] = min(max(out["target_lx"], lo), hi)
            out.setdefault("clamped", []).append("target_lx")
    spectrum = entry.get("spectrum", {})
    if "cct_k" in out and "cct_k" in spectrum:
        lo, hi = spectrum["cct_k"]
        if out["cct_k"] < lo or out["cct_k"] > hi:
            out["cct_k"] = min(max(out["cct_k"], lo), hi)
            out.setdefault("clamped", []).append("cct_k")
    if "cri_min" in spectrum:
        out["cri_min"] = spectrum["cri_min"]

    constraints = capability.constraints
    if constraints.get("max_power_w") is not None:
        out["max_power_w"] = constraints["max_power_w"]
    if "photobiological_risk_group" in constraints:
        out["risk_group"] = constraints["photobiological_risk_group"]
    return out


def normalized_level(params: dict[str, Any], entry: dict[str, Any]) -> float:
    """Normalise target_lx to 0..1 within the declared range (used by DALI/DMX)."""
    lx = params.get("target_lx", DEFAULT_LX)
    range_lx = entry.get("range_lx") or [100, 750]
    lo, hi = range_lx
    if hi <= lo:
        return 1.0
    return min(max((lx - lo) / (hi - lo), 0.0), 1.0)
