"""Matter protocol adapter skeleton (spec §7).

Translates a LIP intent into Matter cluster commands for a dimmable/colour
temperature lighting endpoint. SKELETON: cluster/attribute mapping is real and
testable; the Matter fabric/controller is abstracted behind a Transport.

Matter clusters used:
  - OnOff (0x0006): On / Off
  - LevelControl (0x0008): MoveToLevelWithOnOff, level 0..254
  - ColorControl (0x0300): MoveToColorTemperature, ColorTemperatureMireds

bridge.address format: "endpointId" or "nodeId/endpointId" (e.g. "1" or "0x1234/1").
"""

from __future__ import annotations

import re
from typing import Any

from ..models import Action, Capability, DeviceCommand, Intent
from .base import Adapter
from .param_mapping import capability_entry, clamp_params, intent_to_params, normalized_level
from .transport import LoggingTransport, Transport

MATTER_MAX_LEVEL = 254
CLUSTER_ONOFF = 0x0006
CLUSTER_LEVEL = 0x0008
CLUSTER_COLOR = 0x0300


def parse_endpoint(address: str) -> dict[str, Any]:
    """Parse node/endpoint from bridge.address (e.g. '1' or '0x1234/1')."""
    parts = (address or "1").split("/")
    endpoint = parts[-1]
    if not re.fullmatch(r"\d+", endpoint):
        raise ValueError(f"Cannot parse Matter endpoint from {address!r}")
    node = parts[0] if len(parts) > 1 else None
    return {"node": node, "endpoint": int(endpoint)}


def level_to_matter(params: dict[str, Any], entry: dict[str, Any]) -> int:
    normalised = normalized_level(params, entry)
    return max(1, min(MATTER_MAX_LEVEL, round(normalised * MATTER_MAX_LEVEL)))


class MatterAdapter(Adapter):
    """Matter adapter skeleton. Inject a Transport bound to a Matter controller."""

    name = "matter"

    def __init__(self, transport: Transport | None = None) -> None:
        self.transport = transport or LoggingTransport()

    def map(self, intent: Intent, capability: Capability) -> Action:
        entry = capability_entry(capability, intent.intent)
        params = clamp_params(intent_to_params(intent), entry, capability)
        ep = parse_endpoint(capability.bridge.get("address", "1"))

        commands: list[dict[str, Any]] = []
        if params.get("release"):
            commands.append({"cluster": CLUSTER_ONOFF, "command": "Off", "fields": {}})
        else:
            level = level_to_matter(params, entry)
            commands.append(
                {
                    "cluster": CLUSTER_LEVEL,
                    "command": "MoveToLevelWithOnOff",
                    "fields": {"level": level, "transitionTime": 0},
                }
            )
            if "cct_k" in params:
                mired = round(1_000_000 / params["cct_k"]) if params["cct_k"] > 0 else 370
                commands.append(
                    {
                        "cluster": CLUSTER_COLOR,
                        "command": "MoveToColorTemperature",
                        "fields": {"colorTemperatureMireds": mired, "transitionTime": 0},
                    }
                )

        primary = commands[0]
        command = DeviceCommand(
            protocol="matter",
            address=capability.bridge.get("address", "1"),
            opcode=primary["command"],
            params=params,
            raw={
                "node": ep["node"],
                "endpoint": ep["endpoint"],
                "commands": commands,
            },
        )
        return Action(
            device_id=capability.id,
            intent=intent.intent,
            params=params,
            bridge=dict(capability.bridge),
            command=command,
        )

    def apply(self, action: Action) -> dict:
        if action.command is None:
            raise ValueError("MatterAdapter.apply requires an Action with a command")
        return self.transport.send(action.command)
