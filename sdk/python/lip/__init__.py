"""LIP — Lighting Intent Protocol reference SDK (v0.1).

A dependency-light reference implementation of the LIP semantic layer:
capability documents, intent documents, deterministic conflict resolution,
TTL / scope enforcement and a pluggable adapter interface.
"""

from .models import Capability, Intent, ExecutionPlan, Action, DeviceCommand
from .engine import LIPEngine
from .errors import LIPError, ValidationError, ScopeError, ConstraintError, ConflictError
from .compliance import (
    ComplianceChecker,
    ComplianceReport,
    ComplianceViolation,
    classify_luminance,
    classify_exposure_time,
    ieee1789_limit,
    assess_ieee1789,
)

__version__ = "0.1.0"
__all__ = [
    "Capability",
    "Intent",
    "ExecutionPlan",
    "Action",
    "DeviceCommand",
    "LIPEngine",
    "ComplianceChecker",
    "ComplianceReport",
    "ComplianceViolation",
    "classify_luminance",
    "classify_exposure_time",
    "ieee1789_limit",
    "assess_ieee1789",
    "LIPError",
    "ValidationError",
    "ScopeError",
    "ConstraintError",
    "ConflictError",
]
