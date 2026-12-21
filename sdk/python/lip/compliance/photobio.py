"""IEC 62471 / EN 62471 photobiological safety — blue-light hazard (spec §2).

The blue-light weighted radiance ``L_B`` (W·m^-2·sr^-1) determines the maximum
permissible exposure time ``t_max = D_bmax / L_B`` with ``D_bmax = 1e6 J/(m^2·sr)``,
which in turn maps to a risk group:

======  ===========================  ==========================
Group   L_B (W·m^-2·sr^-1)           t_max (s)
======  ===========================  ==========================
RG0     < 100                        > 10_000
RG1     100 .. 10_000                100 .. 10_000
RG2     10_000 .. 4_000_000          0.25 .. 100
RG3     >= 4_000_000                 <= 0.25
======  ===========================  ==========================

These are the widely cited IEC 62471 / IEC TR 62778 thresholds (verified
against multiple technical references). They are kept as constants so a
standards revision is a one-line change. The 0.25 s boundary corresponds to
the human aversion response (blink / look-away).
"""

from __future__ import annotations

from typing import Any

#: Maximum permissible blue-light radiant dose, J/(m^2·sr) (IEC 62471).
DB_MAX = 1_000_000.0

#: (upper_exclusive_bound, group) for L_B. Inf closes RG3.
LB_BOUNDS: list[tuple[float, str]] = [
    (100.0, "RG0"),
    (10_000.0, "RG1"),
    (4_000_000.0, "RG2"),
    (float("inf"), "RG3"),
]

#: (lower_exclusive_bound, group) for t_max. 0 closes RG3.
TIME_BOUNDS: list[tuple[float, str]] = [
    (10_000.0, "RG0"),
    (100.0, "RG1"),
    (0.25, "RG2"),
    (0.0, "RG3"),
]

GROUP_SEVERITY: dict[str, int] = {"RG0": 0, "RG1": 1, "RG2": 2, "RG3": 3}

PHOTOBIO_STANDARDS = {
    "standard": "IEC 62471 / EN 62471 (blue-light hazard)",
    "db_max_j_m2_sr": DB_MAX,
    "lb_bounds_w_m2_sr": {g: b for b, g in LB_BOUNDS},
}


def max_exposure_time(l_b: float) -> float:
    """Return t_max in seconds for a blue-light weighted radiance.

    A non-positive radiance is treated as exempt (infinite exposure time).
    """
    if l_b <= 0:
        return float("inf")
    return DB_MAX / l_b


def classify_luminance(l_b: float) -> str:
    """Map blue-light weighted radiance (W·m^-2·sr^-1) to a risk group."""
    if l_b < 0:
        raise ValueError("L_B must be >= 0")
    for bound, group in LB_BOUNDS:
        if l_b < bound:
            return group
    return "RG3"  # pragma: no cover - inf bound always matches


def classify_exposure_time(t_max: float) -> str:
    """Map maximum exposure time (s) to a risk group (inverse of t_max)."""
    if t_max < 0:
        raise ValueError("t_max must be >= 0")
    for lower, group in TIME_BOUNDS:
        if t_max > lower:
            return group
    return "RG3"


def severity(group: str) -> int:
    """Numeric severity of a group (RG0=0 .. RG3=3); unknown = -1."""
    return GROUP_SEVERITY.get(group, -1)


def is_at_least_as_safe(measured: str, allowed: str) -> bool:
    """True if ``measured`` is no more hazardous than the ``allowed`` ceiling."""
    m, a = severity(measured), severity(allowed)
    if m < 0 or a < 0:
        return False
    return m <= a


def from_lb_or_time(measurements: dict[str, Any]) -> tuple[str | None, float | None]:
    """Resolve a risk group from a measurement dict.

    Accepts either ``lb_w_m2_sr`` (preferred) or ``exposure_time_s``. Returns
    ``(group, t_max)``; both are ``None`` when no usable measurement exists.
    """
    lb = measurements.get("lb_w_m2_sr")
    if isinstance(lb, (int, float)) and lb >= 0:
        group = classify_luminance(float(lb))
        return group, max_exposure_time(float(lb))
    t = measurements.get("exposure_time_s")
    if isinstance(t, (int, float)) and t >= 0:
        return classify_exposure_time(float(t)), float(t)
    return None, None
