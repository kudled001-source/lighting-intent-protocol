"""Protocol adapters: semantic intent -> device parameters."""

from .base import Adapter
from .simulated import SimulatedAdapter

__all__ = ["Adapter", "SimulatedAdapter"]
