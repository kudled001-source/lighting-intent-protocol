"""Exception hierarchy for LIP."""


class LIPError(Exception):
    """Base class for all LIP errors."""

    def __init__(self, message: str, code: str = "lip_error", details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}

    def to_dict(self) -> dict:
        return {"error": self.code, "message": self.message, "details": self.details}


class ValidationError(LIPError):
    """Document fails JSON Schema or semantic validation."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, code="validation_error", details=details)


class ScopeError(LIPError):
    """Intent target is outside the caller's authorised tenant subtree."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, code="scope_violation", details=details)


class ConstraintError(LIPError):
    """Requested parameters exceed a device's hard safety/physical constraints."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, code="constraint_violation", details=details)


class ConflictError(LIPError):
    """Multiple intents cannot be deterministically resolved."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, code="conflict", details=details)


class TransportError(LIPError):
    """A gateway/transport failed to open, write or read (spec §7).

    Inherits LIPError on purpose: the engine turns it into a conflict instead
    of an uncaught exception, so a disconnected gateway never crashes a plan.
    """

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, code="transport_error", details=details)
