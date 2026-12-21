"""Abstract adapter interface (spec §7)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Action, Capability, Intent


class Adapter(ABC):
    """Maps a LIP intent to device parameters and executes it.

    Adapters are the only layer that knows about DALI/Matter/DMX specifics.
    The LIP core stays transport-agnostic.
    """

    name: str = "base"

    @abstractmethod
    def map(self, intent: Intent, capability: Capability) -> Action:
        """Translate an intent into a concrete, constraint-checked device action."""

    @abstractmethod
    def apply(self, action: Action) -> dict:
        """Execute an action; return an implementation-specific result."""
