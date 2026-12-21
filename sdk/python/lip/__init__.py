"""LIP — Lighting Intent Protocol reference SDK (v0.1).

A dependency-light reference implementation of the LIP semantic layer:
capability documents, intent documents, deterministic conflict resolution,
TTL / scope enforcement and a pluggable adapter interface.
"""

from .models import Capability, Intent, ExecutionPlan, Action, DeviceCommand
from .engine import LIPEngine
from .errors import LIPError, ValidationError, ScopeError, ConstraintError, ConflictError

__version__ = "0.1.0"
__all__ = [
    "Capability",
    "Intent",
    "ExecutionPlan",
    "Action",
    "DeviceCommand",
    "LIPEngine",
    "LIPError",
    "ValidationError",
    "ScopeError",
    "ConstraintError",
    "ConflictError",
]
