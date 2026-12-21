"""Photobiological safety & flicker compliance evaluation (spec §2, §5, §9).

Two complementary checks:

1. **Device-side** — a capability declares a risk group / flicker ceiling and
   may attach measured optical data. The checker verifies the declaration is
   not *under-stated* (a device claiming RG0 but measuring RG1 is a hard
   violation), and that measured values stay within standards limits.
2. **Intent-side** — an intent may request compliance requirements
   (``max_risk_group``, ``max_pst_lm``, ``max_svm``, ``require_low_flicker_risk``).
   The checker verifies the target device satisfies them before execution.

Standards implemented (all thresholds are constants, easily updated):

* IEC 62471 / EN 62471 — blue-light hazard risk groups (RG0..RG3).
* IEEE 1789-2015 — percent-flicker vs. modulation-frequency curves (RP1
  low-risk and RP2 no-observable-effect).
* IEC TR 61547-1 — PstLM (short-term flicker severity), limit 1.0.
* IEC TR 61547-2 — SVM (stroboscopic visibility measure), limit 1.0.

This layer is deliberately dependency-free and side-effect-free: it produces
a :class:`ComplianceReport`; the engine decides what to do with it.
"""

from .checker import ComplianceReport, ComplianceViolation, ComplianceChecker
from .flicker import ieee1789_limit, assess_ieee1789, FLICKER_STANDARDS
from .photobio import classify_luminance, classify_exposure_time, max_exposure_time, PHOTOBIO_STANDARDS

__all__ = [
    "ComplianceReport",
    "ComplianceViolation",
    "ComplianceChecker",
    "ieee1789_limit",
    "assess_ieee1789",
    "classify_luminance",
    "classify_exposure_time",
    "max_exposure_time",
    "PHOTOBIO_STANDARDS",
    "FLICKER_STANDARDS",
]
