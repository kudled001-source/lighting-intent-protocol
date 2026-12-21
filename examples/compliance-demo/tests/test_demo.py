"""Tests for the compliance visual-comparison demo.

Run from repo root:  python -m unittest discover -s examples/compliance-demo/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_DEMO = Path(__file__).resolve().parents[1]
_REPO = _DEMO.parents[1]
sys.path.insert(0, str(_DEMO))
sys.path.insert(0, str(_REPO / "sdk" / "python"))

import app  # noqa: E402
from fixtures import PROFILES, load_fixtures  # noqa: E402


class TestFixtures(unittest.TestCase):
    def setUp(self):
        self.caps = load_fixtures()

    def test_fleet_covers_decision_space(self):
        self.assertEqual(len(self.caps), 8)
        ids = {c["id"].split(":")[-1] for c in self.caps}
        self.assertIn("stage-spot", ids)          # declaration only
        self.assertIn("understated-driver", ids)  # declared RG0, measured RG1
        self.assertIn("hf-flicker-strip", ids)    # IEEE 1789 unrestricted but SVM fail

    def test_profiles_are_monotonic(self):
        self.assertIn("general", PROFILES)
        self.assertIn("office", PROFILES)
        self.assertIn("sensitive", PROFILES)
        self.assertLess(PROFILES["sensitive"]["constraints"]["max_pst_lm"],
                        PROFILES["office"]["constraints"]["max_pst_lm"])


class TestSummary(unittest.TestCase):
    def test_exposure_time_converts_to_luminance(self):
        cap = next(c for c in load_fixtures() if c["id"].endswith("corridor-emergency"))
        s = app._device_summary(cap, "low_risk")
        self.assertAlmostEqual(s["lb_w_m2_sr"], 1e6 / 300)
        self.assertEqual(s["measured_rg"], "RG1")
        self.assertEqual(s["t_max_s"], 300)

    def test_unrestricted_frequency_passes_ieee1789(self):
        cap = next(c for c in load_fixtures() if c["id"].endswith("hf-flicker-strip"))
        s = app._device_summary(cap, "low_risk")
        self.assertIsNone(s["flicker_limit"])
        self.assertTrue(s["flicker_pass"])


class TestEndpoints(unittest.TestCase):
    def test_meta(self):
        m = app.meta()
        self.assertEqual(len(m["profiles"]), 3)
        self.assertEqual(len(m["levels"]), 2)
        self.assertIn("lb_bounds_w_m2_sr", m["photobio"])

    def test_devices(self):
        d = app.devices()
        self.assertEqual(len(d), 8)
        self.assertTrue(all("report" not in x for x in d))
        self.assertTrue(all("flicker_pass" in x for x in d))

    def test_compare_default_profile(self):
        r = app.compare()
        self.assertEqual(r["profile"], "general")
        self.assertEqual(r["totals"]["devices"], 8)
        self.assertEqual(r["totals"]["compliant"], 4)  # clean + warning-only devices
        self.assertEqual(r["totals"]["with_errors"], 4)

    def test_compare_stricter_profile_filters_more(self):
        general = app.compare("general", "low_risk")["totals"]["compliant"]
        sensitive = app.compare("sensitive", "low_risk")["totals"]["compliant"]
        self.assertLess(sensitive, general)

    def test_compare_rp2_is_stricter_than_rp1(self):
        rp1 = app.compare("general", "low_risk")["totals"]["compliant"]
        rp2 = app.compare("general", "no_observable_effect")["totals"]["compliant"]
        self.assertLess(rp2, rp1)

    def test_compare_unknown_profile(self):
        with self.assertRaises(Exception):
            app.compare("nope", "low_risk")

    def test_custom_check(self):
        cap = {
            "id": "urn:lip:test:custom",
            "constraints": {"photometry": {"pst_lm": 1.4}},
        }
        intent = {"intent_id": "i1", "constraints": {}}
        req = app.CheckRequest(capability=cap, intent=intent)
        result = app.check(req)
        self.assertFalse(result["compliant"])
        self.assertTrue(any(v["code"] == "FLICKER_PSTLM_FAIL" for v in result["errors"]))


if __name__ == "__main__":
    unittest.main()
