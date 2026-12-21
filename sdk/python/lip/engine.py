"""LIP core engine: registry, scope checks, deterministic conflict resolution.

Implements the rules in spec §5 (conflict resolution) and §9 (key decisions:
tier priority, TTL, tenancy). The engine is transport-agnostic — it delegates
parameter mapping/execution to an Adapter.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .adapters.base import Adapter
from .adapters.simulated import SimulatedAdapter
from .compliance.checker import ComplianceChecker
from .errors import LIPError, ScopeError, ValidationError
from .models import SOURCE_RANK, Action, Capability, ExecutionPlan, Intent
from .validator import Validator


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LIPEngine:
    """In-memory reference implementation of the LIP semantic layer."""

    def __init__(
        self,
        adapter: Adapter | None = None,
        validator: Validator | None = None,
        compliance: ComplianceChecker | None = None,
    ) -> None:
        self.adapter = adapter or SimulatedAdapter()
        self.validator = validator or Validator()
        self.compliance = compliance or ComplianceChecker()
        self._capabilities: dict[str, Capability] = {}
        self._intents: dict[str, Intent] = {}
        self._explanations: dict[str, dict[str, Any]] = {}

    def use_router(
        self,
        registry: Any | None = None,
        transport_specs: dict[str, Any] | None = None,
    ) -> Any:
        """Switch to protocol routing so each device uses its own adapter.

        ``transport_specs`` maps a protocol name to a Transport spec dict or a
        Transport instance, e.g. ``{'dali-2': {'kind':'serial','port':'COM3'}}``.
        Returns the AdapterRouter so callers can also call ``set_transport``.
        Backwards compatible: default engine still uses a single SimulatedAdapter.
        """
        from .adapters.registry import AdapterRegistry, AdapterRouter

        # Tolerate use_router({'dali-2': {...}}) as a shorthand for transport_specs.
        if isinstance(registry, dict) and transport_specs is None:
            registry, transport_specs = None, registry
        reg = registry or AdapterRegistry()
        self.adapter = AdapterRouter(reg, transport_specs=transport_specs)
        return self.adapter

    # ------------------------------------------------------------------ registry
    def register_capability(self, doc: dict[str, Any]) -> Capability:
        self.validator.validate_capability(doc)
        cap = Capability.from_dict(doc)
        self._capabilities[cap.id] = cap
        return cap

    def get_capability(self, device_id: str) -> Capability | None:
        return self._capabilities.get(device_id)

    def list_capabilities(self, tenant: str | None = None, **filters: Any) -> list[dict[str, Any]]:
        result = []
        for cap in self._capabilities.values():
            if tenant and cap.tenant != tenant:
                continue
            if filters and not all(cap.location.get(k) == v for k, v in filters.items()):
                continue
            result.append(cap.to_dict())
        return result

    # ------------------------------------------------------------------- targets
    @staticmethod
    def _target_matches(target: dict[str, Any], cap: Capability) -> bool:
        """Match an intent target against a capability's declared location.

        Any locator fields present in the target (zone / room / device) must all
        match; a target with only `scope` matches every device in the tenant.
        """
        loc = cap.location
        if "device" in target and target["device"] != cap.id:
            return False
        if "zone" in target and target["zone"] != loc.get("zone"):
            return False
        if "room" in target and target["room"] != loc.get("room"):
            return False
        return True

    def _resolve_devices(self, intent: Intent) -> tuple[list[Capability], list[str]]:
        """Return (matching devices, rejection reasons) with tenant scope enforced (§9.4)."""
        devices, rejected = [], []
        for cap in self._capabilities.values():
            # Tenant isolation is absolute — a cross-tenant target is never valid.
            if intent.tenant != cap.tenant:
                continue
            if not self._target_matches(intent.target, cap):
                continue
            if not cap.supports(intent):
                rejected.append(f"{cap.id}: does not support {intent.intent}")
                continue
            devices.append(cap)
        return devices, rejected

    # ------------------------------------------------------- conflict resolution
    @staticmethod
    def _rank(intent: Intent) -> tuple:
        """Sort key: lower wins. tier asc, source authority desc, newest first,
        lower energy budget first (spec §9.2 + §5 rule 3)."""
        budget = intent.constraints.get("energy_budget_w")
        return (
            intent.tier,
            -SOURCE_RANK.get(intent.source, 0),
            -intent.created_at.timestamp(),
            budget if budget is not None else float("inf"),
        )

    def _effective_intents(self, device: Capability, now: datetime) -> list[Intent]:
        """Intents valid for a device right now: in-scope, in-window, not expired."""
        out = []
        for intent in self._intents.values():
            if intent.tenant != device.tenant:
                continue
            if not self._target_matches(intent.target, device):
                continue
            if intent.is_expired(now) or not intent.in_window(now):
                continue
            out.append(intent)
        return out

    def _winner_for(self, device: Capability, now: datetime) -> tuple[Intent | None, list[Intent]]:
        candidates = self._effective_intents(device, now)
        if not candidates:
            return None, []
        ordered = sorted(candidates, key=self._rank)
        return ordered[0], ordered

    # ------------------------------------------------------------------- apply
    def apply_intent(self, doc: dict[str, Any]) -> ExecutionPlan:
        """Validate, resolve and execute an intent. Never silently overwrites."""
        try:
            self.validator.validate_intent(doc)
        except ValidationError as exc:
            plan = ExecutionPlan(intent_id=doc.get("intent_id", "unknown"), status="rejected", reason=exc.message)
            plan.trace = exc.to_dict()
            return plan

        intent = Intent.from_dict(doc)
        now = _utcnow()

        if intent.is_expired(now):
            plan = ExecutionPlan(intent_id=intent.intent_id, status="expired", reason="Intent already expired")
            plan.trace = {"expiry": intent.expiry().isoformat() if intent.expiry() else None}
            return plan

        devices, rejected = self._resolve_devices(intent)
        if not devices:
            plan = ExecutionPlan(
                intent_id=intent.intent_id,
                status="rejected",
                reason="No capable device in the authorised tenant scope",
                conflicts=rejected,
            )
            plan.trace = {"scope": intent.tenant, "target": intent.target, "rejected": rejected}
            return plan

        # Store the intent so conflict resolution considers it with existing ones.
        self._intents[intent.intent_id] = intent

        actions: list[Action] = []
        conflicts: list[str] = []
        suggestions: list[str] = []
        trace_devices = []

        for cap in devices:
            winner, candidates = self._winner_for(cap, now)
            ordered = sorted(candidates, key=self._rank)
            # Tie detection: top two indistinguishable on all ranking keys but
            # different semantics -> cannot converge deterministically (§5 rule 6).
            if len(ordered) >= 2 and self._rank(ordered[0]) == self._rank(ordered[1]):
                other = ordered[1]
                if other.intent_id != ordered[0].intent_id and (
                    other.intent != ordered[0].intent or other.value != ordered[0].value
                ):
                    conflicts.append(
                        f"{cap.id}: tie between {ordered[0].intent_id} and {other.intent_id}"
                    )
                    suggestions.append("Disambiguate by setting a distinct tier or source")
                    continue

            if winner is None:
                continue
            if winner.intent_id != intent.intent_id:
                # A higher-tier / stronger existing intent wins — do not overwrite.
                conflicts.append(
                    f"{cap.id}: {intent.intent_id} (tier {intent.tier}) outranked by "
                    f"{winner.intent_id} (tier {winner.tier})"
                )
                suggestions.append("Raise tier / use a stronger source, or release the winning intent first")
                continue

            # Photobiological / flicker compliance is a hard constraint (§2).
            # Checked on the winning (effective) intent so a high-tier safety
            # intent can never be executed on a non-compliant device.
            report = self.compliance.check(cap.to_dict(), winner.to_dict())
            if not report.compliant:
                for v in report.errors:
                    conflicts.append(f"{cap.id}: [{v.code}] {v.message}")
                suggestions.append(
                    "Device fails photobiological/flicker compliance; "
                    "use a compliant device or relax the requirement"
                )
                trace_devices.append(
                    {
                        "device": cap.id,
                        "winner": winner.intent_id,
                        "compliance": report.to_dict(),
                    }
                )
                continue

            try:
                action = self.adapter.map(winner, cap)
                self.adapter.apply(action)
            except LIPError as exc:
                # Hard-constraint violations are surfaced as a rejected plan,
                # never as an uncaught exception (spec §2 safety by design).
                conflicts.append(f"{cap.id}: {exc.message}")
                suggestions.append("Reduce the requested budget to within device constraints")
                continue
            actions.append(action)
            trace_devices.append(
                {
                    "device": cap.id,
                    "winner": winner.intent_id,
                    "compliance": report.to_dict(),
                    "candidates": [
                        {"id": c.intent_id, "tier": c.tier, "source": c.source} for c in ordered
                    ],
                }
            )

        status = "applied" if actions and not conflicts else ("conflict" if conflicts else "rejected")
        reason = (
            f"Applied {intent.intent} to {len(actions)} device(s)"
            if actions
            else "Intent did not win on any target device"
        )
        plan = ExecutionPlan(
            intent_id=intent.intent_id,
            status=status,
            targets=[c.id for c in devices],
            actions=actions,
            reason=reason,
            conflicts=conflicts,
            suggestions=suggestions,
            trace={
                "tier": intent.tier,
                "source": intent.source,
                "explain": intent.explain,
                "devices": trace_devices,
                "rejected": rejected,
            },
        )
        if intent.explain:
            plan.trace["user_reason"] = intent.explain
        self._explanations[intent.intent_id] = plan.trace
        return plan

    # ------------------------------------------------------------------ release
    def release(self, intent_id: str) -> dict[str, Any]:
        """Release an intent and recompute winners for affected devices (§9.3 fallback)."""
        intent = self._intents.pop(intent_id, None)
        if intent is None:
            return {"released": False, "reason": "Intent not found", "intent_id": intent_id}
        now = _utcnow()
        recomputed = []
        for cap in self._capabilities.values():
            winner, _ = self._winner_for(cap, now)
            if winner is not None:
                action = self.adapter.map(winner, cap)
                self.adapter.apply(action)
                recomputed.append({"device": cap.id, "winner": winner.intent_id})
        self._explanations[intent_id] = {
            "released": True,
            "fallback": recomputed,
            "note": "Expired/released intents fall back to the next effective policy",
        }
        return {"released": True, "intent_id": intent_id, "fallback": recomputed}

    # ------------------------------------------------------------------ queries
    def explain(self, intent_id: str) -> dict[str, Any]:
        return self._explanations.get(
            intent_id, {"intent_id": intent_id, "reason": "No explanation available"}
        )

    def get_intent(self, intent_id: str) -> dict[str, Any] | None:
        intent = self._intents.get(intent_id)
        return intent.to_dict() if intent else None

    def list_intents(self, tenant: str | None = None, active_only: bool = True) -> list[dict[str, Any]]:
        now = _utcnow()
        out = []
        for intent in self._intents.values():
            if tenant and intent.tenant != tenant:
                continue
            if active_only and intent.is_expired(now):
                continue
            out.append(intent.to_dict())
        return out

    def get_status(self, device_id: str) -> dict[str, Any]:
        """Return the simulated live state of a device (adapter-specific)."""
        state = getattr(self.adapter, "state", {})
        return {"device_id": device_id, "state": state.get(device_id)}
