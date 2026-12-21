"""Protocol adapters: semantic intent -> device parameters -> wire commands."""

from .base import Adapter
from .simulated import SimulatedAdapter
from .dali import DALIAdapter
from .matter import MatterAdapter
from .dmx import DMXAdapter
from .transport import Transport, LoggingTransport, CallbackTransport, NullTransport
from .gateways import SerialTransport, UDPTransport, HTTPTransport, build_transport
from .registry import AdapterRegistry, AdapterRouter

__all__ = [
    "Adapter",
    "SimulatedAdapter",
    "DALIAdapter",
    "MatterAdapter",
    "DMXAdapter",
    "Transport",
    "LoggingTransport",
    "CallbackTransport",
    "NullTransport",
    "SerialTransport",
    "UDPTransport",
    "HTTPTransport",
    "build_transport",
    "AdapterRegistry",
    "AdapterRouter",
]
