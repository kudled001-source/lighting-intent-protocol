"""Conformance-style tests for the LIP reference engine.

Run with:  python -m unittest discover -s sdk/python/tests -v
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lip import LIPEngine  # noqa: E402
from lip.errors import ValidationError  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
CAP = str(REPO_ROOT / "examples" / "capability-luminaire.json")
INT = str(REPO_ROOT / "examples" / "intent-focus.json")

import json  # noqa: E402


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def make_intent(**overrides) -> dict:
    doc = copy.deepcopy(load(INT))
    doc["intent_id"] = "int-test-001"
    # The shipped example carries a 09:00-12:00 window; drop it by default so
    # tests are deterministic regardless of the wall-clock time they run at.
    doc.get("constraints", {}).pop("window", None)
    doc.update(overrides)
    return doc


class TestValidation(unittest.TestCase):
    def test_valid_examples_pass(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent())
        self.assertEqual(plan.status, "applied")

    def test_invalid_version_rejected(self):
        engine = LIPEngine()
        doc = make_intent()
        doc["lip"] = "9.9"
        plan = engine.apply_intent(doc)
        self.assertEqual(plan.status, "rejected")

    def test_unknown_intent_rejected(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent(intent="teleport"))
        self.assertEqual(plan.status, "rejected")

    def test_unknown_semantic_rejected(self):
        engine = LIPEngine()
        cap = load(CAP)
        cap["semantics"] = ["bogus-tag"]
        with self.assertRaises(ValidationError):
            engine.register_capability(cap)


class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.engine = LIPEngine()
        self.engine.register_capability(load(CAP))

    def test_safety_tier_cannot_be_overridden_by_agent(self):
        safety = make_intent(intent_id="int-safety", tier=0, source="system", value="focus")
        agent = make_intent(intent_id="int-agent", tier=3, source="agent", value="relax")
        self.engine.apply_intent(safety)
        plan = self.engine.apply_intent(agent)
        self.assertEqual(plan.status, "conflict")
        self.assertTrue(any("int-safety" in c for c in plan.conflicts))

    def test_higher_tier_lower_number_wins_even_if_newer(self):
        user = make_intent(intent_id="int-user", tier=2, source="human", value="focus")
        agent = make_intent(intent_id="int-agent", tier=3, source="agent", value="energize")
        self.engine.apply_intent(user)
        plan = self.engine.apply_intent(agent)
        self.assertEqual(plan.status, "conflict")
        self.assertTrue(any("int-user" in c for c in plan.conflicts))

    def test_same_tier_newer_wins(self):
        a = make_intent(intent_id="int-a", tier=3, source="agent", value="focus")
        b = make_intent(intent_id="int-b", tier=3, source="agent", value="relax")
        self.engine.apply_intent(a)
        plan = self.engine.apply_intent(b)
        self.assertEqual(plan.status, "applied")
        self.assertEqual(plan.actions[0].params.get("cct_k"), 2700)


class TestTenantScope(unittest.TestCase):
    def test_cross_tenant_target_rejected(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent(tenant="other-tenant"))
        self.assertEqual(plan.status, "rejected")
        self.assertIn("No capable device", plan.reason)

    def test_wrong_zone_target_rejected(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent(target={"zone": "south-window", "scope": "room"}))
        self.assertEqual(plan.status, "rejected")


class TestTTLAndWindow(unittest.TestCase):
    def test_expired_intent_rejected(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent(ttl_seconds=0))
        self.assertEqual(plan.status, "expired")

    def test_window_outside_hours_does_not_win(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        # A window that never matches current time -> intent never effective.
        plan = engine.apply_intent(make_intent(constraints={"window": "00:00-00:01"}))
        self.assertIn(plan.status, ("rejected", "conflict"))


class TestConstraintsAndExplain(unittest.TestCase):
    def test_energy_budget_is_soft_constraint(self):
        # energy_budget_w is intent-level soft (tie-break), not a per-device hard cap.
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        plan = engine.apply_intent(make_intent(constraints={"energy_budget_w": 10000}))
        self.assertEqual(plan.status, "applied")
        self.assertEqual(plan.actions[0].params.get("max_power_w"), 65)

    def test_explain_available(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        engine.apply_intent(make_intent(explain="test reason"))
        exp = engine.explain("int-test-001")
        self.assertEqual(exp.get("user_reason"), "test reason")

    def test_release_falls_back(self):
        engine = LIPEngine()
        engine.register_capability(load(CAP))
        engine.apply_intent(make_intent(intent_id="int-safety", tier=0, source="system"))
        engine.apply_intent(make_intent(intent_id="int-agent", tier=3, source="agent"))
        result = engine.release("int-safety")
        self.assertTrue(result["released"])
        self.assertTrue(any(x["winner"] == "int-agent" for x in result["fallback"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
