"""Adapter registry and routing (spec §7).

A single LIP engine may control devices across DALI/Matter/DMX simultaneously.
AdapterRouter is an Adapter that dispatches each device to the adapter registered
for its `bridge.protocol`, so the engine remains transport-agnostic.
"""

from __future__ import annotations

from typing import Any, Callable

from ..models import Action, Capability, Intent
from .base import Adapter
from .simulated import SimulatedAdapter
from .transport import Transport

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
        adapter = self.create(protocol)
        if adapter is not None:
            self._adapters[protocol] = adapter
        return adapter

    def create(self, protocol: str, transport: Transport | None = None) -> Adapter | None:
        """Build a fresh adapter for ``protocol``, optionally bound to a Transport.

        Unlike :meth:`get`, this never returns a cached instance. Use it for
        per-gateway transports (serial port, UDP socket, vendor bridge) where
        different devices on the same protocol must talk to different endpoints.
        """
        factory = self._factories.get(protocol)
        if factory is None:
            return None
        if transport is None:
            return factory()
        try:
            return factory(transport=transport)  # type: ignore[call-arg]
        except TypeError:
            # Factory that does not accept a transport (e.g. a custom lambda).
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

    def __init__(
        self,
        registry: AdapterRegistry | None = None,
        transport_specs: dict[str, Any] | None = None,
    ) -> None:
        self.registry = registry or AdapterRegistry()
        self.unknown_protocols: set[str] = set()
        # protocol -> Transport spec (dict) or Transport instance. Adapters
        # bound to these transports are cached per protocol.
        self.transport_specs: dict[str, Any] = dict(transport_specs or {})
        self._gateway_adapters: dict[str, Adapter] = {}

    def set_transport(self, protocol: str, spec: Any) -> None:
        """Bind a protocol to a real gateway transport (dict spec or Transport).

        ``set_transport('dali-2', {'kind':'serial','port':'COM3'})`` makes every
        DALI device use that serial gateway. Re-calling replaces the adapter.
        """
        self.transport_specs[protocol] = spec
        self._gateway_adapters.pop(protocol, None)

    def _gateway_adapter(self, protocol: str) -> Adapter | None:
        if protocol not in self.transport_specs:
            return None
        if protocol not in self._gateway_adapters:
            from .gateways import build_transport

            transport = build_transport(self.transport_specs[protocol])
            adapter = self.registry.create(protocol, transport)
            if adapter is not None:
                self._gateway_adapters[protocol] = adapter
        return self._gateway_adapters.get(protocol)

    def _adapter_for(self, capability: Capability) -> Adapter:
        protocol = capability.bridge.get("protocol") or "simulated"
        adapter = self._gateway_adapter(protocol) or self.registry.get(protocol)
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
        adapter = self._gateway_adapter(protocol) or self.registry.get(protocol)
        if adapter is None:
            adapter = self.registry.get("simulated")
        return adapter.apply(action)
