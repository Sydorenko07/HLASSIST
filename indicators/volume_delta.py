"""Real-time rolling Volume Delta indicator."""

from __future__ import annotations

from collections import deque


class VolumeDeltaIndicator:
    """Calculate buy volume minus sell volume over a rolling trade window."""

    def __init__(self, window: int = 200) -> None:
        """Create a rolling Volume Delta indicator."""
        if window <= 0:
            raise ValueError("window must be positive")
        self._deltas: deque[float] = deque(maxlen=window)

    @property
    def value(self) -> float:
        """Return current rolling volume delta."""
        return sum(self._deltas)

    @property
    def volume(self) -> float:
        """Return total absolute volume in the rolling window."""
        return sum(abs(delta) for delta in self._deltas)

    def update(self, side: str, size: float) -> float:
        """Add one trade to the rolling window and return current delta."""
        normalized = side.upper()
        if normalized in {"B", "BUY", "BID", "LONG"}:
            delta = float(size)
        elif normalized in {"A", "SELL", "ASK", "SHORT"}:
            delta = -float(size)
        else:
            raise ValueError(f"unknown trade side: {side}")
        self._deltas.append(delta)
        return self.value

    def reset(self) -> None:
        """Clear all rolling trades."""
        self._deltas.clear()
