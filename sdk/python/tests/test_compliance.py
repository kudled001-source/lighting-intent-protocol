"""Unit tests for photobiological safety & flicker compliance (spec §2, §9.5)."""

from __future__ import annotations

import copy
import unittest

from lip.compliance import (
    ComplianceChecker,
    assess_ieee1789,
    classify_exposure_time,
    classify_luminance,
    ieee1789_limit,
    max_exposure_time,
)
from lip.compliance.flicker import check_pst_lm, check_svm, percent_flicker
from lip.compliance.photobio import is_at_least_as_safe
from lip.engine import LIPEngine


def capability(**constraints_overrides):
    """Build a capability doc; photometry/constraints are overridable."""
    constraints = {
        "photobiological_risk_group": "RG0",
        "max_power_w": 65,
    }
    constraints.update(constraints_overrides)
    return {
        "lip": "1.0",
        "id": "urn:lip:test:comp:lum-001",
        "tenant": "t1",
        "type": "luminaire",
        "location": {"building": "H1", "zone": "z1"},
        "semantics": ["task"],
        "capabilities": [{"intent": "illuminance", "range_lx": [100, 750]}],
        "constraints": constraints,
    }


def intent(**constraint_overrides):
    return {
        "lip": "1.0",
        "intent_id": "int-comp-001",
        "tenant": "t1",
        "tier": 3,
        "intent": "illuminance",
        "target": {"scope": "building"},
        "value": {"target_lx": 400, "cct_k": 4000},
        "source": "agent",
        "constraints": constraint_overrides,
    }


class TestPhotobioClassification(unittest.TestCase):
    def test_luminance_boundaries(self):
        self.assertEqual(classify_luminance(0), "RG0")
        self.assertEqual(classify_luminance(99.9), "RG0")
        self.assertEqual(classify_luminance(100), "RG1")
        self.assertEqual(classify_luminance(9999), "RG1")
        self.assertEqual(classify_luminance(10000), "RG2")
        self.assertEqual(classify_luminance(3_999_999), "RG2")
        self.assertEqual(classify_luminance(4_000_000), "RG3")

    def test_exposure_time_boundaries(self):
        self.assertEqual(classify_exposure_time(10001), "RG0")
        self.assertEqual(classify_exposure_time(10000), "RG1")
        self.assertEqual(classify_exposure_time(101), "RG1")
        self.assertEqual(classify_exposure_time(100), "RG2")
        self.assertEqual(classify_exposure_time(0.26), "RG2")
        self.assertEqual(classify_exposure_time(0.25), "RG3")

    def test_exposure_time_inverse(self):
        self.assertAlmostEqual(max_exposure_time(100), 10000.0)
        self.assertAlmostEqual(max_exposure_time(10000), 100.0)
        self.assertAlmostEqual(max_exposure_time(4_000_000), 0.25)
        self.assertEqual(max_exposure_time(0), float("inf"))

    def test_severity_ordering(self):
        self.assertTrue(is_at_least_as_safe("RG0", "RG1"))
        self.assertTrue(is_at_least_as_safe("RG1", "RG1"))
        self.assertFalse(is_at_least_as_safe("RG2", "RG1"))
        self.assertFalse(is_at_least_as_safe("RG3", "RG0"))

    def test_negative_luminance_rejected(self):
        with self.assertRaises(ValueError):
            classify_luminance(-1)


class TestFlickerAssessment(unittest.TestCase):
    def test_ieee1789_limits(self):
        self.assertAlmostEqual(ieee1789_limit(50), 1.25)      # 0.025 * 50
        self.assertAlmostEqual(ieee1789_limit(89.9), 2.2475)  # 0.025 * 89.9
        self.assertAlmostEqual(ieee1789_limit(100), 8.0)      # 0.08 * 100
        self.assertAlmostEqual(ieee1789_limit(120), 9.6)      # 0.08 * 120
        self.assertAlmostEqual(ieee1789_limit(1250), 100.0)   # 0.08 * 1250
        self.assertIsNone(ieee1789_limit(1251))               # unrestricted

    def test_noel_curve(self):
        self.assertAlmostEqual(ieee1789_limit(100, "no_observable_effect"), 3.33)
        self.assertIsNone(ieee1789_limit(3001, "no_observable_effect"))

    def test_assess_pass_and_fail(self):
        ok = assess_ieee1789(8.0, 100)      # exactly at limit -> pass
        self.assertTrue(ok["passed"])
        bad = assess_ieee1789(9.0, 100)     # above limit -> fail
        self.assertFalse(bad["passed"])
        self.assertLess(bad["margin"], 0)
        high = assess_ieee1789(90.0, 2000)  # unrestricted -> pass
        self.assertTrue(high["passed"])
        self.assertIsNone(high["limit"])

    def test_percent_flicker(self):
        self.assertAlmostEqual(percent_flicker(100, 0), 100.0)
        self.assertAlmostEqual(percent_flicker(100, 100), 0.0)
        self.assertAlmostEqual(percent_flicker(150, 50), 50.0)

    def test_pst_svm_limits(self):
        self.assertTrue(check_pst_lm(0.9))
        self.assertFalse(check_pst_lm(1.1))
        self.assertTrue(check_svm(1.0))
        self.assertFalse(check_svm(1.2))

    def test_invalid_frequency(self):
        with self.assertRaises(ValueError):
            ieee1789_limit(0)


