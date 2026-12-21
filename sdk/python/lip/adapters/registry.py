"""Adapter registry and routing (spec §7).

A single LIP engine may control devices across DALI/Matter/DMX simultaneously.
AdapterRouter is an Adapter that dispatches each device to the adapter registered
for its `bridge.protocol`, so the engine remains transport-agnostic.
"""

from __future__ import annotations

from typing import Callable

from ..models import Action, Capability, Intent
from .base import Adapter
from .simulated import SimulatedAdapter

# Protocol name -> adapter factory. Factories allow per-adapter Transport injection.
AdapterFactory = Callable[[], Adapter]


class AdapterRegistry:
    """Maps protocol names to adapter instances (or factories)."""

    def __init__(self) -> None:
        self._adapters: dict[str, Adapter] = {}
        self._factories: dict[str, AdapterFactory] = {}
        self.register("simulated", SimulatedAdapter())
        # Real protocol adapters are registered by default with their offline
        # logging transport. Override with register()/register_factory() to
        # inject a Transport bound to actual hardware.
        from .dali import DALIAdapter
        from .matter import MatterAdapter
        from .dmx import DMXAdapter

        self.register_factory("dali-2", DALIAdapter)
        self.register_factory("dali", DALIAdapter)
        self.register_factory("matter", MatterAdapter)
        self.register_factory("dmx", DMXAdapter)
        self.register_factory("sacn", DMXAdapter)

    def register(self, protocol: str, adapter: Adapter) -> None:
        self._adapters[protocol] = adapter

    def register_factory(self, protocol: str, factory: AdapterFactory) -> None:
        self._factories[protocol] = factory

    def get(self, protocol: str) -> Adapter | None:
        if protocol in self._adapters:
            return self._adapters[protocol]
        if protocol in self._factories:
            adapter = self._factories[protocol]()
            self._adapters[protocol] = adapter
            return adapter
        return None

    def protocols(self) -> list[str]:
        return sorted(set(self._adapters) | set(self._factories))


class AdapterRouter(Adapter):
    """Routes each device to the adapter for its bridge.protocol.

    Unknown protocols fall back to the simulated adapter so the engine never
    crashes on an unregistered bridge; `unknown_protocols` records them for
    diagnostics.
    """

    name = "router"

    def __init__(self, registry: AdapterRegistry | None = None) -> None:
        self.registry = registry or AdapterRegistry()
        self.unknown_protocols: set[str] = set()

    def _adapter_for(self, capability: Capability) -> Adapter:
        protocol = capability.bridge.get("protocol") or "simulated"
        adapter = self.registry.get(protocol)
        if adapter is None:
            self.unknown_protocols.add(protocol)
            adapter = self.registry.get("simulated")
        return adapter

    def map(self, intent: Intent, capability: Capability) -> Action:
        return self._adapter_for(capability).map(intent, capability)

    def apply(self, action: Action) -> dict:
        protocol = action.bridge.get("protocol") or (
            action.command.protocol if action.command else "simulated"
        )
        adapter = self.registry.get(protocol) or self.registry.get("simulated")
        return adapter.apply(action)
