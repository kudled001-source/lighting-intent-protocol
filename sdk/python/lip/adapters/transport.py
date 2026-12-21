"""Transport abstraction: the seam between LIP adapters and real hardware.

A Transport sends a DeviceCommand to a physical bus/gateway. The default
LoggingTransport records commands without touching hardware, so the full
intent -> protocol-command pipeline can be tested offline. To connect real
hardware, implement Transport.send (serial, UDP, vendor SDK, MQTT, ...) and
inject it into a real adapter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable

from ..models import DeviceCommand


class Transport(ABC):
    """Hardware/gateway communication interface."""

    name: str = "base"
    connected: bool = False

    @abstractmethod
    def send(self, command: DeviceCommand) -> dict[str, Any]:
        """Send a single protocol command; return a transport result."""

    def connect(self) -> None:
        """Open the transport (no-op for stateless backends)."""
        self.connected = True

    def close(self) -> None:
        """Close the transport."""
        self.connected = False


class LoggingTransport(Transport):
    """Default offline transport: records commands instead of sending them.

    Useful for tests, demos and dry-runs. `commands` is the audit log of every
    command that WOULD be sent to hardware.
    """

    name = "logging"

    def __init__(self) -> None:
        self.commands: list[dict[str, Any]] = []

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        record = command.to_dict()
        self.commands.append(record)
        return {
            "transport": self.name,
            "sent": False,
            "logged": True,
            "command": record,
        }


class CallbackTransport(Transport):
    """Transport that delegates sending to a user-provided callable.

    Bridge to a real driver: `CallbackTransport(my_driver_send)`. The callable
    receives a DeviceCommand dict and returns a result dict.
    """

    name = "callback"

    def __init__(self, callback: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self.callback = callback
        self.sent: list[dict[str, Any]] = []

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        record = command.to_dict()
        self.sent.append(record)
        result = self.callback(record)
        return {"transport": self.name, "sent": True, "result": result}


class NullTransport(Transport):
    """Discards commands. For benchmarks and safety tests."""

    name = "null"

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        return {"transport": self.name, "sent": False, "discarded": True}
