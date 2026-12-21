"""Compliance checker — combines device-side declaration/measurement verification
with intent-side compliance requirements into a single report (spec §2, §5).

Design rules
------------
* **Backwards compatible**: a device/intent with no optical data and no
  compliance requirements produces a compliant report (no regression).
* **Fail-closed**: if an intent explicitly requires a metric (e.g.
  ``max_pst_lm``) but the device has no measurement for it, that is an error —
  a device cannot claim compliance it cannot prove (spec §2 safety by design).
* **Severity**: ``error`` blocks execution (``compliant=False``); ``warning``
  is recorded for visibility but does not block. Declaring RG2/RG3 is legal
  for stage/industrial luminaires, so it is a warning unless an intent caps it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .flicker import (
    PST_LM_LIMIT,
    SVM_LIMIT,
    assess_ieee1789,
    check_pst_lm,
    check_svm,
)
from .photobio import (
    classify_luminance,
    from_lb_or_time,
    is_at_least_as_safe,
    max_exposure_time,
    severity,
)


@dataclass
class ComplianceViolation:
    """A single compliance finding."""

    code: str
    standard: str
    message: str
    severity: str = "error"  # error | warning
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "standard": self.standard,
            "message": self.message,
            "severity": self.severity,
            "details": self.details,
        }


@dataclass
class ComplianceReport:
    """Result of checking a device against an intent's requirements."""

    device_id: str
    intent_id: str
    compliant: bool
    violations: list[ComplianceViolation] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)

    @property
    def errors(self) -> list[ComplianceViolation]:
        return [v for v in self.violations if v.severity == "error"]

    @property
    def warnings(self) -> list[ComplianceViolation]:
        return [v for v in self.violations if v.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "device_id": self.device_id,
            "intent_id": self.intent_id,
            "compliant": self.compliant,
            "errors": [v.to_dict() for v in self.errors],
            "warnings": [v.to_dict() for v in self.warnings],
            "checks": self.checks,
        }


