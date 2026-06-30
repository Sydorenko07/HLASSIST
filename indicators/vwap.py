"""Real-time Volume Weighted Average Price indicator."""

from __future__ import annotations

from collections import deque


class VWAPIndicator:
    """Calculate VWAP from streaming trade price and volume."""

    def __init__(self, window: int | None = None) -> None:
        """Create VWAP with an optional rolling trade window."""
        if window is not None and window <= 0:
            raise ValueError("window must be positive")
        self._window = window
        self._items: deque[tuple[float, float]] = deque(maxlen=window)
        self._price_volume = 0.0
        self._volume = 0.0

    @property
    def value(self) -> float | None:
        """Return current VWAP, or None when no volume is available."""
        if self._volume == 0:
            return None
        return self._price_volume / self._volume

    @property
    def volume(self) -> float:
        """Return accumulated volume used by VWAP."""
        return self._volume

    def update(self, price: float, size: float) -> float | None:
        """Add one trade and return current VWAP."""
        price = float(price)
        size = float(size)
        if size < 0:
            raise ValueError("size cannot be negative")

        if self._window is not None and len(self._items) == self._items.maxlen:
            old_price, old_size = self._items[0]
            self._price_volume -= old_price * old_size
            self._volume -= old_size

        self._items.append((price, size))
        self._price_volume += price * size
        self._volume += size
        return self.value

    def reset(self) -> None:
        """Clear all VWAP state."""
        self._items.clear()
        self._price_volume = 0.0
        self._volume = 0.0
