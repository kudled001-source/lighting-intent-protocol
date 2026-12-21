"""DMX512 / sACN protocol adapter skeleton (spec §7).

Translates a LIP intent into DMX channel values. SKELETON: the channel mapping
is real and testable; the DMX/sACN transmitter is abstracted behind a Transport
(e.g. an sACN sender or a USB-DMX dongle driver).

DMX concepts used:
  - Universe (1..63999 for sACN) and channel (1..512)
  - 8-bit channel value 0..255
  - bridge.address format: "U1:CH10" or "CH10" (universe optional)
"""

from __future__ import annotations

import re
from typing import Any

from ..models import Action, Capability, DeviceCommand, Intent
from .base import Adapter
from .param_mapping import capability_entry, clamp_params, intent_to_params, normalized_level
from .transport import LoggingTransport, Transport

DMX_MAX = 255


def parse_channel(address: str) -> dict[str, int]:
    """Parse universe/channel from bridge.address like 'U1:CH10' or 'CH10'."""
    m = re.search(r"CH\s*(\d+)", address or "", re.IGNORECASE)
    if not m:
        raise ValueError(f"Cannot parse DMX channel from {address!r}")
    channel = int(m.group(1))
    if not 1 <= channel <= 512:
        raise ValueError(f"DMX channel out of range 1..512: {channel}")
    um = re.search(r"U\s*(\d+)", address or "", re.IGNORECASE)
    universe = int(um.group(1)) if um else 1
    return {"universe": universe, "channel": channel}


def level_to_dmx(params: dict[str, Any], entry: dict[str, Any]) -> int:
    return max(0, min(DMX_MAX, round(normalized_level(params, entry) * DMX_MAX)))


class DMXAdapter(Adapter):
    """DMX512/sACN adapter skeleton. Inject a Transport bound to a transmitter."""

    name = "dmx"

    def __init__(self, transport: Transport | None = None) -> None:
        self.transport = transport or LoggingTransport()

    def map(self, intent: Intent, capability: Capability) -> Action:
        entry = capability_entry(capability, intent.intent)
        params = clamp_params(intent_to_params(intent), entry, capability)
        ch = parse_channel(capability.bridge.get("address", "CH1"))
        level = 0 if params.get("release") else level_to_dmx(params, entry)

        command = DeviceCommand(
            protocol="dmx",
            address=capability.bridge.get("address", "CH1"),
            opcode="SET_CHANNEL",
            params=params,
            raw={
                "universe": ch["universe"],
                "channel": ch["channel"],
                "value": level,
                "frame": [ch["channel"] - 1, level],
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
            raise ValueError("DMXAdapter.apply requires an Action with a command")
        return self.transport.send(action.command)
