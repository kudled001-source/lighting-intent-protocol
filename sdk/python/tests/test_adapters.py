"""Tests for real hardware adapter skeletons (spec §7).

Run: python -m unittest discover -s sdk/python/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lip import LIPEngine, DeviceCommand  # noqa: E402
from lip.adapters import (  # noqa: E402
    DALIAdapter,
    MatterAdapter,
    DMXAdapter,
    AdapterRegistry,
    AdapterRouter,
    LoggingTransport,
    CallbackTransport,
)
from lip.models import Capability, Intent  # noqa: E402


def cap(protocol: str, address: str, intent_type: str = "illuminance") -> Capability:
    return Capability.from_dict(
        {
            "lip": "1.0",
            "id": f"urn:lip:test:{protocol}:{address}",
            "tenant": "t1",
            "type": "luminaire",
            "location": {"building": "H", "zone": "z"},
            "capabilities": [
                {
                    "intent": intent_type,
                    "range_lx": [100, 750],
                    "spectrum": {"cct_k": [2700, 6500]},
                }
            ],
            "constraints": {"photobiological_risk_group": "RG0", "max_power_w": 65},
            "bridge": {"protocol": protocol, "address": address},
        }
    )


def intent(value=None, intent_type="illuminance") -> Intent:
    return Intent(
        lip="1.0", intent_id="i1", tenant="t1", tier=3, intent=intent_type,
        target={"scope": "zone"}, value=value or {"target_lx": 500, "cct_k": 4000},
        source="agent",
    )


class TestDALIAdapter(unittest.TestCase):
    def test_address_parse(self):
        from lip.adapters.dali import parse_short_address

        self.assertEqual(parse_short_address("A:12"), 12)
        self.assertEqual(parse_short_address("7"), 7)

    def test_map_produces_dali_commands(self):
        a = DALIAdapter()
        action = a.map(intent(), cap("dali-2", "A:12"))
        self.assertIsInstance(action.command, DeviceCommand)
        self.assertEqual(action.command.protocol, "dali-2")
        opcodes = [c["opcode"] for c in action.command.raw["commands"]]
        self.assertIn("DAPC", opcodes)
        self.assertIn("DT8_MOVE_TO_TC", opcodes)

    def test_dali_level_within_range(self):
        a = DALIAdapter()
        action = a.map(intent(), cap("dali-2", "A:12"))
        dapc = next(c for c in action.command.raw["commands"] if c["opcode"] == "DAPC")
        self.assertTrue(1 <= dapc["raw"]["command"] <= 254)

    def test_mired_conversion(self):
        from lip.adapters.dali import cct_to_mired

        self.assertEqual(cct_to_mired(4000), 250)

    def test_apply_uses_transport(self):
        transport = LoggingTransport()
        a = DALIAdapter(transport=transport)
        action = a.map(intent(), cap("dali-2", "A:12"))
        result = a.apply(action)
        self.assertFalse(result["sent"])
        self.assertEqual(len(transport.commands), 1)


class TestMatterAdapter(unittest.TestCase):
    def test_map_produces_cluster_commands(self):
        a = MatterAdapter()
        action = a.map(intent(), cap("matter", "1"))
        self.assertEqual(action.command.protocol, "matter")
        clusters = [c["cluster"] for c in action.command.raw["commands"]]
        self.assertIn(0x0008, clusters)  # LevelControl
        self.assertIn(0x0300, clusters)  # ColorControl

    def test_endpoint_parse(self):
        from lip.adapters.matter import parse_endpoint

        self.assertEqual(parse_endpoint("1")["endpoint"], 1)
        self.assertEqual(parse_endpoint("0x1234/2")["endpoint"], 2)

    def test_callback_transport_receives_command(self):
        sent = []
        a = MatterAdapter(transport=CallbackTransport(lambda c: sent.append(c) or {"ok": True}))
        action = a.map(intent(), cap("matter", "1"))
        result = a.apply(action)
        self.assertTrue(result["sent"])
        self.assertEqual(len(sent), 1)


class TestDMXAdapter(unittest.TestCase):
    def test_channel_parse(self):
        from lip.adapters.dmx import parse_channel

        self.assertEqual(parse_channel("U1:CH10"), {"universe": 1, "channel": 10})
        self.assertEqual(parse_channel("CH5")["channel"], 5)

    def test_map_produces_dmx_frame(self):
        a = DMXAdapter()
        action = a.map(intent(), cap("dmx", "U1:CH10"))
        self.assertEqual(action.command.protocol, "dmx")
        self.assertEqual(action.command.raw["channel"], 10)
        self.assertTrue(0 <= action.command.raw["value"] <= 255)


class TestRegistryAndRouter(unittest.TestCase):
    def test_registry_default_protocols(self):
        r = AdapterRegistry()
        for p in ["simulated", "dali-2", "matter", "dmx", "sacn"]:
            self.assertIsNotNone(r.get(p), p)

    def test_router_selects_by_protocol(self):
        engine = LIPEngine()
        router = engine.use_router()
        self.assertIsInstance(router, AdapterRouter)
        engine.register_capability(cap("dali-2", "A:1").to_dict())
        engine.register_capability(cap("matter", "1").to_dict())
        plan = engine.apply_intent(
            {
                "lip": "1.0", "intent_id": "i-router", "tenant": "t1", "tier": 3,
                "intent": "illuminance", "target": {"scope": "building"},
                "value": {"target_lx": 500, "cct_k": 4000}, "source": "agent",
            }
        )
        self.assertEqual(plan.status, "applied")
        protocols = {a.command.protocol for a in plan.actions if a.command}
        self.assertEqual(protocols, {"dali-2", "matter"})

    def test_unknown_protocol_falls_back(self):
        r = AdapterRegistry()
        router = AdapterRouter(r)
        c = cap("unknown-bus", "X")
        action = router.map(intent(), c)
        self.assertIn("unknown-bus", router.unknown_protocols)
        self.assertIsNotNone(action)

    def test_release_works(self):
        a = DALIAdapter()
        action = a.map(intent(intent_type="release"), cap("dali-2", "A:3", "release"))
        opcodes = [c["opcode"] for c in action.command.raw["commands"]]
        self.assertIn("RECALL_MAX_LEVEL", opcodes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
