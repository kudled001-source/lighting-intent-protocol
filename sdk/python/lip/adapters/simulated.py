"""Simulated adapter for demos and the conformance suite.

It maps intents to plausible parameters, clamps them to the device's declared
ranges, enforces hard constraints, and keeps an in-memory device state so an
end-to-end demo can run without any real hardware.
"""

from __future__ import annotations

from ..errors import ConstraintError
from ..models import Action, Capability, Intent
from .base import Adapter

# Mood presets (illuminance in lux, CCT in Kelvin).
_MOODS = {
    "focus": {"target_lx": 500, "cct_k": 5000},
    "relax": {"target_lx": 180, "cct_k": 2700},
    "energize": {"target_lx": 650, "cct_k": 6000},
}

_PHASES = {
    "morning": {"target_lx": 400, "cct_k": 5500},
    "day": {"target_lx": 500, "cct_k": 5000},
    "evening": {"target_lx": 200, "cct_k": 3000},
    "night": {"target_lx": 80, "cct_k": 2200},
}


class SimulatedAdapter(Adapter):
    name = "simulated"

    def __init__(self) -> None:
        self.state: dict[str, dict] = {}

    def _cap(self, capability: Capability, intent_type: str) -> dict:
        for entry in capability.capabilities:
            if entry.get("intent") == intent_type:
                return entry
        return {}

    def map(self, intent: Intent, capability: Capability) -> Action:
        entry = self._cap(capability, intent.intent)
        params: dict = {}

        if intent.intent == "atmosphere":
            mood = intent.value if isinstance(intent.value, str) else "focus"
            params = dict(_MOODS.get(mood, _MOODS["focus"]))
        elif intent.intent == "illuminance":
            if isinstance(intent.value, dict):
                params = {
                    "target_lx": intent.value.get("target_lx", 400),
                    "cct_k": intent.value.get("cct_k", 4000),
                }
            elif isinstance(intent.value, (int, float)):
                params = {"target_lx": float(intent.value), "cct_k": 4000}
            else:
                params = {"target_lx": 400, "cct_k": 4000}
        elif intent.intent == "circadian":
            phase = intent.value if isinstance(intent.value, str) else "day"
            params = dict(_PHASES.get(phase, _PHASES["day"]))
        elif intent.intent == "accent":
            params = {"target_lx": 400, "contrast_ratio": 3.0}
            if isinstance(intent.value, dict):
                params.update(intent.value)
        elif intent.intent == "energy":
            floor = intent.value.get("comfort_floor", 200) if isinstance(intent.value, dict) else 200
            params = {"target_lx": max(100, floor), "cct_k": 4000}
        elif intent.intent == "release":
            params = {"target_lx": 400, "cct_k": 4000, "release": True}
        else:
            params = {}

        params = self._clamp(params, entry, capability, intent)
        return Action(
            device_id=capability.id,
            intent=intent.intent,
            params=params,
            bridge=dict(capability.bridge),
        )

    def _clamp(
        self,
        params: dict,
        entry: dict,
        capability: Capability,
        intent: Intent,
    ) -> dict:
        """Clamp to declared ranges and enforce hard constraints (spec §2, §5 rule 1)."""
        out = dict(params)
        # Illuminance range
        if "target_lx" in out and "range_lx" in entry:
            lo, hi = entry["range_lx"]
            if out["target_lx"] < lo or out["target_lx"] > hi:
                out["target_lx"] = min(max(out["target_lx"], lo), hi)
                out.setdefault("clamped", []).append("target_lx")
        # CCT range
        spectrum = entry.get("spectrum", {})
        if "cct_k" in out and "cct_k" in spectrum:
            lo, hi = spectrum["cct_k"]
            if out["cct_k"] < lo or out["cct_k"] > hi:
                out["cct_k"] = min(max(out["cct_k"], lo), hi)
                out.setdefault("clamped", []).append("cct_k")
        # CRI minimum
        if "cri_min" in spectrum:
            out["cri_min"] = spectrum["cri_min"]

        # Hard constraints — never overridden by an intent.
        constraints = capability.constraints
        max_power = constraints.get("max_power_w")
        # energy_budget_w is an intent-level soft constraint (used for tie-breaking
        # across targets), NOT a per-luminaire hard cap — so it is not compared
        # against a single device's max_power_w here.
        if max_power is not None:
            out["max_power_w"] = max_power
        if "photobiological_risk_group" in constraints:
            out["risk_group"] = constraints["photobiological_risk_group"]
        return out

    def apply(self, action: Action) -> dict:
        self.state[action.device_id] = {
            "intent": action.intent,
            "params": action.params,
            "bridge": action.bridge,
        }
        return {"device_id": action.device_id, "applied": True, "state": dict(self.state[action.device_id])}
