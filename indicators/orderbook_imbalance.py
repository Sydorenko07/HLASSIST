"""Real-time Orderbook Imbalance indicator."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BookLevel:
    """Minimal orderbook level used by orderbook indicators."""

    price: float
    size: float


class OrderbookImbalanceIndicator:
    """Measure bid versus ask pressure from top orderbook levels."""

    def __init__(self, depth: int = 10) -> None:
        """Create an imbalance indicator using a fixed book depth."""
        if depth <= 0:
            raise ValueError("depth must be positive")
        self.depth = depth
        self._value: float | None = None
        self._bid_volume = 0.0
        self._ask_volume = 0.0

    @property
    def value(self) -> float | None:
        """Return imbalance in the range -1.0 to 1.0."""
        return self._value

    @property
    def bid_volume(self) -> float:
        """Return bid volume used in the last update."""
        return self._bid_volume

    @property
    def ask_volume(self) -> float:
        """Return ask volume used in the last update."""
        return self._ask_volume

    def update(self, bids: Sequence[object], asks: Sequence[object]) -> float | None:
        """Update imbalance from bid and ask levels and return current value."""
        self._bid_volume = self._sum_size(bids[: self.depth])
        self._ask_volume = self._sum_size(asks[: self.depth])
        total = self._bid_volume + self._ask_volume
        self._value = None if total == 0 else (self._bid_volume - self._ask_volume) / total
        return self._value

    def reset(self) -> None:
        """Clear last imbalance state."""
        self._value = None
        self._bid_volume = 0.0
        self._ask_volume = 0.0

    @staticmethod
    def _sum_size(levels: Sequence[object]) -> float:
        """Sum level sizes from dataclass-like or dictionary-like levels."""
        total = 0.0
        for level in levels:
            if isinstance(level, dict):
                total += float(level.get("size", level.get("sz", 0.0)))
            else:
                total += float(getattr(level, "size"))
        return total
