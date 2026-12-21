"""DALI / D4i protocol adapter skeleton (spec §7).

Translates a LIP intent into DALI commands. This is a SKELETON: command
mapping and frame structure are real and testable, but the physical bus is
abstracted behind a Transport. Wire a real DALI gateway (e.g. a serial/USB
interface) by injecting a Transport whose send() writes the encoded frame.

DALI concepts used:
  - Short address 0..63  (bridge.address like "A:12")
  - DAPC  (Direct Arc Power Control)   -> level 0..254, logarithmic dimming
  - DT8 Tc (Colour Temperature)        -> Move to colour temperature (mired)
  - OFF / RECALL MAX / SCENE           -> special commands
"""

from __future__ import annotations

import re
from typing import Any

from ..models import Action, Capability, DeviceCommand, Intent
from .base import Adapter
from .param_mapping import capability_entry, clamp_params, intent_to_params, normalized_level
from .transport import LoggingTransport, Transport

DALI_MAX_LEVEL = 254


def parse_short_address(address: str) -> int:
    """Parse a DALI short address from bridge.address formats like 'A:12' or '12'."""
    m = re.search(r"(\d+)", address or "")
    if not m:
        raise ValueError(f"Cannot parse DALI short address from {address!r}")
    value = int(m.group(1))
    if not 0 <= value <= 63:
        raise ValueError(f"DALI short address out of range 0..63: {value}")
    return value


def lux_to_dali_level(params: dict[str, Any], entry: dict[str, Any]) -> int:
    """Map target_lx to a DALI DAPC level (0..254), using the declared range."""
    normalised = normalized_level(params, entry)
    # DALI dimming is logarithmic; a simple perceptual curve is applied here.
    # A real deployment may calibrate this against the ballast's characteristic.
    return max(1, min(DALI_MAX_LEVEL, round(normalised * DALI_MAX_LEVEL)))


def cct_to_mired(cct_k: float) -> int:
    """Convert colour temperature in Kelvin to mireds (1,000,000 / K)."""
    if cct_k <= 0:
        raise ValueError("cct_k must be positive")
    return round(1_000_000 / cct_k)


class DALIAdapter(Adapter):
    """DALI/D4i adapter skeleton. Inject a Transport to reach real hardware."""

    name = "dali-2"

    def __init__(self, transport: Transport | None = None) -> None:
        self.transport = transport or LoggingTransport()

    def map(self, intent: Intent, capability: Capability) -> Action:
        entry = capability_entry(capability, intent.intent)
        params = clamp_params(intent_to_params(intent), entry, capability)
        address = capability.bridge.get("address", "A:0")
        short = parse_short_address(address)

        commands: list[dict[str, Any]] = []
        if params.get("release"):
            commands.append(
                {
                    "opcode": "RECALL_MAX_LEVEL",
                    "raw": {"address": short, "command": 0x05, "frame": [short << 1, 0x05]},
                }
            )
        else:
            level = lux_to_dali_level(params, entry)
            commands.append(
                {
                    "opcode": "DAPC",
                    "raw": {"address": short, "command": level, "frame": [short << 1, level]},
                }
            )
            if "cct_k" in params:
                mired = cct_to_mired(params["cct_k"])
                # DT8 'Move to Colour Temperature' (command 0x00FC for Tc).
                commands.append(
                    {
                        "opcode": "DT8_MOVE_TO_TC",
                        "raw": {
                            "address": short,
                            "device_type": 8,
                            "mired": mired,
                            "frame": [short << 1, 0xFC, (mired >> 8) & 0xFF, mired & 0xFF],
                        },
                    }
                )

        primary = commands[0]
        command = DeviceCommand(
            protocol="dali-2",
            address=address,
            opcode=primary["opcode"],
            params=params,
            raw={"short_address": short, "commands": commands, "frame": primary["raw"]["frame"]},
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
            raise ValueError("DALIAdapter.apply requires an Action with a command")
        return self.transport.send(action.command)
