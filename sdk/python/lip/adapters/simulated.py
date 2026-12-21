"""Simulated adapter for demos and the conformance suite.

Maps intents to plausible parameters (via the shared param_mapping module),
keeps in-memory device state and needs no hardware.
"""

from __future__ import annotations

from ..models import Action, Capability, Intent
from .base import Adapter
from .param_mapping import capability_entry, clamp_params, intent_to_params


class SimulatedAdapter(Adapter):
    name = "simulated"

    def __init__(self) -> None:
        self.state: dict[str, dict] = {}

    def map(self, intent: Intent, capability: Capability) -> Action:
        entry = capability_entry(capability, intent.intent)
        params = clamp_params(intent_to_params(intent), entry, capability)
        return Action(
            device_id=capability.id,
            intent=intent.intent,
            params=params,
            bridge=dict(capability.bridge),
        )

    def apply(self, action: Action) -> dict:
        self.state[action.device_id] = {
            "intent": action.intent,
            "params": action.params,
            "bridge": action.bridge,
        }
        return {
            "device_id": action.device_id,
            "applied": True,
            "state": dict(self.state[action.device_id]),
        }