class ComplianceChecker:
    """Stateless checker; safe to share across engines/threads."""

    def __init__(self, ieee1789_level: str = "low_risk") -> None:
        self.ieee1789_level = ieee1789_level

    def check(
        self,
        capability: dict[str, Any],
        intent: dict[str, Any],
    ) -> ComplianceReport:
        """Check a capability document against an intent document."""
        dev = capability.get("id", "unknown")
        iid = intent.get("intent_id", "unknown")
        report = ComplianceReport(device_id=dev, intent_id=iid, compliant=True)

        constraints = capability.get("constraints", {}) or {}
        photometry = constraints.get("photometry", {}) or {}
        declared_rg = constraints.get("photobiological_risk_group")
        declared_pst_max = constraints.get("flicker_pst_lm_max")

        # ---- resolve measured risk group (device-side) ----------------------
        measured_rg, t_max = from_lb_or_time(photometry)
        if measured_rg is not None:
            report.checks.append(
                {
                    "check": "photobio.measured_group",
                    "group": measured_rg,
                    "t_max_s": t_max,
                    "source": "measurement",
                }
            )
            # Consistency: a device must not understate its hazard.
            if declared_rg and severity(measured_rg) > severity(declared_rg):
                report.violations.append(
                    ComplianceViolation(
                        code="PHOTOBIO_UNDERSTATED",
                        standard="IEC 62471",
                        message=(
                            f"Measured {measured_rg} is more hazardous than "
                            f"declared {declared_rg}"
                        ),
                        details={"declared": declared_rg, "measured": measured_rg},
                    )
                )
        elif declared_rg is not None:
            measured_rg = declared_rg  # fall back to declaration for intent checks
            report.checks.append(
                {
                    "check": "photobio.declared_group",
                    "group": declared_rg,
                    "source": "declaration",
                }
            )

        # High-risk groups are legal but noteworthy for general lighting.
        if declared_rg in ("RG2", "RG3") and not photometry:
            report.violations.append(
                ComplianceViolation(
                    code="PHOTOBIO_HIGH_GROUP_DECLARED",
                    standard="IEC 62471",
                    message=f"Device declares {declared_rg} without measurement data",
                    severity="warning",
                    details={"declared": declared_rg},
                )
            )

        # ---- IEEE 1789 / PstLM / SVM device-side ----------------------------
        pf = photometry.get("flicker_percent")
        freq = photometry.get("flicker_frequency_hz")
        pf_assessment = None
        if isinstance(pf, (int, float)) and isinstance(freq, (int, float)) and freq > 0:
            pf_assessment = assess_ieee1789(float(pf), float(freq), self.ieee1789_level)
            report.checks.append({"check": "flicker.ieee1789", **pf_assessment})
            if not pf_assessment["passed"]:
                report.violations.append(
                    ComplianceViolation(
                        code="FLICKER_IEEE1789_FAIL",
                        standard="IEEE 1789-2015",
                        message=(
                            f"Percent flicker {pf}% at {freq}Hz exceeds "
                            f"IEEE 1789 {self.ieee1789_level} limit "
                            f"{pf_assessment['limit']}%"
                        ),
                        details=pf_assessment,
                    )
                )

        pst = photometry.get("pst_lm")
        if isinstance(pst, (int, float)):
            passed = check_pst_lm(float(pst))
            report.checks.append(
                {
                    "check": "flicker.pst_lm",
                    "value": pst,
                    "limit": PST_LM_LIMIT,
                    "passed": passed,
                }
            )
            if not passed:
                report.violations.append(
                    ComplianceViolation(
                        code="FLICKER_PSTLM_FAIL",
                        standard="IEC TR 61547-1",
                        message=f"PstLM {pst} exceeds limit {PST_LM_LIMIT}",
                        details={"value": pst, "limit": PST_LM_LIMIT},
                    )
                )
            if declared_pst_max is not None and float(pst) > float(declared_pst_max):
                report.violations.append(
                    ComplianceViolation(
                        code="FLICKER_DECLARED_CEILING_FAIL",
                        standard="LIP capability constraints",
                        message=f"Measured PstLM {pst} exceeds declared ceiling {declared_pst_max}",
                        details={"value": pst, "declared_max": declared_pst_max},
                    )
                )

        svm = photometry.get("svm")
        if isinstance(svm, (int, float)):
            passed = check_svm(float(svm))
            report.checks.append(
                {"check": "flicker.svm", "value": svm, "limit": SVM_LIMIT, "passed": passed}
            )
            if not passed:
                report.violations.append(
                    ComplianceViolation(
                        code="FLICKER_SVM_FAIL",
                        standard="IEC TR 61547-2",
                        message=f"SVM {svm} exceeds limit {SVM_LIMIT}",
                        details={"value": svm, "limit": SVM_LIMIT},
                    )
                )

        # ---- intent-side requirements (fail-closed) ------------------------
        ic = intent.get("constraints", {}) or {}

        max_rg = ic.get("max_risk_group")
        if max_rg is not None:
            if measured_rg is None:
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_RISK_GROUP_UNPROVEN",
                        standard="LIP intent constraints",
                        message=(
                            f"Intent requires risk group <= {max_rg} but device "
                            "declares neither measurement nor risk group"
                        ),
                        details={"required": max_rg},
                    )
                )
            else:
                passed = is_at_least_as_safe(measured_rg, max_rg)
                report.checks.append(
                    {
                        "check": "intent.max_risk_group",
                        "measured_or_declared": measured_rg,
                        "required_max": max_rg,
                        "passed": passed,
                    }
                )
                if not passed:
                    report.violations.append(
                        ComplianceViolation(
                            code="REQ_RISK_GROUP_FAIL",
                            standard="LIP intent constraints",
                            message=f"Device {measured_rg} is less safe than required {max_rg}",
                            details={"actual": measured_rg, "required_max": max_rg},
                        )
                    )

        req_pst = ic.get("max_pst_lm")
        if req_pst is not None:
            if not isinstance(pst, (int, float)):
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_PSTLM_UNPROVEN",
                        standard="LIP intent constraints",
                        message=(
                            f"Intent requires PstLM <= {req_pst} but device has "
                            "no PstLM measurement"
                        ),
                        details={"required": req_pst},
                    )
                )
            elif float(pst) > float(req_pst):
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_PSTLM_FAIL",
                        standard="LIP intent constraints",
                        message=f"Measured PstLM {pst} exceeds required {req_pst}",
                        details={"actual": pst, "required_max": req_pst},
                    )
                )

        req_svm = ic.get("max_svm")
        if req_svm is not None:
            if not isinstance(svm, (int, float)):
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_SVM_UNPROVEN",
                        standard="LIP intent constraints",
                        message=(
                            f"Intent requires SVM <= {req_svm} but device has "
                            "no SVM measurement"
                        ),
                        details={"required": req_svm},
                    )
                )
            elif float(svm) > float(req_svm):
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_SVM_FAIL",
                        standard="LIP intent constraints",
                        message=f"Measured SVM {svm} exceeds required {req_svm}",
                        details={"actual": svm, "required_max": req_svm},
                    )
                )

        if ic.get("require_low_flicker_risk"):
            if pf_assessment is None:
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_LOWRISK_UNPROVEN",
                        standard="LIP intent constraints",
                        message=(
                            "Intent requires low flicker risk but device has no "
                            "flicker percent / frequency measurement"
                        ),
                    )
                )
            elif not pf_assessment["passed"]:
                report.violations.append(
                    ComplianceViolation(
                        code="REQ_LOWRISK_FAIL",
                        standard="IEEE 1789-2015",
                        message="Intent requires low flicker risk but device fails IEEE 1789",
                        details=pf_assessment,
                    )
                )

        report.compliant = not report.errors
        return report
