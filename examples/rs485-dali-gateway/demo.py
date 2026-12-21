"""End-to-end demo: LIP intent -> DALI frames -> RS485 packets -> ACKs.

Run from the repository root::

    python examples/rs485-dali-gateway/demo.py
    python examples/rs485-dali-gateway/demo.py --scenario nak
    python examples/rs485-dali-gateway/demo.py --scenario disconnect
    python examples/rs485-dali-gateway/demo.py --scenario drop

No hardware and no pyserial needed — the gateway is the in-memory fake.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(_HERE))

from fake_gateway import FakeRS485Gateway  # noqa: E402
from lip import LIPEngine  # noqa: E402
from lip.models import DeviceCommand  # noqa: E402
from transport import RS485DALIGatewayTransport  # noqa: E402

CAPABILITY = {
    "lip": "1.0",
    "id": "urn:lip:demo:rs485:dali:12",
    "tenant": "acme-hq",
    "type": "luminaire",
    "location": {"building": "H", "floor": 3, "room": "studio", "zone": "north-window"},
    "capabilities": [
        {
            "intent": "illuminance",
            "range_lx": [100, 750],
            "spectrum": {"cct_k": [2700, 6500]},
        }
    ],
    "telemetry": [],
    "constraints": {"photobiological_risk_group": "RG0", "max_power_w": 65},
    "bridge": {"protocol": "dali-2", "address": "A:12"},
}

INTENT = {
    "lip": "1.0",
    "intent_id": "int-rs485-001",
    "tenant": "acme-hq",
    "tier": 3,
    "intent": "illuminance",
    "target": {"zone": "north-window", "scope": "zone"},
    "value": {"target_lx": 500, "cct_k": 4000},
    "constraints": {},
    "source": "agent",
    "explain": "工位区 500 lx / 4000K",
}


class RecordingTransport(RS485DALIGatewayTransport):
    """Thin decorator that keeps the send() result for display."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.results: list[dict] = []

    def send(self, command: DeviceCommand) -> dict:
        result = super().send(command)
        self.results.append(result)
        return result


def build_gateway(scenario: str) -> FakeRS485Gateway:
    return FakeRS485Gateway(
        nak_once=scenario == "nak",
        disconnect=scenario == "disconnect",
        drop_reply=scenario == "drop",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        choices=["ok", "nak", "disconnect", "drop"],
        default="ok",
        help="inject a gateway failure mode (default: ok)",
    )
    args = parser.parse_args()

    gateway = build_gateway(args.scenario)
    transport = RecordingTransport(
        "COM3", gateway_address=0x00, port_factory=lambda **kw: gateway
    )

    engine = LIPEngine()
    engine.register_capability(dict(CAPABILITY))
    router = engine.use_router()
    router.set_transport("dali-2", transport)

    plan = engine.apply_intent(dict(INTENT))

    print(f"scenario      : {args.scenario}")
    print(f"intent        : {INTENT['intent']} {INTENT['value']}")
    print(f"plan status   : {plan.status}")
    if plan.status != "applied":
        print(f"reason        : {plan.reason}")
        for conflict in plan.conflicts:
            print(f"conflict      : {conflict}")
        return 0

    for result in transport.results:
        print(f"DALI frames   : {result['frame_count']}")
        for index, frame in enumerate(result["frames"], 1):
            print(
                f"  [{index}] {frame['opcode']:<16} "
                f"DALI={frame['dali_frame']}  "
                f"ACK={frame['status']} after {frame['attempts']} attempt(s)"
            )

    print(f"gateway writes: {len(gateway.writes)} RS485 request frame(s)")
    for index, packet in enumerate(gateway.writes, 1):
        print(f"  [{index}] {packet.hex(' ').upper()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