class TestComplianceChecker(unittest.TestCase):
    def setUp(self):
        self.checker = ComplianceChecker()

    def test_backwards_compatible_no_data(self):
        report = self.checker.check(capability(), intent())
        self.assertTrue(report.compliant)
        self.assertEqual(report.errors, [])

    def test_understated_risk_group_is_error(self):
        cap = capability(photometry={"lb_w_m2_sr": 500})  # RG1
        report = self.checker.check(cap, intent())
        self.assertFalse(report.compliant)
        codes = [v.code for v in report.errors]
        self.assertIn("PHOTOBIO_UNDERSTATED", codes)

    def test_consistent_risk_group_passes(self):
        cap = capability(photobiological_risk_group="RG1", photometry={"lb_w_m2_sr": 500})
        report = self.checker.check(cap, intent())
        self.assertTrue(report.compliant)

    def test_ieee1789_failure_is_error(self):
        cap = capability(photometry={"flicker_percent": 30, "flicker_frequency_hz": 100})
        report = self.checker.check(cap, intent())
        self.assertFalse(report.compliant)
        self.assertIn("FLICKER_IEEE1789_FAIL", [v.code for v in report.errors])

    def test_pst_and_svm_failure(self):
        cap = capability(photometry={"pst_lm": 1.4, "svm": 1.2})
        report = self.checker.check(cap, intent())
        self.assertFalse(report.compliant)
        codes = [v.code for v in report.errors]
        self.assertIn("FLICKER_PSTLM_FAIL", codes)
        self.assertIn("FLICKER_SVM_FAIL", codes)

    def test_declared_pst_ceiling_enforced(self):
        cap = capability(flicker_pst_lm_max=0.5, photometry={"pst_lm": 0.8})
        report = self.checker.check(cap, intent())
        self.assertIn("FLICKER_DECLARED_CEILING_FAIL", [v.code for v in report.errors])

    def test_intent_max_risk_group_fail(self):
        cap = capability(photobiological_risk_group="RG2")
        report = self.checker.check(cap, intent(max_risk_group="RG1"))
        self.assertIn("REQ_RISK_GROUP_FAIL", [v.code for v in report.errors])

    def test_intent_max_risk_group_pass(self):
        cap = capability(photobiological_risk_group="RG0")
        report = self.checker.check(cap, intent(max_risk_group="RG1"))
        self.assertTrue(report.compliant)

    def test_fail_closed_on_missing_measurement(self):
        cap = capability()  # no pst_lm
        report = self.checker.check(cap, intent(max_pst_lm=0.8))
        self.assertIn("REQ_PSTLM_UNPROVEN", [v.code for v in report.errors])

    def test_intent_max_svm(self):
        cap = capability(photometry={"svm": 0.9})
        self.assertTrue(self.checker.check(cap, intent(max_svm=1.0)).compliant)
        self.assertFalse(self.checker.check(cap, intent(max_svm=0.5)).compliant)

    def test_require_low_flicker_risk(self):
        cap = capability(photometry={"flicker_percent": 8.0, "flicker_frequency_hz": 100})
        self.assertTrue(self.checker.check(cap, intent(require_low_flicker_risk=True)).compliant)
        bad = capability(photometry={"flicker_percent": 30, "flicker_frequency_hz": 100})
        report = self.checker.check(bad, intent(require_low_flicker_risk=True))
        self.assertIn("REQ_LOWRISK_FAIL", [v.code for v in report.errors])

    def test_high_group_declared_warning_not_blocking(self):
        cap = capability(photobiological_risk_group="RG2")
        report = self.checker.check(cap, intent())
        self.assertTrue(report.compliant)  # warning only
        self.assertEqual(len(report.warnings), 1)


class TestEngineComplianceIntegration(unittest.TestCase):
    def test_noncompliant_device_is_not_executed(self):
        engine = LIPEngine()
        engine.register_capability(capability(photometry={"lb_w_m2_sr": 500}))  # RG1, declared RG0
        plan = engine.apply_intent(intent())
        self.assertEqual(plan.status, "conflict")
        self.assertEqual(len(plan.actions), 0)
        self.assertTrue(any("PHOTOBIO_UNDERSTATED" in c for c in plan.conflicts))
        # Compliance trace present for explainability
        self.assertTrue(any("compliance" in d for d in plan.trace["devices"]))

    def test_compliant_device_is_executed(self):
        engine = LIPEngine()
        engine.register_capability(capability(photometry={"lb_w_m2_sr": 50}))  # RG0
        plan = engine.apply_intent(intent())
        self.assertEqual(plan.status, "applied")
        self.assertEqual(len(plan.actions), 1)

    def test_safety_intent_cannot_override_compliance(self):
        engine = LIPEngine()
        engine.register_capability(capability(photometry={"lb_w_m2_sr": 500}))
        safety = intent()
        safety["tier"] = 0  # safety tier
        plan = engine.apply_intent(safety)
        self.assertEqual(len(plan.actions), 0)  # still blocked — compliance is absolute

    def test_intent_requirement_filters_device(self):
        engine = LIPEngine()
        engine.register_capability(capability(photobiological_risk_group="RG2"))
        plan = engine.apply_intent(intent(max_risk_group="RG0"))
        self.assertEqual(plan.status, "conflict")
        self.assertTrue(any("REQ_RISK_GROUP_FAIL" in c for c in plan.conflicts))

    def test_explanation_records_compliance(self):
        engine = LIPEngine()
        engine.register_capability(capability(photometry={"pst_lm": 1.5}))
        engine.apply_intent(intent())
        exp = engine.explain("int-comp-001")
        dev_trace = exp["devices"][0]
        self.assertFalse(dev_trace["compliance"]["compliant"])
        self.assertTrue(any(v["code"] == "FLICKER_PSTLM_FAIL" for v in dev_trace["compliance"]["errors"]))


if __name__ == "__main__":
    unittest.main()
