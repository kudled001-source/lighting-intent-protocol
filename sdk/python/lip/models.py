"""Data models for LIP v0.1.

Dataclasses are used deliberately instead of pydantic so the core SDK stays
dependency-light and can be embedded in gateways and adapters easily.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Capability:
    """AI-readable self-description of a lighting-capable device (spec §4)."""

    id: str
    tenant: str
    type: str
    location: dict[str, Any]
    capabilities: list[dict[str, Any]]
    constraints: dict[str, Any]
    lip: str = "1.0"
    semantics: list[str] = field(default_factory=list)
    telemetry: list[str] = field(default_factory=list)
    bridge: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Capability":
        return cls(
            lip=data.get("lip", "1.0"),
            id=data["id"],
            tenant=data["tenant"],
            type=data["type"],
            location=data["location"],
            semantics=data.get("semantics", []),
            capabilities=data["capabilities"],
            telemetry=data.get("telemetry", []),
            constraints=data["constraints"],
            bridge=data.get("bridge", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "lip": self.lip,
            "id": self.id,
            "tenant": self.tenant,
            "type": self.type,
            "location": self.location,
            "semantics": self.semantics,
            "capabilities": self.capabilities,
            "telemetry": self.telemetry,
            "constraints": self.constraints,
            "bridge": self.bridge,
        }

    def supports(self, intent: "Intent") -> bool:
        """Whether this device declares support for the intent's type/value.

        `release` is a universal intent (spec §5) — it restores defaults on any
        device and does not need to be declared in the capability document.
        """
        if intent.intent == "release":
            return True
        for entry in self.capabilities:
            if entry.get("intent") != intent.intent:
                continue
            if intent.value is not None and "supported" in entry:
                if intent.value not in entry["supported"]:
                    continue
            return True
        return False


# Default TTLs per spec §9.3. None means "no expiry — explicit release required".
DEFAULT_TTL = {
    "atmosphere": 14400,
    "accent": 14400,
    "circadian": 28800,
    "energy": 3600,
    "illuminance": None,
    "release": None,
}

# Source authority ordering for same-tier tie-breaking (higher = stronger).
SOURCE_RANK = {"system": 3, "policy": 2, "human": 1, "agent": 0}


@dataclass
class Intent:
    """A semantic lighting intent (spec §5)."""

    lip: str
    intent_id: str
    tenant: str
    tier: int
    intent: str
    target: dict[str, Any]
    value: Any = None
    constraints: dict[str, Any] = field(default_factory=dict)
    ttl_seconds: int | None = None
    expires_at: str | None = None
    explain: str | None = None
    source: str = "agent"
    created_at: datetime = field(default_factory=_utcnow)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Intent":
        return cls(
            lip=data.get("lip", "1.0"),
            intent_id=data["intent_id"],
            tenant=data["tenant"],
            tier=data["tier"],
            intent=data["intent"],
            target=data["target"],
            value=data.get("value"),
            constraints=data.get("constraints", {}),
            ttl_seconds=data.get("ttl_seconds"),
            expires_at=data.get("expires_at"),
            explain=data.get("explain"),
            source=data.get("source", "agent"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "lip": self.lip,
            "intent_id": self.intent_id,
            "tenant": self.tenant,
            "tier": self.tier,
            "intent": self.intent,
            "target": self.target,
            "value": self.value,
            "constraints": self.constraints,
            "ttl_seconds": self.ttl_seconds,
            "expires_at": self.expires_at,
            "explain": self.explain,
            "source": self.source,
        }

    def expiry(self) -> datetime | None:
        """Resolve the effective expiry timestamp (spec §9.3)."""
        if self.expires_at:
            return datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
        ttl = self.ttl_seconds if self.ttl_seconds is not None else DEFAULT_TTL.get(self.intent)
        if ttl is None:
            return None
        return datetime.fromtimestamp(self.created_at.timestamp() + ttl, tz=timezone.utc)

    def is_expired(self, now: datetime | None = None) -> bool:
        now = now or _utcnow()
        exp = self.expiry()
        return exp is not None and now >= exp

    def in_window(self, now: datetime | None = None) -> bool:
        """Check the optional HH:MM-HH:MM active window (spec §5 rule 4)."""
        window = self.constraints.get("window")
        if not window:
            return True
        try:
            start_s, end_s = window.split("-")
            sh, sm = (int(x) for x in start_s.strip().split(":"))
            eh, em = (int(x) for x in end_s.strip().split(":"))
        except (ValueError, AttributeError):
            return True  # malformed windows are ignored, not fatal
        now = now or _utcnow()
        minutes = now.hour * 60 + now.minute
        start, end = sh * 60 + sm, eh * 60 + em
        if start <= end:
            return start <= minutes <= end
        return minutes >= start or minutes <= end  # overnight window


@dataclass
class DeviceCommand:
    """A protocol-specific command produced by a real hardware adapter.

    `raw` is the wire-level representation (DALI frame bytes, Matter cluster
    command, DMX channel values, ...). It is kept structured so it can be
    logged, validated and handed to a Transport without a hardware dependency.
    """

    protocol: str
    address: str
    opcode: str
    params: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "address": self.address,
            "opcode": self.opcode,
            "params": self.params,
            "raw": self.raw,
        }


@dataclass
class Action:
    """A concrete device-level command produced by an adapter."""

    device_id: str
    intent: str
    params: dict[str, Any]
    bridge: dict[str, Any] = field(default_factory=dict)
    command: DeviceCommand | None = None

    def to_dict(self) -> dict[str, Any]:
        out = {
            "device_id": self.device_id,
            "intent": self.intent,
            "params": self.params,
            "bridge": self.bridge,
        }
        if self.command is not None:
            out["command"] = self.command.to_dict()
        return out


@dataclass
class ExecutionPlan:
    """Result of applying an intent (spec §5 conflict rules / spec §6)."""

    intent_id: str
    status: str  # applied | conflict | rejected | expired
    targets: list[str] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    reason: str = ""
    conflicts: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "status": self.status,
            "targets": self.targets,
            "actions": [a.to_dict() for a in self.actions],
            "reason": self.reason,
            "conflicts": self.conflicts,
            "suggestions": self.suggestions,
            "trace": self.trace,
        }
