"""Temporal light artefact compliance — IEEE 1789 / IEC TR 61547 (spec §2).

IEEE 1789-2015 relates percent flicker (modulation depth) to modulation
frequency. Two recommended practices are implemented:

============  ===============  ====================  =====================
Practice      f < 90 Hz       90-1250 / 3000 Hz     above
============  ===============  ====================  =====================
RP1 low-risk  PF < 0.025 f    PF < 0.08 f (≤1250)  unrestricted (>1250)
RP2 NOEL      PF < 0.010 f    PF < 0.0333 f (≤3000) unrestricted (>3000)
============  ===============  ====================  =====================

The low-risk curve (RP1) is the default because LIP's safety floor targets
general lighting, where visual comfort for sensitive occupants matters.

The dimensionless metrics are independent of frequency (already weighted):

* **PstLM** (IEC TR 61547-1) — short-term flicker severity; limit 1.0.
* **SVM** (IEC TR 61547-2) — stroboscopic visibility measure; limit 1.0.

Percent flicker = 100 × (Lmax − Lmin) / (Lmax + Lmin).
"""

from __future__ import annotations

from typing import Any

#: Short-term flicker severity limit (IEC TR 61547-1), below 1.0 = imperceptible.
PST_LM_LIMIT = 1.0
#: Stroboscopic visibility measure limit (IEC TR 61547-2), below 1.0 = invisible.
SVM_LIMIT = 1.0

FLICKER_STANDARDS = {
    "ieee1789": {
        "standard": "IEEE 1789-2015",
        "rp1": {"below_90": 0.025, "90_to_1250": 0.08, "unrestricted_above_hz": 1250},
        "rp2": {"below_90": 0.010, "90_to_3000": 0.0333, "unrestricted_above_hz": 3000},
    },
    "iec_tr_61547_1": {"metric": "PstLM", "limit": PST_LM_LIMIT},
    "iec_tr_61547_2": {"metric": "SVM", "limit": SVM_LIMIT},
}


def ieee1789_limit(frequency_hz: float, level: str = "low_risk") -> float | None:
    """Return the max percent-flicker for a frequency, or ``None`` if unrestricted.

    ``level`` is ``"low_risk"`` (RP1) or ``"no_observable_effect"`` (RP2).
    """
    if frequency_hz <= 0:
        raise ValueError("frequency must be > 0 Hz")
    if level == "low_risk":
        if frequency_hz > 1250:
            return None
        return 0.025 * frequency_hz if frequency_hz < 90 else 0.08 * frequency_hz
    if level == "no_observable_effect":
        if frequency_hz > 3000:
            return None
        return 0.010 * frequency_hz if frequency_hz < 90 else 0.0333 * frequency_hz
    raise ValueError(f"Unknown IEEE 1789 level: {level}")


def assess_ieee1789(
    percent_flicker: float,
    frequency_hz: float,
    level: str = "low_risk",
) -> dict[str, Any]:
    """Assess a percent-flicker / frequency point against an IEEE 1789 curve.

    Returns a dict with ``passed``, ``limit``, ``value``, ``frequency_hz`` and
    ``margin`` (limit − value; positive = compliant). ``None`` limit means
    the frequency is above the curve's unrestricted region.
    """
    if percent_flicker < 0:
        raise ValueError("percent_flicker must be >= 0")
    limit = ieee1789_limit(frequency_hz, level)
    passed = True if limit is None else percent_flicker <= limit
    return {
        "standard": "IEEE 1789-2015",
        "level": level,
        "value": float(percent_flicker),
        "frequency_hz": float(frequency_hz),
        "limit": None if limit is None else float(limit),
        "margin": None if limit is None else float(limit - percent_flicker),
        "passed": passed,
    }


def percent_flicker(l_max: float, l_min: float) -> float:
    """Compute percent flicker (modulation depth) from min/max light output."""
    if l_max < l_min:
        raise ValueError("l_max must be >= l_min")
    denom = l_max + l_min
    if denom == 0:
        return 0.0
    return 100.0 * (l_max - l_min) / denom


def check_pst_lm(value: float) -> bool:
    """True if PstLM is within the IEC TR 61547-1 limit (< 1.0)."""
    return value <= PST_LM_LIMIT


def check_svm(value: float) -> bool:
    """True if SVM is within the IEC TR 61547-2 limit (< 1.0)."""
    return value <= SVM_LIMIT
