"""Tests for the natural-language end-to-end demo.

Run from repo root:  python -m unittest discover -s examples/nl-demo/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_DEMO = Path(__file__).resolve().parents[1]
_REPO = _DEMO.parents[1]
sys.path.insert(0, str(_DEMO))
sys.path.insert(0, str(_REPO / "sdk" / "python"))

from parser import RuleParser  # noqa: E402
from fixtures import load_fixtures  # noqa: E402
from lip import LIPEngine  # noqa: E402


class TestParser(unittest.TestCase):
    def setUp(self):
        self.p = RuleParser()

    def test_room_and_mood(self):
        r = self.p.parse("把会议室调成专注模式")
        self.assertEqual(r.intent["intent"], "atmosphere")
        self.assertEqual(r.intent["value"], "focus")
        self.assertEqual(r.intent["target"]["room"], "meeting-room")

    def test_illuminance_with_lux(self):
        r = self.p.parse("开放办公区北窗照度调到500勒克斯")
        self.assertEqual(r.intent["intent"], "illuminance")
        self.assertEqual(r.intent["value"]["target_lx"], 500)
        self.assertEqual(r.intent["target"]["zone"], "north-window")

    def test_energy(self):
        r = self.p.parse("走廊省电模式")
        self.assertEqual(r.intent["intent"], "energy")
        self.assertEqual(r.intent["target"]["room"], "corridor")

    def test_safety_tier(self):
        r = self.p.parse("会议室紧急疏散照明")
        self.assertEqual(r.intent["tier"], 0)
        self.assertEqual(r.intent["source"], "system")

    def test_release(self):
        r = self.p.parse("关闭所有灯")
        self.assertEqual(r.intent["intent"], "release")
        self.assertEqual(r.intent["target"]["scope"], "building")


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.engine = LIPEngine()
        for cap in load_fixtures():
            self.engine.register_capability(cap)
        self.parser = RuleParser()

    def test_nl_to_applied_plan(self):
        r = self.parser.parse("把会议室调成专注模式")
        plan = self.engine.apply_intent(r.intent)
        self.assertEqual(plan.status, "applied")
        self.assertGreaterEqual(len(plan.actions), 1)
        # meeting-room ceiling supports atmosphere; whiteboard does not.
        applied_devices = [a.device_id for a in plan.actions]
        self.assertTrue(any("meeting-room" in d for d in applied_devices))

    def test_capability_first(self):
        # whiteboard zone does not support atmosphere -> not applied there.
        r = self.parser.parse("白板区突出主体")  # accent -> supported
        plan = self.engine.apply_intent(r.intent)
        self.assertEqual(plan.status, "applied")
        self.assertTrue(any("whiteboard" in a.device_id for a in plan.actions))

    def test_full_building_release(self):
        r = self.parser.parse("关闭所有灯")
        plan = self.engine.apply_intent(r.intent)
        self.assertIn(plan.status, ("applied", "conflict"))
        self.assertGreaterEqual(len(plan.targets), 1)

    def test_decision_trace(self):
        r = self.parser.parse("休息区放松一点")
        self.engine.apply_intent(r.intent)
        trace = self.engine.explain(r.intent["intent_id"])
        self.assertIn("tier", trace)
        self.assertIn("devices", trace)


if __name__ == "__main__":
    unittest.main(verbosity=2)
